"""Picamera2 wrapper with dual-stream configuration and reconnect logic."""

import logging
import queue
import threading
import time
from typing import Optional, Tuple

import numpy as np

from src.config import CameraConfig

logger = logging.getLogger(__name__)

# Seconds between reconnect attempts after a camera failure
RECONNECT_INTERVAL = 5.0

# Type alias
FramePair = Tuple[np.ndarray, np.ndarray]  # (full_res, lores)


class CameraThread(threading.Thread):
    """Capture thread that reads frames from Picamera2 and distributes them.

    Two output queues are populated:
      * record_queue  — full-resolution (1080p) frames for the writer
      * detect_queue  — low-resolution frames for the detector (maxsize enforced)

    Dropped detect frames are acceptable under load; record frames are never
    dropped (writer must keep up or backpressure will develop — acceptable
    because the Pi 4's hardware encoder is fast).

    Args:
        config: Camera configuration.
        record_queue: Destination queue for full-res frames.
        detect_queue: Destination queue for lores frames (bounded).
    """

    DETECT_LORES_SIZE = (640, 360)  # downscale target fed to detector

    def __init__(
        self,
        config: CameraConfig,
        record_queue: queue.Queue,
        detect_queue: queue.Queue,
    ) -> None:
        super().__init__(name="CaptureThread", daemon=True)
        self._config = config
        self._record_queue = record_queue
        self._detect_queue = detect_queue
        self._stop_event = threading.Event()
        self._camera = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def stop(self) -> None:
        """Signal the thread to shut down."""
        self._stop_event.set()

    # ------------------------------------------------------------------
    # Thread body
    # ------------------------------------------------------------------

    def run(self) -> None:
        logger.info("CaptureThread starting")
        while not self._stop_event.is_set():
            try:
                self._run_capture_loop()
            except Exception:
                logger.exception("Camera error — will retry in %s s", RECONNECT_INTERVAL)
                self._teardown_camera()
                if not self._stop_event.is_set():
                    time.sleep(RECONNECT_INTERVAL)
        self._teardown_camera()
        logger.info("CaptureThread stopped")

    def _run_capture_loop(self) -> None:
        self._setup_camera()
        assert self._camera is not None

        logger.info("Camera streaming at %dx%d @ %d fps",
                    self._config.resolution[0], self._config.resolution[1], self._config.fps)

        while not self._stop_event.is_set():
            # request() returns a CompletedRequest with both streams
            request = self._camera.capture_request()
            try:
                full_frame = request.make_array("main")    # RGB/YUV at full res
                lores_frame = request.make_array("lores")  # smaller for detection
            finally:
                request.release()

            self._record_queue.put(full_frame)

            # Non-blocking put — drop if detector is behind
            try:
                self._detect_queue.put_nowait(lores_frame)
            except queue.Full:
                pass  # detector lag; drop frame rather than block capture

    def _setup_camera(self) -> None:
        """Initialise Picamera2 with dual-stream configuration."""
        try:
            from picamera2 import Picamera2  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "picamera2 is not installed. Run: pip install picamera2"
            ) from exc

        self._teardown_camera()

        cam = Picamera2()
        w, h = self._config.resolution

        video_config = cam.create_video_configuration(
            main={"size": (w, h), "format": "YUV420"},
            lores={"size": self.DETECT_LORES_SIZE, "format": "YUV420"},
            controls={"FrameRate": float(self._config.fps)},
        )
        if self._config.rotation:
            from libcamera import Transform  # type: ignore

            transforms = {
                90: Transform(rotation=90),
                180: Transform(hflip=1, vflip=1),
                270: Transform(rotation=270),
            }
            if self._config.rotation in transforms:
                video_config["transform"] = transforms[self._config.rotation]

        cam.configure(video_config)
        cam.start()
        self._camera = cam

    def _teardown_camera(self) -> None:
        if self._camera is not None:
            try:
                self._camera.stop()
                self._camera.close()
            except Exception:
                pass
            self._camera = None
