"""YOLOv8n NCNN inference wrapper and detection thread."""

import logging
import queue
import threading
import time
from pathlib import Path
from typing import List, NamedTuple, Optional

import numpy as np

from src.config import DetectionConfig

logger = logging.getLogger(__name__)

# COCO class index for "sports ball"
SPORTS_BALL_CLASS_ID = 32


class Detection(NamedTuple):
    """Single detection result."""

    class_id: int
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float


class DetectionEvent(NamedTuple):
    """Emitted to the state machine when a ball is found."""

    confidence: float
    frame_index: int


class DetectorThread(threading.Thread):
    """Detection thread: pulls lores frames, runs NCNN YOLOv8, emits events.

    Dropped frames are acceptable — we emit events at a lower rate than
    capture to keep CPU usage manageable. If detect_queue is empty, the
    thread simply waits.

    Args:
        config: Detection configuration.
        detect_queue: Source of lores numpy frames from CaptureThread.
        event_queue: Destination for DetectionEvent (read by main loop / SM).
    """

    def __init__(
        self,
        config: DetectionConfig,
        detect_queue: queue.Queue,
        event_queue: queue.Queue,
    ) -> None:
        super().__init__(name="DetectionThread", daemon=True)
        self._config = config
        self._detect_queue = detect_queue
        self._event_queue = event_queue
        self._stop_event = threading.Event()
        self._net = None
        self._frame_index = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def stop(self) -> None:
        self._stop_event.set()

    # ------------------------------------------------------------------
    # Thread body
    # ------------------------------------------------------------------

    def run(self) -> None:
        logger.info("DetectionThread starting")
        try:
            self._load_model()
        except Exception:
            logger.exception("Failed to load detection model — DetectionThread exiting")
            return

        while not self._stop_event.is_set():
            try:
                self._process_one()
            except Exception:
                logger.exception("Detection error on frame %d", self._frame_index)

        logger.info("DetectionThread stopped")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _process_one(self) -> None:
        try:
            frame = self._detect_queue.get(timeout=0.5)
        except queue.Empty:
            return

        self._frame_index += 1
        if self._frame_index % self._config.detect_every_n_frames != 0:
            return

        detections = self._infer(frame)
        for det in detections:
            if det.class_id == SPORTS_BALL_CLASS_ID and det.confidence >= self._config.confidence_threshold:
                evt = DetectionEvent(confidence=det.confidence, frame_index=self._frame_index)
                try:
                    self._event_queue.put_nowait(evt)
                except queue.Full:
                    pass

    def _load_model(self) -> None:
        """Load the NCNN YOLOv8 model from disk."""
        model_path = Path(self._config.model_path)
        if not model_path.exists():
            raise FileNotFoundError(
                f"NCNN model not found at {model_path}. "
                "Run install.sh or scripts/export_to_ncnn.py first."
            )

        try:
            import ncnn  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "ncnn Python bindings not found. "
                "Install via: apt install python3-ncnn  or  pip install ncnn"
            ) from exc

        net = ncnn.Net()
        net.opt.use_vulkan_compute = False  # CPU-only on Pi 4
        net.opt.num_threads = 4

        param_file = str(model_path / "model.ncnn.param")
        bin_file = str(model_path / "model.ncnn.bin")
        net.load_param(param_file)
        net.load_model(bin_file)
        self._net = net
        logger.info("NCNN model loaded from %s", model_path)

    def _infer(self, frame: np.ndarray) -> List[Detection]:
        """Run YOLOv8 inference on a YUV420 lores frame.

        Args:
            frame: YUV420 numpy array from Picamera2 lores stream.

        Returns:
            List of Detection namedtuples (possibly empty).
        """
        import ncnn  # type: ignore

        input_size = self._config.input_size

        # Convert YUV420 → BGR for letterboxing
        bgr = _yuv420_to_bgr(frame)
        letterboxed, scale, (pad_w, pad_h) = _letterbox(bgr, input_size)

        # Build NCNN mat from letterboxed image (HWC BGR → CHW float normalised)
        h, w = letterboxed.shape[:2]
        mat_in = ncnn.Mat.from_pixels(letterboxed, ncnn.Mat.PixelType.PIXEL_BGR, w, h)
        mean_vals = [0.0, 0.0, 0.0]
        norm_vals = [1 / 255.0, 1 / 255.0, 1 / 255.0]
        mat_in.substract_mean_normalize(mean_vals, norm_vals)

        ex = self._net.create_extractor()
        ex.input("in0", mat_in)
        _, mat_out = ex.extract("out0")

        return _parse_yolov8_output(mat_out, scale, pad_w, pad_h, input_size)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _yuv420_to_bgr(yuv: np.ndarray) -> np.ndarray:
    """Convert a YUV420 planar frame (as returned by Picamera2) to BGR."""
    import cv2

    return cv2.cvtColor(yuv, cv2.COLOR_YUV420p2BGR)


def _letterbox(
    img: np.ndarray, target_size: int
) -> tuple:
    """Letterbox-resize img to target_size × target_size without distortion.

    Returns:
        (padded_image, scale, (pad_w, pad_h))
    """
    import cv2

    h, w = img.shape[:2]
    scale = min(target_size / w, target_size / h)
    new_w, new_h = int(w * scale), int(h * scale)
    resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LINEAR)

    pad_w = (target_size - new_w) // 2
    pad_h = (target_size - new_h) // 2
    padded = np.full((target_size, target_size, 3), 114, dtype=np.uint8)
    padded[pad_h : pad_h + new_h, pad_w : pad_w + new_w] = resized
    return padded, scale, (pad_w, pad_h)


def _parse_yolov8_output(
    mat_out,
    scale: float,
    pad_w: int,
    pad_h: int,
    input_size: int,
) -> List[Detection]:
    """Decode YOLOv8 NCNN output tensor into Detection objects.

    YOLOv8 NCNN output shape: [num_detections, 4 + num_classes] (post-NMS).
    Each row: [x_center, y_center, w, h, cls0_score, cls1_score, ...].
    """
    detections: List[Detection] = []
    if mat_out is None:
        return detections

    output = np.array(mat_out)
    if output.ndim == 1:
        output = output.reshape(1, -1)

    for row in output:
        if len(row) < 6:
            continue
        scores = row[4:]
        class_id = int(np.argmax(scores))
        confidence = float(scores[class_id])
        if confidence < 0.01:
            continue

        # Decode box: (cx, cy, w, h) in letterboxed coordinates → original image coords
        cx, cy, bw, bh = row[0], row[1], row[2], row[3]
        x1 = (cx - bw / 2 - pad_w) / scale
        y1 = (cy - bh / 2 - pad_h) / scale
        x2 = (cx + bw / 2 - pad_w) / scale
        y2 = (cy + bh / 2 - pad_h) / scale

        detections.append(Detection(class_id, confidence, x1, y1, x2, y2))

    return detections
