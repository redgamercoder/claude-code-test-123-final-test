"""Disk-space monitor and auto-cleanup for recorded clips."""

import logging
import os
import shutil
from pathlib import Path
from typing import Optional

from src.config import StorageConfig

logger = logging.getLogger(__name__)

BYTES_PER_GB = 1024 ** 3


def free_space_gb(path: str) -> float:
    """Return free disk space in GB for the filesystem containing *path*.

    Args:
        path: Any path on the target filesystem.

    Returns:
        Free space in gigabytes.
    """
    stat = shutil.disk_usage(path)
    return stat.free / BYTES_PER_GB


def check_and_enforce_storage(config: StorageConfig, output_dir: str) -> bool:
    """Check free space and optionally delete oldest clips to reclaim it.

    Args:
        config: Storage configuration section.
        output_dir: Root clips directory (e.g. /home/pi/clips).

    Returns:
        True if there is sufficient free space to record, False otherwise.
    """
    free = free_space_gb(output_dir)
    if free >= config.min_free_gb:
        return True

    logger.warning(
        "Low storage: %.2f GB free (minimum %.2f GB)", free, config.min_free_gb
    )

    if not config.auto_cleanup_oldest:
        logger.warning("auto_cleanup_oldest is disabled — recording suspended until space is freed")
        return False

    # Delete oldest date-subdirectories until we have enough space
    date_dirs = sorted(
        (d for d in Path(output_dir).iterdir() if d.is_dir()),
        key=lambda d: d.name,
    )

    for oldest_dir in date_dirs:
        if free_space_gb(output_dir) >= config.min_free_gb:
            break
        logger.info("Deleting oldest clips folder: %s", oldest_dir)
        try:
            shutil.rmtree(oldest_dir)
        except OSError:
            logger.exception("Failed to delete %s", oldest_dir)

    free_after = free_space_gb(output_dir)
    if free_after >= config.min_free_gb:
        logger.info("Storage reclaimed — %.2f GB now free", free_after)
        return True

    logger.error(
        "Still insufficient storage after cleanup: %.2f GB free", free_after
    )
    return False


def get_cpu_temp() -> Optional[float]:
    """Read CPU temperature from the Pi thermal zone sysfs.

    Returns:
        Temperature in °C, or None if unavailable.
    """
    thermal_path = "/sys/class/thermal/thermal_zone0/temp"
    try:
        with open(thermal_path) as fh:
            return int(fh.read().strip()) / 1000.0
    except OSError:
        return None


def count_clips_today(output_dir: str) -> int:
    """Return the number of .mp4 files saved today.

    Args:
        output_dir: Root clips directory.

    Returns:
        Integer clip count for today's date subfolder.
    """
    from src.utils.timestamps import now_local

    today = now_local().strftime("%Y-%m-%d")
    today_dir = Path(output_dir) / today
    if not today_dir.exists():
        return 0
    return sum(1 for f in today_dir.iterdir() if f.suffix == ".mp4")
