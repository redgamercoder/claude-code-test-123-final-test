"""H.264 writer thread: flushes pre-roll, appends live frames, finalises clip."""

import json
import logging
import os
import queue
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional

import numpy as np

from src.config import RecordingConfig
from src.ring_buffer import RingBuffer
from src.state_machine import ClipStats
from src.utils.timestamps import clip_filename, monotonic, now_local

logger = logging.getLogger(__name__)

# Sentinel object placed on the write queue to stop a recording
_STOP_SENTINEL = object()


class RecorderThread(threading.Thread):
    """Writer thread that encodes frames to H.264 MP4 via FFmpeg subprocess.

    Frames are written as raw BGR data piped into FFmpeg, which encodes them
    using the VideoCore VI hardware encoder (h264_v4l2m2m) with a fallback to
    libx264 software encoding if the hardware encoder is unavailable.

    The pre-roll buffer is drained and prepended to the clip before live frames
    are appended.

    Atomic write pattern: FFmpeg writes to a .tmp file; on finalisation the
    file is fsynced and renamed to its final path.

    Args:
        config: Recording configuration section.
        record_queue: Source of full-res numpy frames from CaptureThread.
        preroll_buffer: Shared ring buffer maintained by the main loop.
        clip_counter: Mutable list[int] — element 0 is the next clip index.
    """

    def __init__(
        self,
        config: RecordingConfig,
        fps: int,
        resolution: tuple,
        record_queue: queue.Queue,
        preroll_buffer: RingBuffer,
        clip_counter: List[int],
    ) -> None:
        super().__init__(name="WriterThread", daemon=True)
        self._config = config
        self._fps = fps
        self._width, self._height = resolution
        self._record_queue = record_queue
        self._preroll = preroll_buffer
        self._clip_counter = clip_counter
        self._stop_event = threading.Event()

        # Set from outside when a clip should start/stop
        self._write_queue: queue.Queue = queue.Queue()
        self._recording = False
        self._current_clip_stats: Optional[ClipStats] = None
        self._proc: Optional[subprocess.Popen] = None
        self._tmp_path: Optional[str] = None
        self._final_path: Optional[str] = None
        self._clip_start_mono: float = 0.0
        self._frames_written: int = 0
        self._fps_samples: List[float] = []
        self._ball_frames: int = 0
        self._max_conf: float = 0.0

    # ------------------------------------------------------------------
    # Public API (called from main thread / state machine callbacks)
    # ------------------------------------------------------------------

    def start_clip(self, stats: ClipStats) -> None:
        """Signal the writer to begin a new clip.

        Pre-roll frames will be prepended automatically.
        """
        self._write_queue.put(("START", stats))

    def stop_clip(self, stats: ClipStats) -> None:
        """Signal the writer to finalise the current clip."""
        self._write_queue.put(("STOP", stats))

    def stop(self) -> None:
        """Shut down the writer thread."""
        self._stop_event.set()
        self._write_queue.put(("EXIT", None))

    # ------------------------------------------------------------------
    # Thread body
    # ------------------------------------------------------------------

    def run(self) -> None:
        logger.info("WriterThread starting")
        while not self._stop_event.is_set():
            try:
                self._loop_once()
            except Exception:
                logger.exception("WriterThread unhandled exception")
        logger.info("WriterThread stopped")

    def _loop_once(self) -> None:
        # Drain pending commands
        while True:
            try:
                cmd, payload = self._write_queue.get_nowait()
                self._handle_command(cmd, payload)
            except queue.Empty:
                break

        if not self._recording:
            time.sleep(0.005)
            return

        # Read frames that arrived on the record_queue and pipe to FFmpeg
        frames_this_tick = 0
        while frames_this_tick < self._fps:  # at most 1s of frames per tick
            try:
                frame = self._record_queue.get_nowait()
            except queue.Empty:
                break
            self._write_frame(frame)
            frames_this_tick += 1

    def _handle_command(self, cmd: str, payload) -> None:
        if cmd == "START":
            self._begin_recording(payload)
        elif cmd == "STOP":
            self._end_recording(payload)
        elif cmd == "EXIT":
            if self._recording:
                self._end_recording(self._current_clip_stats)

    # ------------------------------------------------------------------
    # Recording lifecycle
    # ------------------------------------------------------------------

    def _begin_recording(self, stats: ClipStats) -> None:
        if self._recording:
            logger.warning("begin_recording called while already recording — ignoring")
            return

        self._current_clip_stats = stats
        self._clip_start_mono = monotonic()
        self._frames_written = 0
        self._fps_samples = []
        self._ball_frames = 0
        self._max_conf = 0.0

        # Build output path
        self._clip_counter[0] += 1
        self._final_path = clip_filename(self._config.output_dir, self._clip_counter[0])
        self._tmp_path = self._final_path + ".tmp"
        Path(self._final_path).parent.mkdir(parents=True, exist_ok=True)

        self._start_ffmpeg()

        # Write pre-roll frames
        preroll_frames = self._preroll.drain()
        logger.info("Starting clip %s (preroll: %d frames)", self._final_path, len(preroll_frames))
        for frame in preroll_frames:
            self._write_frame(frame)

        self._recording = True

    def _end_recording(self, stats: Optional[ClipStats]) -> None:
        if not self._recording:
            return

        self._recording = False
        duration = monotonic() - self._clip_start_mono
        self._finalise_ffmpeg()

        # Auto-delete very short clips
        if duration < self._config.min_clip_duration:
            logger.info("Clip too short (%.2fs < %.2fs) — deleting", duration, self._config.min_clip_duration)
            self._discard_tmp()
            return

        # Atomic rename
        try:
            with open(self._tmp_path, "ab") as fh:
                os.fsync(fh.fileno())
            os.replace(self._tmp_path, self._final_path)
        except OSError:
            logger.exception("Failed to finalise clip %s", self._final_path)
            return

        avg_fps = (sum(self._fps_samples) / len(self._fps_samples)) if self._fps_samples else 0.0
        ball_ratio = self._ball_frames / self._frames_written if self._frames_written else 0.0

        sidecar = {
            "start_time": stats.start_wall if stats else "",
            "end_time": now_local().isoformat(),
            "duration_seconds": round(duration, 3),
            "frame_count": self._frames_written,
            "average_fps": round(avg_fps, 2),
            "max_confidence": round(self._max_conf, 4),
            "ball_present_ratio": round(ball_ratio, 4),
        }
        json_path = self._final_path.replace(".mp4", ".json")
        with open(json_path, "w") as fh:
            json.dump(sidecar, fh, indent=2)

        logger.info(
            "Clip saved: %s  (%.1fs, %d frames, avg %.1f fps)",
            self._final_path, duration, self._frames_written, avg_fps,
        )

    # ------------------------------------------------------------------
    # FFmpeg subprocess
    # ------------------------------------------------------------------

    def _start_ffmpeg(self) -> None:
        """Launch FFmpeg to receive raw BGR frames on stdin."""
        hw_encoder = self._detect_hw_encoder()
        encoder_args = (
            ["-c:v", "h264_v4l2m2m", "-b:v", "4M"]
            if hw_encoder
            else ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "23"]
        )

        cmd = [
            "ffmpeg", "-y",
            "-f", "rawvideo",
            "-pixel_format", "bgr24",
            "-video_size", f"{self._width}x{self._height}",
            "-framerate", str(self._fps),
            "-i", "pipe:0",
            *encoder_args,
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            self._tmp_path,
        ]
        logger.debug("FFmpeg command: %s", " ".join(cmd))
        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _write_frame(self, frame: np.ndarray) -> None:
        if self._proc is None or self._proc.stdin is None:
            return
        try:
            # Convert YUV420 → BGR for FFmpeg's rawvideo input
            import cv2
            bgr = cv2.cvtColor(frame, cv2.COLOR_YUV420p2BGR)
            self._proc.stdin.write(bgr.tobytes())
            self._frames_written += 1
        except (BrokenPipeError, OSError):
            logger.warning("FFmpeg pipe broken — frame dropped")

    def _finalise_ffmpeg(self) -> None:
        if self._proc is None:
            return
        try:
            self._proc.stdin.close()
        except OSError:
            pass
        try:
            self._proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            logger.warning("FFmpeg did not exit cleanly — killing")
            self._proc.kill()
        self._proc = None

    def _discard_tmp(self) -> None:
        if self._tmp_path and os.path.exists(self._tmp_path):
            try:
                os.unlink(self._tmp_path)
            except OSError:
                pass

    @staticmethod
    def _detect_hw_encoder() -> bool:
        """Return True if the h264_v4l2m2m encoder is available in FFmpeg."""
        try:
            result = subprocess.run(
                ["ffmpeg", "-hide_banner", "-encoders"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return "h264_v4l2m2m" in result.stdout
        except (OSError, subprocess.TimeoutExpired):
            return False
