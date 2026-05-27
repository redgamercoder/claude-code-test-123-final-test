# Goalkeeper Cam — Complete Setup Guide
### For complete beginners. No experience needed.

This guide walks you through everything from unboxing your Raspberry Pi to having a fully automatic goalkeeper recording system running. Take it one step at a time. Each step tells you exactly what to do and what to expect.

---

## What You're Building

A small computer (Raspberry Pi) sits near your goal with a camera pointed at it. Whenever a ball enters the frame, it automatically starts recording. When the ball is gone for 5 seconds, it stops and saves the clip. You can then watch all your clips from your phone or laptop through a web page — no app needed.

---

## What You Need to Buy

| Item | Where to get it | Approx cost |
|---|---|---|
| Raspberry Pi 4 Model B — 8GB | raspberrypi.com, Amazon, Adafruit | $75 |
| Raspberry Pi Camera Module 3 Wide | raspberrypi.com, Amazon | $35 |
| SanDisk Extreme microSD 128GB (U3/V30/A2) | Amazon | $20 |
| Micro HDMI to HDMI cable (for initial setup) | Amazon | $8 |
| USB-C power supply (official Pi one is best) | raspberrypi.com, Amazon | $12 |
| Active cooling case with fan | Amazon (search "Pi 4 active cooling case") | $15 |
| Camera ribbon cable extension (optional, 50cm) | Amazon | $7 |

**You also need:**
- A Mac or Windows laptop
- A USB keyboard and mouse (just for first boot, or skip with the SSH trick below)
- An HDMI monitor or TV (just for first boot, or skip with the SSH trick below)
- Your home Wi-Fi password

---

## Overview of Steps

1. Assemble the hardware
2. Flash the SD card (install the operating system)
3. First boot and basic setup
4. Copy the goalkeeper-cam software onto the Pi
5. Run the installer
6. Point the camera and test it
7. Using the dashboard on your phone

---

---

# PART 1 — Assemble the Hardware

## Step 1 — Put the Pi in its case

1. Open the active cooling case packaging. Read its specific instructions — they vary by brand but generally:
2. Peel the thermal pads and stick them onto the chips on the Pi board (the big silver squares)
3. Seat the Pi board into the bottom half of the case
4. Attach the fan connector to the small 4-pin header on the Pi board (it only fits one way)
5. Snap the top of the case on
6. The fan may start spinning immediately when powered — that's normal and good

## Step 2 — Attach the camera

The camera uses a flat ribbon cable that plugs into a slot on the Pi called the CSI port.

1. Find the CSI connector on the Pi — it's a thin white slot near the HDMI ports, labelled "CAMERA"
2. Gently pull the two plastic ears on the sides of the connector outward — it unlocks
3. Slide the ribbon cable in with the blue/silver contacts facing toward the HDMI ports
4. Push the plastic ears back in to lock the cable
5. The camera board itself should face outward with the lens pointing away from you

> **Important:** The ribbon cable is fragile. Don't bend it sharply. If the camera isn't detected later, the most common cause is the cable not being fully seated — push it in firmly and evenly.

## Step 3 — Insert the SD card

The microSD card slot is on the underside of the Pi. Slide the card in with the gold contacts facing up, until it clicks. It should sit flush — don't force it.

---

---

# PART 2 — Flash the SD Card

"Flashing" means writing the operating system onto the SD card. You do this from your Mac or Windows laptop.

## Step 4 — Download Raspberry Pi Imager

1. Go to **raspberrypi.com/software** on your laptop
2. Download **Raspberry Pi Imager** for your operating system (Mac or Windows)
3. Install and open it

## Step 5 — Flash the SD card

1. Plug the SD card into your laptop (use a USB card reader if your laptop has no SD slot — most microSD cards come with a full-size adapter)
2. Open Raspberry Pi Imager
3. Click **Choose Device** → select **Raspberry Pi 4**
4. Click **Choose OS** → select **Raspberry Pi OS (64-bit)** — it should say "Bookworm" in the description. Make sure it's the full desktop version, not Lite.
5. Click **Choose Storage** → select your SD card (should show ~128GB)

