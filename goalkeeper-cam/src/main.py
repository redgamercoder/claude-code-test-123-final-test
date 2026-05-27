"""Entry point: wires all threads together and runs the main event loop."""

import logging
import queue
import signal
import sys
import threading
import time

from src.camera import CameraThread
from src.config import load_config
from src.detector import DetectionEvent, DetectorThread
from src.recorder import RecorderThread
from src.ring_buffer import RingBuffer
from src.state_machine import ClipStats, State, StateMachine, StateMachineConfig
from src.storage import check_and_enforce_storage, count_clips_today, get_cpu_temp
from src.utils.logging_setup import setup_logging
from src.utils.timestamps import monotonic

logger = logging.getLogger(__name__)

# Temperature thresholds (°C)
TEMP_WARN = 75.0
TEMP_THROTTLE = 80.0

# How often to log temperature / check storage (seconds)
HOUSEKEEPING_INTERVAL = 30.0


def main() -> None:
    """Application entry point."""
    cfg = load_config()

    setup_logging(cfg.logging.log_dir, cfg.logging.level)
    logger.info("Goalkeeper Cam starting up")

    # Shared queues
    record_queue: queue.Queue = queue.Queue(maxsize=300)   # ~10 s at 30 fps
    detect_queue: queue.Queue = queue.Queue(maxsize=10)    # bounded — drop ok
    event_queue: queue.Queue = queue.Queue(maxsize=100)

    # Pre-roll ring buffer: 3 s × fps frames
    preroll_capacity = int(cfg.recording.preroll_seconds * cfg.camera.fps)
    preroll_buf = RingBuffer(capacity=preroll_capacity)

    # Shared clip counter (mutable list so threads can increment)
    clip_counter: list = [0]

    # Recorder (started before SM callbacks fire)
    recorder = RecorderThread(
        config=cfg.recording,
        fps=cfg.camera.fps,
        resolution=(cfg.camera.resolution[0], cfg.camera.resolution[1]),
        record_queue=record_queue,
        preroll_buffer=preroll_buf,
        clip_counter=clip_counter,
    )

    # State machine callbacks (called with SM lock held — keep short)
    def on_start_recording(stats: ClipStats) -> None:
        recorder.start_clip(stats)

    def on_finalize(stats: ClipStats) -> None:
        recorder.stop_clip(stats)

    sm_cfg = StateMachineConfig(postroll_seconds=cfg.recording.postroll_seconds)
    sm = StateMachine(sm_cfg, on_start_recording=on_start_recording, on_finalize=on_finalize)

    # Worker threads
    camera = CameraThread(cfg.camera, record_queue, detect_queue)
    detector = DetectorThread(cfg.detection, detect_queue, event_queue)

    # Web dashboard (non-blocking — runs in its own thread)
    from src.web.app import create_app

    flask_app = create_app(cfg, sm, preroll_buf, clip_counter)
    web_thread = threading.Thread(
        target=lambda: flask_app.run(host="0.0.0.0", port=8080, debug=False, use_reloader=False),
        name="WebThread",
        daemon=True,
    )

    # Graceful shutdown
    _shutdown = threading.Event()

    def _signal_handler(sig, frame):
        logger.info("Shutdown signal received")
        _shutdown.set()

    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)

    # Start everything
    recorder.start()
    camera.start()
    detector.start()
    web_thread.start()

    logger.info("All threads started. Dashboard at http://0.0.0.0:8080")

    # Housekeeping state
    last_housekeeping = monotonic()
    last_temp_log = monotonic()
    base_detect_n = cfg.detection.detect_every_n_frames
    throttled = False

    # Main event loop
    try:
        while not _shutdown.is_set():
            # Drain detection events and forward to state machine
            while True:
                try:
                    evt: DetectionEvent = event_queue.get_nowait()
                    sm.ball_detected(evt.confidence)
                    if sm.state == State.RECORDING:
                        sm.frame_captured()
                except queue.Empty:
                    break

            # Push captured frames into pre-roll buffer when IDLE
            if sm.state == State.IDLE:
                while True:
                    try:
                        frame = record_queue.get_nowait()
                        preroll_buf.push(frame)
                    except queue.Empty:
                        break

            # Periodic SM tick to enforce postroll timeout
            sm.tick()

            # Housekeeping every HOUSEKEEPING_INTERVAL seconds
            now = monotonic()
            if now - last_housekeeping >= HOUSEKEEPING_INTERVAL:
                last_housekeeping = now

                # Storage check
                ok = check_and_enforce_storage(cfg.storage, cfg.recording.output_dir)
                if not ok and sm.state == State.RECORDING:
                    logger.warning("Stopping recording due to low storage")
                    sm.tick()  # force postroll check

                # Thermal management
                temp = get_cpu_temp()
                if temp is not None:
                    logger.info("CPU temp: %.1f°C | clips today: %d", temp, count_clips_today(cfg.recording.output_dir))
                    if temp >= TEMP_THROTTLE and not throttled:
                        cfg.detection.detect_every_n_frames = base_detect_n * 2
                        throttled = True
                        logger.warning("Thermal throttle: detection every %d frames", cfg.detection.detect_every_n_frames)
                    elif temp < TEMP_WARN and throttled:
                        cfg.detection.detect_every_n_frames = base_detect_n
                        throttled = False
                        logger.info("Thermal throttle lifted")
                    elif temp >= TEMP_WARN:
                        logger.warning("CPU temp %.1f°C — approaching throttle threshold", temp)

            # Finalize state: wait for writer, then return SM to IDLE
            if sm.state == State.FINALIZING:
                # Writer will call sm.clip_finalized() via its own completion path
                # We just need to ensure it's connected — nothing to do here
                pass

            time.sleep(0.005)  # ~200 Hz loop — low CPU cost

    finally:
        logger.info("Shutting down threads...")
        _shutdown.set()
        camera.stop()
        detector.stop()
        recorder.stop()
        camera.join(timeout=5.0)
        detector.join(timeout=5.0)
        recorder.join(timeout=10.0)
        logger.info("Goalkeeper Cam stopped cleanly")


if __name__ == "__main__":
    main()
