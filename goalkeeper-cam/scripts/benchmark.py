"""Benchmark capture FPS, detection FPS, end-to-end latency, and memory usage."""

import argparse
import logging
import queue
import sys
import time
from pathlib import Path

import numpy as np
import psutil

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s")
logger = logging.getLogger(__name__)

# Add project root to path so we can import src.*
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import load_config


def benchmark_capture(cfg, duration_s: float = 10.0) -> dict:
    """Measure raw capture throughput from Picamera2.

    Args:
        cfg: Application config.
        duration_s: How long to run the benchmark.

    Returns:
        Dict with avg_fps, frame_count, dropped_detect.
    """
    try:
        from picamera2 import Picamera2  # type: ignore
    except ImportError:
        logger.error("picamera2 not available — skipping capture benchmark")
        return {}

    detect_q: queue.Queue = queue.Queue(maxsize=10)
    record_q: queue.Queue = queue.Queue(maxsize=500)

    from src.camera import CameraThread

    cam = CameraThread(cfg.camera, record_q, detect_q)
    cam.start()

    frame_count = 0
    dropped = 0
    t0 = time.monotonic()

    while time.monotonic() - t0 < duration_s:
        try:
            _ = record_q.get(timeout=0.1)
            frame_count += 1
        except queue.Empty:
            pass

    cam.stop()
    cam.join(timeout=3.0)

    elapsed = time.monotonic() - t0
    avg_fps = frame_count / elapsed

    return {
        "avg_fps": round(avg_fps, 2),
        "frame_count": frame_count,
        "elapsed_s": round(elapsed, 2),
        "detect_queue_size": detect_q.qsize(),
    }


def benchmark_detection(cfg, num_frames: int = 100) -> dict:
    """Measure detection throughput with synthetic frames.

    Args:
        cfg: Application config.
        num_frames: Number of synthetic frames to process.

    Returns:
        Dict with avg_fps, latency_ms.
    """
    detect_q: queue.Queue = queue.Queue(maxsize=200)
    event_q: queue.Queue = queue.Queue(maxsize=200)

    # Create synthetic YUV420 lores frames
    lores_h, lores_w = 360, 640
    frames = [
        np.random.randint(0, 256, (lores_h * 3 // 2, lores_w), dtype=np.uint8)
        for _ in range(num_frames)
    ]
    for f in frames:
        detect_q.put(f)

    from src.detector import DetectorThread

    det = DetectorThread(cfg.detection, detect_q, event_q)

    t0 = time.monotonic()
    det.start()

    # Wait until detect_q is drained or timeout
    while not detect_q.empty() and time.monotonic() - t0 < 60.0:
        time.sleep(0.05)

    elapsed = time.monotonic() - t0
    det.stop()
    det.join(timeout=5.0)

    avg_fps = num_frames / elapsed
    return {
        "avg_fps": round(avg_fps, 2),
        "latency_ms": round(1000 / avg_fps, 1) if avg_fps > 0 else None,
        "frames_processed": num_frames,
        "elapsed_s": round(elapsed, 2),
        "detections": event_q.qsize(),
    }


def benchmark_memory() -> dict:
    """Sample current process memory usage."""
    proc = psutil.Process()
    mem = proc.memory_info()
    return {
        "rss_mb": round(mem.rss / 1024 / 1024, 1),
        "vms_mb": round(mem.vms / 1024 / 1024, 1),
        "cpu_percent": proc.cpu_percent(interval=1.0),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Goalkeeper Cam benchmark")
    parser.add_argument("--capture", action="store_true", help="Run capture benchmark (needs camera)")
    parser.add_argument("--detection", action="store_true", help="Run detection benchmark")
    parser.add_argument("--all", action="store_true", help="Run all benchmarks")
    parser.add_argument("--capture-duration", type=float, default=10.0)
    parser.add_argument("--detection-frames", type=int, default=100)
    parser.add_argument("--config", default=None, help="Path to config.yaml")
    args = parser.parse_args()

    cfg = load_config(args.config)

    run_capture = args.capture or args.all
    run_detection = args.detection or args.all

    if not any([run_capture, run_detection]):
        parser.print_help()
        sys.exit(0)

    print("\n=== Goalkeeper Cam Benchmark ===\n")

    if run_capture:
        print("[Capture benchmark]")
        res = benchmark_capture(cfg, duration_s=args.capture_duration)
        if res:
            for k, v in res.items():
                print(f"  {k}: {v}")
        print()

    if run_detection:
        print("[Detection benchmark]")
        res = benchmark_detection(cfg, num_frames=args.detection_frames)
        for k, v in res.items():
            print(f"  {k}: {v}")
        print()

    print("[Memory]")
    for k, v in benchmark_memory().items():
        print(f"  {k}: {v}")
    print()


if __name__ == "__main__":
    main()