## Step 6 — Configure Wi-Fi and SSH before flashing (saves a lot of hassle)

Before clicking Write, click the **gear icon ⚙️** (or it may say "Edit Settings"). This lets you pre-configure the Pi so you never need a keyboard or monitor.

Fill in:
- **Hostname:** `raspberrypi` (or anything you like, e.g. `goalkeepercam`)
- **Enable SSH:** tick this box, select "Use password authentication"
- **Username:** `pi`
- **Password:** choose something you'll remember (e.g. `goalkeeper123`)
- **Configure Wi-Fi:** tick this, enter your Wi-Fi network name and password exactly
- **Wi-Fi country:** set this to your country

Click **Save**, then click **Write**. It will ask for your laptop password. Wait 3–5 minutes for it to finish. You'll see a "Write Successful" message.

7. Eject the SD card safely from your laptop.

---

---

# PART 3 — Copy the Software onto the SD Card

Now you need to get the goalkeeper-cam software onto the SD card before putting it in the Pi.

## Step 7 — Find the setup file

In this conversation, scroll up and find the file called **`goalkeeper-cam-setup.sh`** that was sent to you. Download it. It should land in your Downloads folder.

## Step 8 — Copy it to the SD card

Re-insert the SD card into your laptop. It should mount as a drive called **`bootfs`** (on Mac it appears on your Desktop or in Finder under Locations).

**On Mac:**
Open Terminal (press Command+Space, type Terminal, press Enter) and run:

```bash
cp ~/Downloads/goalkeeper-cam-setup.sh /Volumes/bootfs/
```

