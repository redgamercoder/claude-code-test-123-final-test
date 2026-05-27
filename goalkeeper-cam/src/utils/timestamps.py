"""Timestamp helpers used across the project."""

import time
from datetime import datetime, timezone


def now_utc() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(tz=timezone.utc)


def now_local() -> datetime:
    """Return current local datetime."""
    return datetime.now()


def monotonic() -> float:
    """Return monotonic clock value in seconds (for duration measurement)."""
    return time.monotonic()


def clip_filename(base_dir: str, clip_index: int) -> str:
    """Build a canonical clip filename.

    Args:
        base_dir: Root output directory (e.g. /home/pi/clips).
        clip_index: Sequential clip number padded to 3 digits.

    Returns:
        Absolute path string like /home/pi/clips/2024-06-01/2024-06-01_14-30-00_clip_001.mp4
    """
    now = now_local()
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H-%M-%S")
    filename = f"{date_str}_{time_str}_clip_{clip_index:03d}.mp4"
    import os

    return os.path.join(base_dir, date_str, filename)
