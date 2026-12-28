# Setting up the Raspberry Pi 3 for Prodrome (wired bedside setup)

For a Raspberry Pi 3 Model B with Raspberry Pi OS 12 (Python 3.11). The Pi reads the sensors. A laptop runs the SI.
Wiring and parts are in [HARDWARE_PLAN.md](HARDWARE_PLAN.md). **The webcam, the LIS3DH and the TMP117 run on our Raspberry Pi 3. The pulse board hasn't been tried.**

## 1. The card and first start

1. Write Raspberry Pi OS to a microSD card with Raspberry Pi Imager.
2. Connect HDMI, a mouse and a keyboard, then the power (micro-USB, 5 V, 2.5 A).
3. Join Wi-Fi. It is built in.

## 2. Turn on the sensor pins and install

```bash
sudo raspi-config nonint do_i2c 0
sudo apt update
sudo apt install -y git i2c-tools python3-numpy python3-scipy python3-opencv python3-smbus2 python3-spidev python3-rpi.gpio opencv-data
git clone https://github.com/haricharanparna/Prodrome.git
sudo reboot
```
Only the optional ECG chip needs SPI: `sudo raspi-config nonint do_spi 0`.

## 3. Connect one board at a time

Shut down and **unplug the power before you touch a wire**. Use only the 3.3 V pin, never 5 V. After each board:
```bash
cd ~/Prodrome
i2cdetect -y 1                                   # LIS3DH 18, TMP117 48, pulse board 55
python3 -m prodrome.pi_sensors --check --spi none
```
Each sensor prints `OK` or `NOT FOUND`. For NOT FOUND, check 3.3 V and GND, SDA and SCL swapped, and the pulse
board's RST and MFIO wires (pins 31 and 29).

## 4. The camera

Plug the USB webcam in, then:
```bash
ls /dev/video0
python3 -m prodrome.camera --preview             # saves camera_check.jpg in ~/prodrome-recordings, with the chest box drawn
python3 -m prodrome.camera                       # 30 s: breathing, movement, heart rate
```
A Raspberry Pi camera works too: `sudo apt install python3-picamera2`, then add `--csi` here, or `--camera csi` below.

## 5. Record

**Power bank only, and no HDMI or wall-powered cables, while sensors are on a person.**
```bash
python3 -m prodrome.pi_sensors --spi none --continuous --windows 10 --sink features --sink record
```
Files go in `~/prodrome-recordings/`, outside the project folder.

## 6. Send vital signs to the laptop

1. On the laptop: `prodrome-app --receive`. If Windows asks, allow **private networks** only.
2. On the Pi, save the pairing code it prints: `nano ~/.prodrome-pair && chmod 600 ~/.prodrome-pair`
3. On the Pi, with the laptop's address:
   ```bash
   python3 -m prodrome.pi_sensors --spi none --continuous --sink send --laptop 192.168.1.20
   ```
The link is encrypted, and only heart rate, breathing, oxygen and skin temperature are sent. If the Wi-Fi drops, up to
a day of readings waits and is sent later. So far this was tested with a pretend Pi on one laptop.
