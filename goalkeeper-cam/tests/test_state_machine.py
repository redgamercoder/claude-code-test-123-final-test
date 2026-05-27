"""Tests for src.state_machine.StateMachine."""

import time
from unittest.mock import MagicMock, patch

import pytest

from src.state_machine import ClipStats, State, StateMachine, StateMachineConfig


def make_sm(postroll: float = 5.0, on_start=None, on_finalize=None) -> StateMachine:
    cfg = StateMachineConfig(postroll_seconds=postroll)
    return StateMachine(cfg, on_start_recording=on_start, on_finalize=on_finalize)


# ---------------------------------------------------------------------------
# Initial state
# ---------------------------------------------------------------------------


def test_initial_state_is_idle():
    sm = make_sm()
    assert sm.state == State.IDLE


# ---------------------------------------------------------------------------
# IDLE → RECORDING
# ---------------------------------------------------------------------------


def test_ball_detected_from_idle_starts_recording():
    sm = make_sm()
    sm.ball_detected(confidence=0.8)
    assert sm.state == State.RECORDING


def test_on_start_recording_callback_called():
    cb = MagicMock()
    sm = make_sm(on_start=cb)
    sm.ball_detected(confidence=0.9)
    cb.assert_called_once()
    stats = cb.call_args[0][0]
    assert isinstance(stats, ClipStats)


# ---------------------------------------------------------------------------
# RECORDING behaviour
# ---------------------------------------------------------------------------


def test_frame_captured_increments_count():
    sm = make_sm()
    sm.ball_detected(confidence=0.5)
    sm.frame_captured(fps_sample=30.0)
    sm.frame_captured(fps_sample=30.0)
    assert sm._clip_stats.frame_count == 2


def test_max_confidence_tracked():
    sm = make_sm()
    sm.ball_detected(confidence=0.5)
    sm.ball_detected(confidence=0.9)
    sm.ball_detected(confidence=0.7)
    assert sm._clip_stats.max_confidence == pytest.approx(0.9)


# ---------------------------------------------------------------------------
# RECORDING → FINALIZING via postroll
# ---------------------------------------------------------------------------


def test_postroll_triggers_finalizing():
    """Use a very short postroll and advance monotonic clock via patch."""
    cb_finalize = MagicMock()
    sm = make_sm(postroll=0.1, on_finalize=cb_finalize)

    # Use a mutable counter so the lambda can mutate it
    clock = [0.0]

    def fake_monotonic():
        return clock[0]

    with patch("src.state_machine.monotonic", side_effect=fake_monotonic):
        sm.ball_detected(confidence=0.6)  # clock=0.0 → RECORDING
        clock[0] = 0.5  # advance past postroll
        sm.tick()

    assert sm.state == State.FINALIZING
    cb_finalize.assert_called_once()


def test_tick_in_idle_is_noop():
    sm = make_sm()
    sm.tick()  # must not raise
    assert sm.state == State.IDLE


# ---------------------------------------------------------------------------
# FINALIZING → IDLE
# ---------------------------------------------------------------------------


def test_clip_finalized_returns_to_idle():
    sm = make_sm(postroll=0.0)
    clock = [0.0]

    def fake_mono():
        return clock[0]

    with patch("src.state_machine.monotonic", side_effect=fake_mono):
        sm.ball_detected(confidence=0.5)
        clock[0] = 1.0
        sm.tick()  # → FINALIZING

    assert sm.state == State.FINALIZING
    sm.clip_finalized()
    assert sm.state == State.IDLE


def test_clip_finalized_in_wrong_state_logs_warning(caplog):
    import logging

    sm = make_sm()
    with caplog.at_level(logging.WARNING, logger="src.state_machine"):
        sm.clip_finalized()
    assert "unexpected state" in caplog.text.lower()


# ---------------------------------------------------------------------------
# Thread safety smoke test
# ---------------------------------------------------------------------------


def test_concurrent_ball_detected_does_not_deadlock():
    """Multiple rapid detections while recording must not deadlock or raise."""
    import threading

    sm = make_sm(postroll=60.0)
    sm.ball_detected(confidence=0.5)

    errors = []

    def detect():
        try:
            for _ in range(50):
                sm.ball_detected(confidence=0.6)
                sm.frame_captured(fps_sample=30.0)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=detect) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
