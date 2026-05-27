"""Tests for src.ring_buffer.RingBuffer."""

import threading

import pytest

from src.ring_buffer import RingBuffer


def test_basic_push_and_snapshot():
    buf = RingBuffer(capacity=5)
    for i in range(3):
        buf.push(i)
    assert buf.snapshot() == [0, 1, 2]
    assert len(buf) == 3


def test_overflow_discards_oldest():
    buf = RingBuffer(capacity=3)
    for i in range(5):
        buf.push(i)
    assert buf.snapshot() == [2, 3, 4]
    assert len(buf) == 3


def test_drain_returns_and_clears():
    buf = RingBuffer(capacity=5)
    buf.push("a")
    buf.push("b")
    result = buf.drain()
    assert result == ["a", "b"]
    assert len(buf) == 0


def test_clear():
    buf = RingBuffer(capacity=5)
    buf.push(1)
    buf.clear()
    assert len(buf) == 0
    assert buf.snapshot() == []


def test_capacity_property():
    buf = RingBuffer(capacity=10)
    assert buf.capacity == 10


def test_invalid_capacity():
    with pytest.raises(ValueError):
        RingBuffer(capacity=0)


def test_snapshot_does_not_clear():
    buf = RingBuffer(capacity=3)
    buf.push(42)
    _ = buf.snapshot()
    assert len(buf) == 1


def test_thread_safety():
    """Multiple threads pushing concurrently must not corrupt the buffer."""
    buf = RingBuffer(capacity=1000)
    threads = []
    for i in range(10):
        t = threading.Thread(target=lambda v=i: [buf.push(v) for _ in range(100)])
        threads.append(t)
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(buf) == 1000


def test_repr():
    buf = RingBuffer(capacity=5)
    buf.push(1)
    assert "capacity=5" in repr(buf)
    assert "len=1" in repr(buf)
