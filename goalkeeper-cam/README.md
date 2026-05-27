# Goalkeeper Cam

Automatically records soccer goalkeeper training clips. A Raspberry Pi 4 watches the goal area via a wide-angle camera; when a ball enters frame it starts recording (with a 3-second pre-roll) and stops 5 seconds after the ball disappears. Clips are saved as H.264 MP4 with JSON metadata and browsable via a web dashboard.

---

## Hardware

| Component | Part |
|---|---|
| Computer | Raspberry Pi 4 Model B, 8 GB |
| Camera | Raspberry Pi Camera Module 3 Wide (120° FOV) |
| Storage | SanDisk Extreme 128 GB microSDXC (U3/V30/A2) |
| OS | Raspberry Pi OS Bookworm 64-bit (latest) |
| Cooling | Active cooling case with fan |

---

## Installation

Flash **Raspberry Pi OS Bookworm 64-bit** to the SD card, enable SSH, and connect the camera module. Then:

```bash
# Clone the repo
git clone https://github.com/your-org/goalkeeper-cam.git /home/pi/goalkeeper-cam
cd /home/pi/goalkeeper-cam

# Run the one-shot installer (takes ~10 minutes on first run)
chmod +x install.sh
sudo ./install.sh
```

The installer:
1. Installs system packages (libcamera, ffmpeg, python3-ncnn, etc.)
2. Creates a Python venv at `/home/pi/goalkeeper-cam/venv`
3. Installs Python dependencies
4. Downloads `yolov8n.pt` and exports it to NCNN format
5. Creates `/home/pi/clips` and `/home/pi/logs`
6. Installs and enables the `goalkeeper-cam` systemd service

After installation the service starts automatically on boot. To start immediately:

```bash
sudo systemctl start goalkeeper-cam
```

**Dashboard:** open `http://<pi-ip>:8080` from any device on the same Wi-Fi network.

---

## Configuration

Edit `/home/pi/goalkeeper-cam/config.yaml` (or use the Settings page in the dashboard):

```yaml
camera:
  resolution: [1920, 1080]   # Width × Height
  fps: 30
  rotation: 0                # 0 / 90 / 180 / 270

detection:
  model_path: "models/yolov8n_ncnn_model"
  input_size: 320            # YOLO input size (square)
  confidence_threshold: 0.4  # Min ball confidence to trigger recording
  target_class: "sports ball"
  detect_every_n_frames: 3   # Higher = less CPU, more lag

recording:
  preroll_seconds: 3         # Footage prepended before ball detected
  postroll_seconds: 5        # Seconds of no-ball before clip ends
  output_dir: "/home/pi/clips"
  min_clip_duration: 2.0     # Clips shorter than this are auto-deleted

storage:
  min_free_gb: 2.0           # Stop recording below this
  auto_cleanup_oldest: true  # Delete oldest day's clips if low on space

logging:
  level: "INFO"
  log_dir: "/home/pi/logs"
```

After editing, restart the service:

```bash
sudo systemctl restart goalkeeper-cam
```

---

## Running tests

```bash
cd /home/pi/goalkeeper-cam
source venv/bin/activate
pytest tests/ -v
```

---

## Benchmarking

```bash
source venv/bin/activate

# Detection throughput (no camera needed)
python scripts/benchmark.py --detection --detection-frames 200

# Full benchmark including live capture (camera required)
python scripts/benchmark.py --all
```

---

## Viewing clips remotely

Open `http://<pi-ip>:8080/clips` in any browser on the same network. Clips are grouped by date and playable in-browser. You can also mount the Pi's filesystem over SSH:

```bash
# macOS / Linux
sshfs pi@<pi-ip>:/home/pi/clips ~/goalkeeper-clips
```

Or use `rsync`:

```bash
rsync -av pi@<pi-ip>:/home/pi/clips/ ./goalkeeper-clips/
```

---

## Service management

```bash
sudo systemctl status goalkeeper-cam    # current status
sudo systemctl start goalkeeper-cam
sudo systemctl stop goalkeeper-cam
sudo systemctl restart goalkeeper-cam
journalctl -u goalkeeper-cam -f         # live logs
```

---

## Troubleshooting

### Camera not detected
```bash
# Check camera is connected and enabled
libcamera-hello --timeout 1000 --nopreview
# If it fails, enable the camera interface:
sudo raspi-config  # Interface Options → Camera
```

### NCNN model not found
```bash
cd /home/pi/goalkeeper-cam
source venv/bin/activate
python scripts/export_to_ncnn.py --output-dir models
```

### Low detection rate / too many false positives
Adjust `detection.confidence_threshold` in `config.yaml`. Increase it (e.g. `0.6`) to reduce false positives; decrease it for a more sensitive trigger.

### High CPU temperature
The service automatically throttles detection (runs every `2N` frames instead of `N`) when temperature exceeds 80 °C. Ensure the active cooling fan is working. You can monitor temperature in the dashboard.

### Storage fills up quickly
Enable `storage.auto_cleanup_oldest: true` — the service will delete the oldest date folder when free space drops below `min_free_gb`. You can also reduce `camera.resolution` to `[1280, 720]` to cut file sizes roughly in half.

### Clips are cut off / missing pre-roll
The pre-roll buffer needs `preroll_seconds × fps` frames to fill (e.g. 90 frames at 30 fps = 3 seconds). If the ball appears immediately on boot, the buffer may not be full yet — this is expected.

---

## Project structure

```
goalkeeper-cam/
├── config.yaml          # All tunable parameters
├── install.sh           # One-shot installer
├── goalkeeper-cam.service
├── requirements.txt
├── src/
│   ├── main.py          # Entry point
│   ├── config.py        # Config loader + validator
│   ├── camera.py        # Picamera2 capture thread
│   ├── detector.py      # YOLOv8 NCNN detection thread
│   ├── ring_buffer.py   # Pre-roll buffer
│   ├── state_machine.py # IDLE / RECORDING / FINALIZING
│   ├── recorder.py      # H.264 writer thread
│   ├── storage.py       # Disk monitor + cleanup
│   └── web/             # Flask dashboard
├── tests/               # pytest unit tests
├── scripts/
│   ├── export_to_ncnn.py
│   └── benchmark.py
└── models/              # NCNN weights (created by installer)
```
