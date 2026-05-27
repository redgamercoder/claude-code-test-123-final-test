"""Flask web dashboard — status, clip browser, settings."""

import json
import logging
import os
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List

import psutil
import yaml
from flask import (
    Flask,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)

from src.config import AppConfig, load_config, save_config
from src.ring_buffer import RingBuffer
from src.state_machine import StateMachine
from src.storage import count_clips_today, free_space_gb, get_cpu_temp
from src.utils.timestamps import monotonic

logger = logging.getLogger(__name__)

_START_TIME = time.time()


def create_app(
    cfg: AppConfig,
    sm: StateMachine,
    preroll_buf: RingBuffer,
    clip_counter: list,
) -> Flask:
    """Factory that builds and returns the Flask application.

    Args:
        cfg: Live application configuration (may be mutated by settings page).
        sm: State machine (read-only from web context).
        preroll_buf: Pre-roll buffer (read-only).
        clip_counter: Shared clip counter list.

    Returns:
        Configured Flask app.
    """
    template_dir = Path(__file__).parent / "templates"
    static_dir = Path(__file__).parent / "static"
    app = Flask(__name__, template_folder=str(template_dir), static_folder=str(static_dir))
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

    # ----------------------------------------------------------------
    # Context helpers
    # ----------------------------------------------------------------

    def _status_dict() -> Dict[str, Any]:
        temp = get_cpu_temp()
        uptime_s = time.time() - _START_TIME
        free = free_space_gb(cfg.recording.output_dir)
        return {
            "state": sm.state.name,
            "cpu_temp_c": round(temp, 1) if temp is not None else None,
            "free_disk_gb": round(free, 2),
            "uptime_seconds": int(uptime_s),
            "clips_today": count_clips_today(cfg.recording.output_dir),
            "preroll_frames": len(preroll_buf),
        }

    def _clips_by_date() -> List[Dict]:
        """Return clip metadata grouped by date, newest first."""
        output_dir = Path(cfg.recording.output_dir)
        if not output_dir.exists():
            return []

        dates = []
        for date_dir in sorted(output_dir.iterdir(), reverse=True):
            if not date_dir.is_dir():
                continue
            clips = []
            for mp4 in sorted(date_dir.glob("*.mp4"), reverse=True):
                meta_path = mp4.with_suffix(".json")
                meta = {}
                if meta_path.exists():
                    try:
                        with open(meta_path) as fh:
                            meta = json.load(fh)
                    except (json.JSONDecodeError, OSError):
                        pass
                clips.append({
                    "filename": mp4.name,
                    "path": str(mp4),
                    "size_mb": round(mp4.stat().st_size / 1024 / 1024, 1),
                    "duration": meta.get("duration_seconds", "?"),
                    "date": date_dir.name,
                })
            if clips:
                dates.append({"date": date_dir.name, "clips": clips})
        return dates

    # ----------------------------------------------------------------
    # Routes
    # ----------------------------------------------------------------

    @app.route("/")
    def index():
        return render_template("index.html", status=_status_dict(), cfg=cfg)

    @app.route("/clips")
    def clips():
        return render_template("clips.html", dates=_clips_by_date())

    @app.route("/settings", methods=["GET", "POST"])
    def settings():
        if request.method == "POST":
            try:
                data = request.get_json(force=True)
                # Merge into current config and persist
                _apply_settings(cfg, data)
                save_config(cfg)
                return jsonify({"ok": True})
            except Exception as exc:
                logger.exception("Settings save error")
                return jsonify({"ok": False, "error": str(exc)}), 400
        return render_template("settings.html", cfg=cfg)

    @app.route("/api/status")
    def api_status():
        return jsonify(_status_dict())

    @app.route("/api/clips")
    def api_clips():
        return jsonify(_clips_by_date())

    @app.route("/clips/download/<date>/<filename>")
    def download_clip(date: str, filename: str):
        clip_path = Path(cfg.recording.output_dir) / date / filename
        if not clip_path.exists() or clip_path.suffix != ".mp4":
            abort(404)
        return send_file(str(clip_path), as_attachment=True)

    @app.route("/clips/play/<date>/<filename>")
    def play_clip(date: str, filename: str):
        clip_path = Path(cfg.recording.output_dir) / date / filename
        if not clip_path.exists() or clip_path.suffix != ".mp4":
            abort(404)
        return send_file(str(clip_path), mimetype="video/mp4")

    @app.route("/clips/delete/<date>/<filename>", methods=["POST"])
    def delete_clip(date: str, filename: str):
        clip_path = Path(cfg.recording.output_dir) / date / filename
        if not clip_path.exists() or clip_path.suffix != ".mp4":
            abort(404)
        clip_path.unlink()
        json_path = clip_path.with_suffix(".json")
        if json_path.exists():
            json_path.unlink()
        return jsonify({"ok": True})

    return app


def _apply_settings(cfg: AppConfig, data: dict) -> None:
    """Merge a flat settings dict from the web form into the live config."""
    # camera
    if "fps" in data:
        cfg.camera.fps = int(data["fps"])
    # detection
    if "confidence_threshold" in data:
        cfg.detection.confidence_threshold = float(data["confidence_threshold"])
    if "detect_every_n_frames" in data:
        cfg.detection.detect_every_n_frames = int(data["detect_every_n_frames"])
    # recording
    if "preroll_seconds" in data:
        cfg.recording.preroll_seconds = float(data["preroll_seconds"])
    if "postroll_seconds" in data:
        cfg.recording.postroll_seconds = float(data["postroll_seconds"])
    if "min_clip_duration" in data:
        cfg.recording.min_clip_duration = float(data["min_clip_duration"])
    # storage
    if "min_free_gb" in data:
        cfg.storage.min_free_gb = float(data["min_free_gb"])
    if "auto_cleanup_oldest" in data:
        cfg.storage.auto_cleanup_oldest = bool(data["auto_cleanup_oldest"])