**On Windows:**
The SD card will appear as a drive in File Explorer (e.g. `D:\`). Simply drag `goalkeeper-cam-setup.sh` into the root of that drive.

Once copied, eject the SD card safely.

---

---

# PART 4 — First Boot

## Step 9 — Boot the Pi

1. Insert the SD card into the Pi (gold contacts up, push until it clicks)
2. If you're using a monitor for first setup: plug in the micro HDMI cable, keyboard, and mouse
3. Plug in the USB-C power cable last — the Pi turns on automatically when powered
4. The green LED on the Pi will flicker as it boots. First boot takes about 2 minutes.

If you configured Wi-Fi in Step 6, the Pi will connect to your network automatically. If not, you'll need a monitor and keyboard to connect manually.

## Step 10 — Find your Pi's IP address

You need the IP address to talk to your Pi from your laptop or phone. There are a few ways:

**Option A — Check your router:**
Log into your home router (usually at `192.168.1.1` or `192.168.0.1` in your browser). Look for a list of connected devices. You should see `raspberrypi` (or whatever hostname you set).

**Option B — Use a network scanner app:**
On your phone, download **Network Scanner** (iOS) or **Fing** (iOS/Android). Scan your network and look for `raspberrypi`.

**Option C — If you have a monitor connected:**
Open the terminal on the Pi and type:
```bash
hostname -I
```
The first number is your IP, e.g. `192.168.1.42`

Write this number down. You'll use it a lot.

---

---

# PART 5 — SSH Into Your Pi

SSH lets you type commands on your Pi from your laptop over Wi-Fi — no keyboard or monitor needed on the Pi.

## Step 11 — Connect via SSH

**On Mac:**
Open Terminal and type (replace the IP with yours):
```bash
ssh pi@192.168.1.42
```

It will say something like:
```
The authenticity of host '192.168.1.42' can't be established. Are you sure you want to continue? (yes/no)
```
Type `yes` and press Enter.

Then enter the password you set in Step 6.

You should now see a prompt like:
```
pi@raspberrypi:~ $
```

You're in. Everything you type now runs on the Pi.

**On Windows:**
Open **PowerShell** (search for it in the Start menu) and type the same command:
```bash
ssh pi@192.168.1.42
```

---

---

# PART 6 — Extract the Software

## Step 12 — Run the setup script

The setup script you copied to the SD card is now accessible on the Pi at `/boot/firmware/goalkeeper-cam-setup.sh`. Run it:

```bash
bash /boot/firmware/goalkeeper-cam-setup.sh
```

You'll see it print something like:
```
Extracting goalkeeper-cam to /home/pi/goalkeeper-cam...
Files extracted to /home/pi/goalkeeper-cam
Now run: cd /home/pi/goalkeeper-cam && sudo ./install.sh
```

This creates all the project files in `/home/pi/goalkeeper-cam`. Nothing is installed yet — that happens in the next step.

---

---

# PART 7 — Run the Installer

## Step 13 — Run install.sh

This is the big step. The installer will:
- Download and install all required software packages
- Set up the Python environment
- Download the AI ball-detection model (YOLOv8)
- Convert the model to run efficiently on the Pi
- Set up the goalkeeper-cam as a background service that starts on boot

Run it:
```bash
cd /home/pi/goalkeeper-cam
sudo ./install.sh
```

**This will take 10–20 minutes.** You'll see a lot of text scrolling past — that's normal. Just let it run. Don't close the terminal.

You'll know it's done when you see:
```
=== Installation complete ===
Start now:  sudo systemctl start goalkeeper-cam
Dashboard:  http://192.168.1.42:8080
Logs:       journalctl -u goalkeeper-cam -f
```

## Step 14 — Start the service

```bash
sudo systemctl start goalkeeper-cam
```

Wait about 10 seconds, then check it's running:
```bash
sudo systemctl status goalkeeper-cam
```

You should see `Active: active (running)` in green. If you see an error, see the Troubleshooting section at the bottom.

---

---

# PART 8 — Set Up the Camera Position

## Step 15 — Mount the camera

The camera needs a clear view of the goal area. Some options:
- **Zip-tie** the camera to a goalpost or crossbar
- **Mount it on a tripod** behind or to the side of the goal
- **Point it from above** if you can mount it on a fence or wall

The Camera Module 3 Wide has a 120° field of view, so you don't need to be far back. 2–4 metres from the goal should cover the whole face of it.

Aim the camera so the **entire goal mouth is visible** with some space around it. The ball needs to enter the frame for recording to trigger.

## Step 16 — Check the camera view

You can check what the camera sees from your laptop. On the Pi, run:
```bash
libcamera-hello --timeout 5000
```

If you have a monitor attached it will show a 5-second preview. If not, you can take a still image and copy it to your laptop:
```bash
libcamera-jpeg -o /tmp/test.jpg
```
Then on your laptop:
```bash
scp pi@192.168.1.42:/tmp/test.jpg ~/Desktop/
```
Open `test.jpg` on your desktop to see what the camera sees.

---

---

# PART 9 — Using the Dashboard

## Step 17 — Open the dashboard

On any device connected to your Wi-Fi — phone, laptop, tablet — open a browser and go to:
```
http://192.168.1.42:8080
```
(Use your Pi's actual IP address)

You'll see the goalkeeper-cam dashboard with:
- **Current state** — IDLE (waiting for a ball) or RECORDING
- **Free disk space**
- **CPU temperature**
- **How many clips recorded today**

## Step 18 — Watch your clips

Click **Clips** in the top navigation. Your recordings are grouped by date. Click any clip to play it directly in the browser. You can also download or delete clips from here.

## Step 19 — Adjust settings if needed

Click **Settings** in the top navigation. Key things to adjust:

- **Confidence Threshold** — how sure the AI needs to be that it's a ball before triggering. Default is `0.4` (40%). If it's recording random things that aren't balls, increase this to `0.6`. If it's missing real balls, decrease it to `0.3`.
- **Pre-roll seconds** — how many seconds before the ball appears get included in the clip. Default is 3 seconds.
- **Post-roll seconds** — how many seconds after the ball disappears before the clip ends. Default is 5 seconds.

Click **Save Settings** after any changes. The service picks them up automatically.

---

---

# PART 10 — Making It Permanent

## Step 20 — Auto-start on boot (already done)

The installer already set this up. Every time the Pi powers on, goalkeeper-cam starts automatically after about 10 seconds. You don't need to do anything.

To verify:
```bash
sudo systemctl is-enabled goalkeeper-cam
```
It should say `enabled`.

## Step 21 — Power it in the field

For outdoor use you need a power source. Options:
- **Long USB-C cable** from a nearby outdoor socket
- **Portable battery pack** — use one rated at 5V/3A or higher (check it supports the output current). A 20,000mAh pack gives roughly 8–10 hours of runtime.
- **PoE hat** — powers the Pi through the ethernet cable if you have ethernet nearby

---

---

# Troubleshooting

### The service won't start
Check the logs for an error message:
```bash
journalctl -u goalkeeper-cam -n 50
```
The most common causes are camera not detected (see below) or the AI model not downloaded (re-run `sudo ./install.sh`).

### Camera not detected
```bash
libcamera-hello --timeout 1000 --nopreview
```
If this fails, the camera isn't being seen by the Pi. Check:
1. The ribbon cable is fully pushed in at both ends (Pi and camera board)
2. The cable isn't inserted backwards (contacts facing the wrong way)
3. Run `sudo raspi-config` → Interface Options → Camera → Enable, then reboot

### Dashboard won't load
1. Make sure the service is running: `sudo systemctl status goalkeeper-cam`
2. Make sure your phone/laptop is on the same Wi-Fi as the Pi
3. Double-check the IP address hasn't changed (routers sometimes reassign IPs — see below to fix this)

### Pi's IP address keeps changing
Log into your router and assign a **static/reserved IP** to the Pi's MAC address. Look for "DHCP Reservation" or "Address Reservation" in your router settings. This means the Pi always gets the same IP.

### It's recording things that aren't balls
Increase `confidence_threshold` in Settings to `0.6` or `0.7`. Also check the camera isn't pointed at anything with a circular shape (lights, wheels, people's heads) — reposition if needed.

### It's missing balls
Decrease `confidence_threshold` to `0.3`. Also make sure the ball passes through the middle of the frame — detections near the very edges of the image are less reliable.

### Storage is filling up
The system auto-deletes the oldest day's clips when free space drops below 2GB (configurable in Settings). If you want clips to last longer, plug in a USB drive:
```bash
sudo mkdir /mnt/usb
sudo mount /dev/sda1 /mnt/usb
```
Then change `output_dir` in Settings to `/mnt/usb/clips`.

### High CPU temperature warning in dashboard
Make sure the fan in the case is spinning — check the connector is firmly seated on the Pi board. Outdoors in direct sun, the Pi can get warm. The system automatically reduces detection frequency if it gets too hot, so it will protect itself.

### How to update the software
When new versions are available, SSH into the Pi and:
```bash
cd /home/pi/goalkeeper-cam
git pull
sudo systemctl restart goalkeeper-cam
```

---

---

# Quick Reference Card

Print this out and stick it to the Pi case.

```
Goalkeeper Cam — Quick Reference

Dashboard:    http://[PI IP]:8080
SSH:          ssh pi@[PI IP]

Start:        sudo systemctl start goalkeeper-cam
Stop:         sudo systemctl stop goalkeeper-cam
Restart:      sudo systemctl restart goalkeeper-cam
Status:       sudo systemctl status goalkeeper-cam
Live logs:    journalctl -u goalkeeper-cam -f

Clips folder: /home/pi/clips
Config file:  /home/pi/goalkeeper-cam/config.yaml
Logs folder:  /home/pi/logs
```

---

*Built for Raspberry Pi 4 + Camera Module 3 Wide + Raspberry Pi OS Bookworm 64-bit*
