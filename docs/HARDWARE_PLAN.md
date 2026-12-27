# Prodrome hardware plan: wired Raspberry Pi bedside prototype

The sensors connect straight to the Raspberry Pi 3's 40-pin header. The Raspberry Pi sits at the
bedside, reads the sensors, runs the risk model and serves the dashboard. Sensors reach the
person on short cables. There's no custom board, no firmware and no Bluetooth.

The wearable wireless patch becomes **future work**. Its software (`prodrome/receiver.py`,
`prodrome/protocol.py`) is already written and tested, so the write-up can say that the gateway
side of the wireless design exists too.

> **Safety rules (agree these with your supervisor before anything touches a person)**
> 1. While any sensor is on a person, power the Raspberry Pi from a **USB power bank (5 V, 2.5 A)** through its micro-USB port, never the wall adapter.
> 2. At the same time, don't connect the Raspberry Pi by cable to anything mains-powered: no HDMI monitor and no
>    Ethernet to a wall-powered switch. Use Wi-Fi (it's built in) to view the dashboard from a laptop.
> 3. Only the 3.3 V pins power the sensors. Never connect 5 V to a sensor board.
> 4. Get school/ethics approval and supervision before any volunteer testing.

---

## Step 1: Buy the parts (budget: about $120)

You already have the Raspberry Pi 3 and the Raspberry Pi HQ camera. Prices are approximate US
prices: check each listing before ordering.

**Shopping list**

| What it does | Part | Connects by | ~Price |
|---|---|---|---|
| Pulse, heart rate and its variability, SpO2, perfusion | **SparkFun Pulse Oximeter and Heart Rate Sensor, SEN-15219** (MAX30101 behind a MAX32664 hub) | I2C, address 0x55, plus RST to pin 31 and MFIO to pin 29 | $48.95 |
| Chest skin temperature (±0.1 °C) | **SparkFun TMP117 (Qwiic)** | I2C, address 0x48 (ADD0 to GND, the default) | $15 |
| Movement, breathing backup, motion cancelling | **Adafruit LIS3DH** (SKU 008896; solder the header pins). An MPU-6050 or LSM6DSO also works | I2C, address 0x18 | $4.95 |
| Wiring | Adafruit 40-pin female-female jumpers + break-away male headers | | $10 |
| Steady light for camera heart rate | Small dimmable USB LED light, daylight colour | USB | $15 |
| SpO2 reference for the accuracy and fairness tests | Basic fingertip pulse oximeter: the listing must say **FDA cleared** | | $25 |
| Heart-rate reference | Bluetooth chest strap (e.g. Coospo H6); logs to a phone app | | $25 |
| **Total** | | | **~$125** |

To get under $120, skip the LED light (use a steady desk lamp, no daylight from a window).

**Only if you don't already have them**
- **USB power bank, 5 V / 2.5 A, with a micro-USB cable** (~$20). Required: see the safety rules.
- A 6 mm C/CS-mount lens for the HQ camera (~$25)
- A 64 GB+ microSD card (~$10)

**Why these and not the cheapest boards**
- Avoid the cheap purple MAX30102 modules. Many have their I2C pull-ups tied to 1.8 V, which needs a
  trace cut to work reliably. The SparkFun MAX30101 uses the same driver and works first time.
- Qwiic boards need soldered header pins (or a Qwiic-to-jumper cable) to reach the Raspberry Pi's pins.
- All the boards above run at 3.3 V, which matches the Raspberry Pi's header.

**Left for later (the code already supports them)**

| What it adds | Part | Notes |
|---|---|---|
| ECG: the most accurate heart-rate variability | ProtoCentral MAX30003 breakout (~$50) + electrodes | SPI. Driver written. Needs extra safety care. |
| Finger temperature (core-to-periphery gap) | Second TMP117 (~$15) | Address 0x49: ADD0 to 3.3 V. The code uses it automatically. |

### Future work: the wearable version

For a demo the bedside setup is more reliable: no Bluetooth drop-outs or batteries to fail, and it
matches the hospital-bed use case. The wearable step is: sensors wired to a **Seeed XIAO nRF52840
Sense** (~$16, motion sensor built in) with a small LiPo (~$8), streaming over Bluetooth to the Raspberry Pi.
The Raspberry Pi side (`prodrome/receiver.py`, `prodrome/protocol.py`) is written and tested; the XIAO firmware is not.

## Step 2: Prepare the Raspberry Pi

Follow [PI_SETUP.md](PI_SETUP.md): write the card, turn on I2C, install the packages.

## Step 3: Wire one sensor at a time

40-pin header (same layout as a Raspberry Pi):

| Signal | Pin | Goes to |
|---|---|---|
| 3.3 V | 1 (or 17) | VIN/VCC on every board (check each board accepts 3.3 V) |
| GND | 6, 9, 14, 20, 25 | GND on every board |
| I2C SDA (bus 1) | 3 | SDA on the pulse board, the TMP117 and the LSM6DSO |
| I2C SCL (bus 1) | 5 | SCL on the same boards |
| CSI camera port | ribbon | Raspberry Pi HQ camera (blue side of the ribbon as the camera's guide shows) |
| GPIO 29 / GPIO 31 | 29 / 31 | SEN-15219 MFIO / RST (pulse board hub; uses RPi.GPIO, part of Raspberry Pi OS) |
| SPI MOSI / MISO / SCLK / CS0 | 19 / 21 / 23 / 24 | MAX30003 SDI / SDO / SCLK / CSB (only with the ECG upgrade) |

After each sensor, check it:
```bash
sudo i2cdetect -y -r 1                                  # should list 18, 48 and 55
python3 -m prodrome.pi_sensors --check              # OK / NOT FOUND per sensor
# --check names the chip it found for each slot, e.g. 'ppg OK (MAX32664)', 'imu OK (MPU6050)'
```

### Setting up the camera

1. Mount it at the foot of the bed or high on the wall, angled so the picture shows **both the
   face and the upper chest**. The face gives heart rate; the chest gives breathing.
2. Light the face evenly and steadily. Avoid windows behind the person and flickering lamps.
   The capture code locks exposure and white balance, which camera heart rate needs.
3. Check the framing: `python3 -m prodrome.camera --preview` saves `camera_check.jpg` with the
   chest box drawn. Then `python3 -m prodrome.camera` measures for 30 s and prints breathing
   rate, movement and heart rate with a quality score.
4. The camera keeps only two numbers per frame (chest position, average face colour). No images
   or video are stored.

## Step 4: First recordings on yourself

1. Put on the sensors: the pulse board and the finger TMP117 on a fingertip, the core TMP117
   under the arm or on the chest under insulating tape, and sit or lie where the camera can see
   your face and chest. (With the upgrades: ECG electrodes on the chest, LSM6DSO taped to the chest.)
2. Record and print vitals every 30 s:
   ```bash
   python3 -m prodrome.pi_sensors --continuous --sink features --sink record
   ```
3. Check every number against the reference devices. Expect to tune LED current (`led_ma` in
   `MAX30101`) and ECG gain, and to calibrate SpO2: the `110 - 25R` formula in `signals.py` is a
   textbook default, not a calibration for this sensor.

**Done when:** heart rate, breathing rate, SpO2 and both temperatures are close to the
reference devices while sitting still, and the camera's heart rate agrees with the pulse board
(the app shows the difference as `hr_agreement`).

## Step 5: Full system on the Raspberry Pi

1. Copy the trained `results/` folder from your laptop.
2. Run the model live:
   ```bash
   python3 -m prodrome.pi_sensors --continuous --sink features --sink record --sink model
   ```
3. View the dashboard from a laptop over Wi-Fi.
4. Measure model latency, memory and power on the Raspberry Pi for the write-up.

## Step 6: Volunteer testing (after approval)

1. Fixed routine: lie down, sit, stand, slow walk on the spot, arm movement, rest. Wear the
   reference devices at the same time.
2. Recruit across all six skin types. Record Fitzpatrick type, or measure skin tone if you can.
   Both optical sensors (pulse board and camera heart rate) are expected to work less well on
   darker skin, so report each one by skin type.
3. For each vital sign, plot agreement with its reference (Bland-Altman: bias and limits of
   agreement). Report how much data is usable at rest versus moving, by skin type.
4. Run `run_fairness.py`-style tables on the volunteer data, particularly SpO2 bias by skin type.

## Step 7: Write up

- What was built: a wired bedside prototype on the Raspberry Pi, plus the wireless patch's gateway
  software (tested with a simulated patch).
- Validated: sensors on healthy volunteers; SI on simulated patients and open ICU records
  (Challenge 2019, eICU and MIMIC-IV demos).
- Not done: no testing on septic patients. It is not a medical device.
- Future work: the wearable wireless patch (custom PCB + nRF52840 firmware implementing `protocol.py`).

---

## Timeline

| Weeks | Work |
|---|---|
| 1 | Order parts, set up the Raspberry Pi, run the receiver/sensor code in simulated mode |
| 2-3 | Wire and check each sensor; first recordings on yourself |
| 3-4 | Tune and calibrate against reference devices |
| 4-5 | Full system running live with the model and dashboard |
| 5-7 | Volunteer testing (once approved) |
| 7+ | Analysis, fairness tables, demo video, write-up |

## Risks

| Risk | Mitigation |
|---|---|
| Electrical safety with ECG on a person | Power bank only; no mains-powered cables attached; supervisor sign-off |
| Long I2C cables are unreliable | Keep under 1 m; lower the bus speed; the code survives bus errors and flags lost data |
| Linux timing jitter | Sensors buffer samples in their own FIFOs; the code reads in batches and resamples |
| PPG worse on darker skin or with movement | Report it by skin type (core result), use motion-aware quality checks (built) |
| Chest "core" temperature is really skin temperature | Call it a proxy; insulate the sensor; axilla placement |
| Register settings differ by breakout board | `--check` confirms each chip; all register values sit together at the top of each driver class |
