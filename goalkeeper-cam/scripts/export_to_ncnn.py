"""Download YOLOv8n and export it to NCNN format for the Pi 4."""

import argparse
import logging
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export YOLOv8n → NCNN")
    parser.add_argument(
        "--output-dir",
        default="models",
        help="Directory to write the NCNN model (default: ./models)",
    )
    parser.add_argument(
        "--weights",
        default="yolov8n.pt",
        help="Path to yolov8n.pt, or a URL (ultralytics will download if needed)",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        from ultralytics import YOLO  # type: ignore
    except ImportError:
        logger.error("ultralytics is not installed. Run: pip install ultralytics")
        sys.exit(1)

    logger.info("Loading model: %s", args.weights)
    model = YOLO(args.weights)

    logger.info("Exporting to NCNN (input 320×320)...")
    model.export(
        format="ncnn",
        imgsz=320,
        half=False,         # Pi 4 CPU — no FP16 benefit
        dynamic=False,
        simplify=True,
    )

    # ultralytics writes the NCNN model alongside the weights file
    src = Path(args.weights).with_suffix("").parent / (Path(args.weights).stem + "_ncnn_model")
    if not src.exists():
        # Ultralytics sometimes writes to CWD
        src = Path("yolov8n_ncnn_model")

    dest = output_dir / "yolov8n_ncnn_model"
    if src.resolve() != dest.resolve():
        import shutil
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(src), str(dest))
        logger.info("NCNN model written to %s", dest)
    else:
        logger.info("NCNN model already at %s", dest)


if __name__ == "__main__":
    main()
