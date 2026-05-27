"""Tests for src.config — loading, validation, and saving."""

import os
import textwrap

import pytest
import yaml

from src.config import AppConfig, load_config, save_config


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def write_config(tmp_path, content: str) -> str:
    p = tmp_path / "config.yaml"
    p.write_text(textwrap.dedent(content))
    return str(p)


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def test_load_defaults(tmp_path):
    p = write_config(tmp_path, "{}")
    cfg = load_config(p)
    assert cfg.camera.fps == 30
    assert cfg.detection.confidence_threshold == pytest.approx(0.4)
    assert cfg.recording.preroll_seconds == pytest.approx(3.0)
    assert cfg.storage.min_free_gb == pytest.approx(2.0)


def test_load_overrides_values(tmp_path):
    p = write_config(
        tmp_path,
        """
        camera:
          fps: 60
          resolution: [1280, 720]
        detection:
          confidence_threshold: 0.7
        """,
    )
    cfg = load_config(p)
    assert cfg.camera.fps == 60
    assert cfg.camera.resolution == [1280, 720]
    assert cfg.detection.confidence_threshold == pytest.approx(0.7)


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        load_config("/tmp/does_not_exist_goalkeeper_cam.yaml")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def test_invalid_fps_raises(tmp_path):
    p = write_config(tmp_path, "camera:\n  fps: -1\n")
    with pytest.raises(ValueError, match="fps"):
        load_config(p)


def test_invalid_confidence_raises(tmp_path):
    p = write_config(tmp_path, "detection:\n  confidence_threshold: 1.5\n")
    with pytest.raises(ValueError, match="confidence"):
        load_config(p)


def test_invalid_min_free_gb_raises(tmp_path):
    p = write_config(tmp_path, "storage:\n  min_free_gb: 0\n")
    with pytest.raises(ValueError, match="min_free_gb"):
        load_config(p)


def test_invalid_resolution_raises(tmp_path):
    p = write_config(tmp_path, "camera:\n  resolution: [0, 1080]\n")
    with pytest.raises(ValueError, match="resolution"):
        load_config(p)


# ---------------------------------------------------------------------------
# Round-trip save/load
# ---------------------------------------------------------------------------


def test_save_and_reload(tmp_path):
    p = write_config(tmp_path, "{}")
    cfg = load_config(p)
    cfg.camera.fps = 60
    cfg.detection.confidence_threshold = 0.55
    save_config(cfg, str(p))

    cfg2 = load_config(str(p))
    assert cfg2.camera.fps == 60
    assert cfg2.detection.confidence_threshold == pytest.approx(0.55)


def test_save_is_atomic(tmp_path):
    """save_config should write a .tmp file and rename — verify no .tmp remains."""
    p = write_config(tmp_path, "{}")
    cfg = load_config(p)
    save_config(cfg, str(p))
    tmp_files = list(tmp_path.glob("*.tmp"))
    assert tmp_files == []
