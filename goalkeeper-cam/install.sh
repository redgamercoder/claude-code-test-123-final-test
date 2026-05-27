#!/usr/bin/env bash
# Goalkeeper Cam — one-shot installer for Raspberry Pi OS Bookworm 64-bit
set -euo pipefail

INSTALL_DIR="/home/pi/goalkeeper-cam"
VENV_DIR="${INSTALL_DIR}/venv"
CLIPS_DIR="/home/pi/clips"
LOGS_DIR="/home/pi/logs"
SERVICE_NAME="goalkeeper-cam"
MODEL_DIR="${INSTALL_DIR}/models"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== Goalkeeper Cam Installer ==="
echo "Install dir: ${INSTALL_DIR}"

# ---------------------------------------------------------------------------
# 1. System dependencies
# ---------------------------------------------------------------------------
echo "[1/7] Installing system packages..."
sudo apt-get update -y
sudo apt-get install -y \
    python3-pip \
    python3-venv \
    python3-ncnn \
    ffmpeg \
    libopencv-dev \
    python3-opencv \
    libatlas-base-dev \
    libjpeg-dev \
    libpng-dev \
    libtiff-dev \
    v4l-utils \
    git \
    curl \
    jq

# ---------------------------------------------------------------------------
# 2. Copy project to install dir (idempotent)
# ---------------------------------------------------------------------------
echo "[2/7] Copying project files..."
if [ "${SCRIPT_DIR}" != "${INSTALL_DIR}" ]; then
    sudo -u pi rsync -av --exclude=venv --exclude=models "${SCRIPT_DIR}/" "${INSTALL_DIR}/"
fi

# ---------------------------------------------------------------------------
# 3. Python virtual environment
# ---------------------------------------------------------------------------
echo "[3/7] Creating Python venv..."
sudo -u pi python3 -m venv --system-site-packages "${VENV_DIR}"
sudo -u pi "${VENV_DIR}/bin/pip" install --upgrade pip wheel

# Install pip packages (system-site-packages gives us picamera2 + ncnn)
sudo -u pi "${VENV_DIR}/bin/pip" install -r "${INSTALL_DIR}/requirements.txt"

# ---------------------------------------------------------------------------
# 4. Download YOLO model and export to NCNN
# ---------------------------------------------------------------------------
echo "[4/7] Downloading YOLOv8n and exporting to NCNN..."
mkdir -p "${MODEL_DIR}"
chown pi:pi "${MODEL_DIR}"

sudo -u pi "${VENV_DIR}/bin/python" "${INSTALL_DIR}/scripts/export_to_ncnn.py" \
    --output-dir "${MODEL_DIR}"

# ---------------------------------------------------------------------------
# 5. Create directories with correct permissions
# ---------------------------------------------------------------------------
echo "[5/7] Creating clips and logs directories..."
sudo -u pi mkdir -p "${CLIPS_DIR}" "${LOGS_DIR}"
chmod 755 "${CLIPS_DIR}" "${LOGS_DIR}"

# ---------------------------------------------------------------------------
# 6. systemd service
# ---------------------------------------------------------------------------
echo "[6/7] Installing systemd service..."
sudo cp "${INSTALL_DIR}/goalkeeper-cam.service" "/etc/systemd/system/${SERVICE_NAME}.service"
sudo systemctl daemon-reload
sudo systemctl enable "${SERVICE_NAME}.service"

# ---------------------------------------------------------------------------
# 7. Verify USB camera is accessible
# ---------------------------------------------------------------------------
echo "[7/7] Verifying USB camera..."
if v4l2-ctl --list-devices 2>/dev/null | grep -q "video"; then
    echo "USB camera detected:"
    v4l2-ctl --list-devices 2>/dev/null
else
    echo "WARNING: No USB camera detected. Plug in the Logitech camera and check 'v4l2-ctl --list-devices'."
fi

echo ""
echo "=== Installation complete ==="
echo "Start now:  sudo systemctl start ${SERVICE_NAME}"
echo "Dashboard:  http://$(hostname -I | awk '{print $1}'):8080"
echo "Logs:       journalctl -u ${SERVICE_NAME} -f"
