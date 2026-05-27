"""Explicit state machine: IDLE → RECORDING → FINALIZING → IDLE."""

import logging
import threading
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Callable, Optional

from src.utils.timestamps import monotonic, now_local

logger = logging.getLogger(__name__)


class State(Enum):
    IDLE = auto()
    RECORDING = auto()
    FINALIZING = auto()


@dataclass
class ClipStats:
    """Accumulated statistics for the clip currently being recorded."""

    start_mono: float = 0.0
    start_wall: str = ""
    frame_count: int = 0
    ball_frame_count: int = 0
    max_confidence: float = 0.0
    total_fps_samples: int = 0
    fps_sum: float = 0.0


@dataclass
class StateMachineConfig:
    postroll_seconds: float = 5.0


class StateMachine:
    """Thread-safe state machine for clip lifecycle management.

    Transitions:
        IDLE       → RECORDING   when ball is detected
        RECORDING  → FINALIZING  when ball has been absent > postroll_seconds
        FINALIZING → IDLE        when the writer signals the clip is saved

    Callbacks are invoked synchronously from within the state-machine lock;
    keep them short (set a flag, put on a queue — don't do file I/O).

    Args:
        config: Timing configuration.
        on_start_recording: Called with (clip_stats) when entering RECORDING.
        on_finalize: Called with (clip_stats) when entering FINALIZING.
    """

    def __init__(
        self,
        config: StateMachineConfig,
        on_start_recording: Optional[Callable[[ClipStats], None]] = None,
        on_finalize: Optional[Callable[[ClipStats], None]] = None,
    ) -> None:
        self._config = config
        self._on_start_recording = on_start_recording
        self._on_finalize = on_finalize
        self._lock = threading.Lock()

        self._state = State.IDLE
        self._last_ball_seen_mono: float = 0.0
        self._clip_stats = ClipStats()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    @property
    def state(self) -> State:
        """Current state (lock-free read; safe for observing from other threads)."""
        return self._state

    def ball_detected(self, confidence: float) -> None:
        """Called by the detection thread when a ball is found in a frame.

        Args:
            confidence: Detection confidence score in [0, 1].
        """
        with self._lock:
            now = monotonic()
            self._last_ball_seen_mono = now

            if self._state == State.IDLE:
                self._transition_to_recording()
            elif self._state == State.RECORDING:
                self._clip_stats.ball_frame_count += 1
                if confidence > self._clip_stats.max_confidence:
                    self._clip_stats.max_confidence = confidence

    def frame_captured(self, fps_sample: Optional[float] = None) -> None:
        """Called by the capture thread for every frame written while recording.

        Args:
            fps_sample: Instantaneous FPS measurement, or None if unavailable.
        """
        with self._lock:
            if self._state != State.RECORDING:
                return
            self._clip_stats.frame_count += 1
            if fps_sample is not None:
                self._clip_stats.fps_sum += fps_sample
                self._clip_stats.total_fps_samples += 1
            self._check_postroll()

    def tick(self) -> None:
        """Called periodically (e.g. once per second) to enforce postroll timeout.

        This is necessary if frames may not be flowing (e.g. camera paused).
        """
        with self._lock:
            if self._state == State.RECORDING:
                self._check_postroll()

    def clip_finalized(self) -> None:
        """Called by the writer thread when the clip file has been saved."""
        with self._lock:
            if self._state != State.FINALIZING:
                logger.warning("clip_finalized() called in unexpected state %s", self._state)
                return
            self._transition(State.IDLE)

    # ------------------------------------------------------------------
    # Internal helpers (must be called with _lock held)
    # ------------------------------------------------------------------

    def _check_postroll(self) -> None:
        elapsed = monotonic() - self._last_ball_seen_mono
        if elapsed > self._config.postroll_seconds:
            self._transition_to_finalizing()

    def _transition_to_recording(self) -> None:
        stats = ClipStats(
            start_mono=monotonic(),
            start_wall=now_local().isoformat(),
        )
        self._clip_stats = stats
        self._transition(State.RECORDING)
        if self._on_start_recording:
            self._on_start_recording(stats)

    def _transition_to_finalizing(self) -> None:
        self._transition(State.FINALIZING)
        if self._on_finalize:
            self._on_finalize(self._clip_stats)

    def _transition(self, new_state: State) -> None:
        old = self._state
        self._state = new_state
        logger.info(
            "State transition: %s → %s  [%s]",
            old.name,
            new_state.name,
            now_local().strftime("%Y-%m-%d %H:%M:%S"),
        )
