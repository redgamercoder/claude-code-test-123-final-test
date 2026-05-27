"""Thread-safe ring buffer for camera pre-roll footage."""

import threading
from collections import deque
from typing import Generic, List, TypeVar

T = TypeVar("T")


class RingBuffer(Generic[T]):
    """Fixed-capacity FIFO buffer that discards the oldest item when full.

    Thread-safe: all mutations are protected by an internal lock so the
    capture thread can push while the writer thread drains.

    Args:
        capacity: Maximum number of items to retain.
    """

    def __init__(self, capacity: int) -> None:
        if capacity < 1:
            raise ValueError(f"capacity must be >= 1, got {capacity}")
        self._buf: deque = deque(maxlen=capacity)
        self._lock = threading.Lock()
        self._capacity = capacity

    # ------------------------------------------------------------------
    # Mutators
    # ------------------------------------------------------------------

    def push(self, item: T) -> None:
        """Append an item, silently dropping the oldest if at capacity."""
        with self._lock:
            self._buf.append(item)

    def drain(self) -> List[T]:
        """Return all current items as a list and clear the buffer.

        Returns:
            Snapshot of the buffer contents, oldest first.
        """
        with self._lock:
            items = list(self._buf)
            self._buf.clear()
            return items

    def snapshot(self) -> List[T]:
        """Return all current items without clearing the buffer.

        Returns:
            Snapshot of the buffer contents, oldest first.
        """
        with self._lock:
            return list(self._buf)

    def clear(self) -> None:
        """Discard all items."""
        with self._lock:
            self._buf.clear()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------

    @property
    def capacity(self) -> int:
        """Maximum number of items the buffer holds."""
        return self._capacity

    def __len__(self) -> int:
        with self._lock:
            return len(self._buf)

    def __repr__(self) -> str:
        return f"RingBuffer(capacity={self._capacity}, len={len(self)})"
