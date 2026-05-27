"""Configuration loader and validator for goalkeeper-cam."""

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import yaml

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")


# ---------------------------------------------------------------------------
# Dataclasses — one per top-level YAML key
# ---------------------------------------------------------------------------


@dataclass
class CameraConfig:
    resolution: List[int] = field(default_factory=lambda: [1920, 1080])
    fps: int = 30
    rotation: int = 0
    device: str = "0"  # integer index or /dev/videoN path


@dataclass
class DetectionConfig:
    model_path: str = "models/yolov8n_ncnn_model"
    input_size: int = 320
    confidence_threshold: float = 0.4
    target_class: str = "sports ball"
    detect_every_n_frames: int = 3


@dataclass
class RecordingConfig:
    preroll_seconds: float = 3.0
    postroll_seconds: float = 5.0
    output_dir: str = "/home/pi/clips"
    min_clip_duration: float = 2.0


@dataclass
class StorageConfig:
    min_free_gb: float = 2.0
    auto_cleanup_oldest: bool = True


@dataclass
class LoggingConfig:
    level: str = "INFO"
    log_dir: str = "/home/pi/logs"


@dataclass
class AppConfig:
    camera: CameraConfig = field(default_factory=CameraConfig)
    detection: DetectionConfig = field(default_factory=DetectionConfig)
    recording: RecordingConfig = field(default_factory=RecordingConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------


def _coerce(dataclass_type, raw: dict):
    """Recursively build a dataclass from a raw dict, ignoring unknown keys."""
    import dataclasses

    fields = {f.name: f for f in dataclasses.fields(dataclass_type)}
    kwargs = {}
    for name, f in fields.items():
        if name in raw:
            val = raw[name]
            # Recurse if the field type is itself a dataclass
            if dataclasses.is_dataclass(f.type):
                kwargs[name] = _coerce(f.type, val)
            else:
                kwargs[name] = val
    return dataclass_type(**kwargs)


def load_config(path: Optional[str] = None) -> AppConfig:
    """Load and validate config.yaml, returning an AppConfig.

    Args:
        path: Optional override path. Falls back to DEFAULT_CONFIG_PATH.

    Returns:
        Populated AppConfig dataclass.

    Raises:
        FileNotFoundError: If the config file does not exist.
        ValueError: If required values fail validation.
    """
    config_path = path or DEFAULT_CONFIG_PATH
    if not Path(config_path).exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, "r") as fh:
        raw = yaml.safe_load(fh) or {}

    cfg = AppConfig(
        camera=_coerce(CameraConfig, raw.get("camera", {})),
        detection=_coerce(DetectionConfig, raw.get("detection", {})),
        recording=_coerce(RecordingConfig, raw.get("recording", {})),
        storage=_coerce(StorageConfig, raw.get("storage", {})),
        logging=_coerce(LoggingConfig, raw.get("logging", {})),
    )

    _validate(cfg)
    logger.info("Configuration loaded from %s", config_path)
    return cfg


def _validate(cfg: AppConfig) -> None:
    """Raise ValueError if the config contains obviously bad values."""
    cam = cfg.camera
    if len(cam.resolution) != 2 or any(v <= 0 for v in cam.resolution):
        raise ValueError(f"camera.resolution must be [W, H] with positive integers: {cam.resolution}")
    if cam.fps <= 0:
        raise ValueError(f"camera.fps must be positive: {cam.fps}")

    det = cfg.detection
    if not (0.0 < det.confidence_threshold <= 1.0):
        raise ValueError(f"detection.confidence_threshold must be in (0, 1]: {det.confidence_threshold}")
    if det.detect_every_n_frames < 1:
        raise ValueError(f"detection.detect_every_n_frames must be >= 1: {det.detect_every_n_frames}")

    rec = cfg.recording
    if rec.preroll_seconds < 0:
        raise ValueError(f"recording.preroll_seconds must be >= 0: {rec.preroll_seconds}")
    if rec.postroll_seconds <= 0:
        raise ValueError(f"recording.postroll_seconds must be > 0: {rec.postroll_seconds}")

    if cfg.storage.min_free_gb <= 0:
        raise ValueError(f"storage.min_free_gb must be > 0: {cfg.storage.min_free_gb}")


def save_config(cfg: AppConfig, path: Optional[str] = None) -> None:
    """Serialize AppConfig back to YAML.

    Args:
        cfg: Configuration to save.
        path: Destination path; defaults to DEFAULT_CONFIG_PATH.
    """
    import dataclasses

    config_path = path or DEFAULT_CONFIG_PATH

    def to_dict(obj):
        if dataclasses.is_dataclass(obj):
            return {f.name: to_dict(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
        return obj

    raw = to_dict(cfg)
    tmp_path = config_path + ".tmp"
    with open(tmp_path, "w") as fh:
        yaml.safe_dump(raw, fh, default_flow_style=False, sort_keys=False)
    os.replace(tmp_path, config_path)
    logger.info("Configuration saved to %s", config_path)
