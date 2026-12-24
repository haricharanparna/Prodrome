# Setting up the Jetson Nano 2GB for Prodrome (wired bedside setup)

For the kit your friend has: Jetson Nano 2GB Developer Kit, JetPack 4.x (Ubuntu 18.04, Python 3.6).
Wiring and parts are in [HARDWARE_PLAN.md](HARDWARE_PLAN.md).

## 1. Flash and first boot

1. Flash NVIDIA's Jetson Nano **2GB** SD card image to a 64 GB+ high-endurance microSD card (balenaEtcher).
2. First boot with keyboard, mouse and HDMI. Finish Ubuntu setup and join Wi-Fi with the kit's USB adapter.
3. Enable SSH, then work from a laptop over Wi-Fi from here on (you'll need the HDMI cable off later for safety).
4. Add swap (2 GB RAM is tight):
   ```bash
   sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   ```

## 2. Camera driver (Raspberry Pi HQ camera)

JetPack 4 doesn't support the HQ camera's IMX477 sensor out of the box. Install Arducam's
IMX477 driver for Jetson Nano (follow Arducam's instructions for your exact JetPack version),
reboot, then check:
```bash
ls /dev/video0
gst-launch-1.0 nvarguscamerasrc num-buffers=30 ! fakesink    # should run without errors
```
A USB webcam works without a driver: use `--camera usb0` below.

## 2b. Enable SPI (only for the optional ECG chip)

```bash
sudo /opt/nvidia/jetson-io/jetson-io.py
```
Choose *Configure Jetson 40pin Header* → *Configure header pins manually* → enable **spi1**,
save and reboot. Then `ls /dev/spidev*` should list `/dev/spidev0.0`.
(jetson-io ships with JetPack 4.5 and later. On older images, update JetPack first.)

## 3. Permissions

```bash
sudo usermod -aG i2c $USER            # I2C without sudo
sudo groupadd -f spi && sudo usermod -aG spi $USER
echo 'KERNEL=="spidev*", GROUP="spi", MODE="0660"' | sudo tee /etc/udev/rules.d/99-spidev.rules
sudo reboot
```

## 4. Python packages

```bash
sudo apt update
sudo apt install -y python3-pip python3-dev i2c-tools libopenblas-dev gfortran
python3 -m pip install --upgrade pip
python3 -m pip install numpy "scipy>=1.1" smbus2 spidev dataclasses
# OpenCV for the camera: JetPack ships python3-opencv (with GStreamer); check with
python3 -c "import cv2; print(cv2.__version__)"
```
- `scipy` may compile from source on the Nano and take a long time. Let it finish.
  Ubuntu 18.04's own `python3-scipy` is too old (the code needs `find_peaks`, scipy 1.1+).
- `dataclasses` is a backport needed on Python 3.6.
- Python 3.6 is checked automatically: `tests/test_py36_compat.py` fails if code the Jetson runs uses newer Python.

Copy this project folder to the Nano (`scp -r` from the laptop, or a USB stick).

## 5. Check the camera and the wiring

```bash
python3 -m prodrome.camera --preview      # saves camera_check.jpg in ~/prodrome-recordings, with the chest box drawn
python3 -m prodrome.camera                # 30 s: breathing, movement, heart rate + quality
```


```bash
sudo i2cdetect -y -r 1                      # expect 18 48 55 (LIS3DH, TMP117, SEN-15219 pulse board)
cd prodrome-project
python3 -m prodrome.jetson_sensors --check
```
Each sensor prints `OK` or `NOT FOUND`. For NOT FOUND, check 3.3 V/GND, SDA/SCL swapped, the
TMP117 ADD0 pins, and the pulse board's RST/MFIO wires (pins 31/29). The motion board is found automatically
(LIS3DH at 0x18/0x19, MPU-6050 at 0x68 or LSM6DSO at 0x6A/0x6B).
No ECG attached yet? Add `--spi none`.

## 6. Record

Remember: **power bank only, and no HDMI or wall-powered cables, while sensors are on a person.**
```bash
# a 30 s window every 5 minutes, print vitals and save raw data
python3 -m prodrome.jetson_sensors --sink features --sink record

# a window every 30 s (good for testing), stop after 10
python3 -m prodrome.jetson_sensors --continuous --windows 10 --sink features --sink record
```
Saved data goes in `~/prodrome-recordings/`, outside the project folder (`--outdir` changes it): raw windows (`win-*.npz`), an index, and extracted features.

## 7. Send vital signs to the laptop (recommended)

The Nano only reads the sensors. The laptop runs the AI, so the Nano needs no PyTorch.

1. On the laptop: `prodrome-app --receive`. Windows may ask to allow it through the firewall: allow **private networks** only.
2. Save the pairing code it prints on the Nano:
   ```bash
   nano ~/.prodrome-pair && chmod 600 ~/.prodrome-pair
   ```
3. On the Nano, with the laptop's address:
   ```bash
   python3 -m prodrome.jetson_sensors --continuous --sink send --laptop 192.168.1.20
   ```
The link is encrypted, and only heart rate, breathing, oxygen and skin temperature are sent. If the Wi-Fi drops, up to a day of readings waits
and is sent later. This has been tested with a pretend Jetson on one laptop, not on a real Nano or over real Wi-Fi.

## 7b. Full risk model on the Nano (optional, simulated-data model)

`--sink model` runs the personal baseline, risk model and alert policy. It needs PyTorch:
1. Install NVIDIA's PyTorch wheel for your JetPack version (NVIDIA's "PyTorch for Jetson" page
   lists wheels for JetPack 4.x with Python 3.6), or use NVIDIA's `l4t-pytorch` container.
2. Copy the trained `results/` folder from the laptop (train there, not on the Nano).
3. Run:
   ```bash
   python3 -m prodrome.jetson_sensors --continuous --sink features --sink model
   ```
The code avoids Python 3.7+ syntax and newer-PyTorch-only options, and the model file stores only
plain numbers so older NumPy can load it. It has **not** been run on a real Nano yet, so expect
to fix the odd version issue on the first try.

## 8. Run at boot (optional)

`/etc/systemd/system/prodrome.service`:
```ini
[Unit]
Description=Prodrome bedside recorder
After=network.target

[Service]
User=YOUR_USERNAME
WorkingDirectory=/home/YOUR_USERNAME/prodrome-project
ExecStart=/usr/bin/python3 -m prodrome.jetson_sensors --sink features --sink record
Restart=always

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl daemon-reload && sudo systemctl enable --now prodrome
journalctl -u prodrome -f
```

## Later: the wireless patch

If you build the wearable patch later, the Bluetooth receiver is ready:
`python3 -m prodrome.receiver --simulate --sink features` (needs `pip3 install bleak` and a USB
Bluetooth dongle with a CSR8510 chipset, because the Nano 2GB has no built-in Bluetooth).
The packet format it expects is in `prodrome/protocol.py`.
