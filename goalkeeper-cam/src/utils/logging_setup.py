"""Centralised logging configuration with rotating file handler."""

import logging
import logging.handlers
import os
from pathlib import Path


def setup_logging(log_dir: str, level: str = "INFO") -> None:
    """Configure root logger with console + rotating file handlers.

    Args:
        log_dir: Directory where log files are written.
        level: Logging level string (DEBUG, INFO, WARNING, ERROR).
    """
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    log_path = os.path.join(log_dir, "goalkeeper-cam.log")

    numeric_level = getattr(logging, level.upper(), logging.INFO)

    root = logging.getLogger()
    root.setLevel(numeric_level)

    # Avoid duplicate handlers when called more than once (e.g. in tests)
    if root.handlers:
        return

    fmt = logging.Formatter(
        "%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    root.addHandler(ch)

    # Rotating file: 10 MB × 5 backups
    fh = logging.handlers.RotatingFileHandler(
        log_path,
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    fh.setFormatter(fmt)
    root.addHandler(fh)
