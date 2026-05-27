"""USB camera capture thread using OpenCV, with reconnect logic."""

import logging
import queue
import threading
import time
from typing import Optional

import cv2
import numpy as np

from src.config import CameraConfig

logger = logging.getLogger(__name__)

RECONNECT_INTERVAL = 5.0  # seconds between reconnect attempts
DETECT_LORES_WIDTH = 640
DETECT_LORES_HEIGHT = 360


class CameraThread(threading.Thread):
    """Capture thread that reads frames from a USB camera via OpenCV.

    Two output queues are populated each frame:
      * record_queue  — full-resolution BGR frames for the writer
      * detect_queue  — downscaled BGR frames for the detector (bounded, drop ok)

    Dropped detect frames are acceptable under load; record frames are never
    dropped intentionally.

    Args:
        config: Camera configuration (resolution, fps, device).
        record_queue: Destination queue for full-res BGR frames.
        detect_queue: Destination queue for lores BGR frames.
    """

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
        self._cap: Optional[cv2.VideoCapture] = None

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
                logger.exception("Camera error — retrying in %ss", RECONNECT_INTERVAL)
                self._teardown()
                if not self._stop_event.is_set():
                    time.sleep(RECONNECT_INTERVAL)
        self._teardown()
        logger.info("CaptureThread stopped")

    def _run_capture_loop(self) -> None:
        self._setup()
        assert self._cap is not None

        w, h = self._config.resolution
        logger.info(
            "USB camera streaming at %dx%d @ %dfps (device: %s)",
            w, h, self._config.fps, self._config.device,
        )

        while not self._stop_event.is_set():
            ok, frame = self._cap.read()
            if not ok or frame is None:
                raise RuntimeError("Camera read failed — device may have disconnected")

            # Full-res frame for the writer
            self._record_queue.put(frame)

            # Downscaled frame for the detector — drop if detector is behind
            lores = cv2.resize(
                frame,
                (DETECT_LORES_WIDTH, DETECT_LORES_HEIGHT),
                interpolation=cv2.INTER_LINEAR,
            )
            try:
                self._detect_queue.put_nowait(lores)
            except queue.Full:
                pass  # detector lag; acceptable to drop

    # ------------------------------------------------------------------
    # Camera lifecycle
    # ------------------------------------------------------------------

    def _setup(self) -> None:
        """Open the USB camera and configure resolution + FPS."""
        self._teardown()

        device = self._config.device
        # Accept both integer index ("0", "1") and device paths ("/dev/video0")
        try:
            index = int(device)
        except (ValueError, TypeError):
            index = device  # pass string path directly to VideoCapture

        cap = cv2.VideoCapture(index, cv2.CAP_V4L2)
        if not cap.isOpened():
            # Fall back to auto-detect backend
            cap = cv2.VideoCapture(index)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open camera device: {device}")

        w, h = self._config.resolution
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
        cap.set(cv2.CAP_PROP_FPS, float(self._config.fps))

        # Use MJPEG if the camera supports it — reduces USB bandwidth and
        # allows higher FPS at 1080p on most Logitech cameras
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))

        # Verify we actually got the requested resolution
        actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        actual_fps = cap.get(cv2.CAP_PROP_FPS)
        if (actual_w, actual_h) != (w, h):
            logger.warning(
                "Camera returned %dx%d instead of requested %dx%d",
                actual_w, actual_h, w, h,
            )

        logger.info(
            "Camera opened: %dx%d @ %.1f fps  device=%s",
            actual_w, actual_h, actual_fps, device,
        )
        self._cap = cap

    def _teardown(self) -> None:
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
