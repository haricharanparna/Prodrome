# Prodrome hardware plan: wired Jetson bedside prototype

The sensors connect straight to the Jetson Nano 2GB's 40-pin header. The Jetson sits at the
bedside, reads the sensors, runs the risk model and serves the dashboard. Sensors reach the
person on short cables. There's no custom board, no firmware and no Bluetooth.

The wearable wireless patch becomes **future work**. Its software (`prodrome/receiver.py`,
`prodrome/protocol.py`) is already written and tested, so the write-up can say that the gateway
side of the wireless design exists too.

> **Safety rules (agree these with your supervisor before anything touches a person)**
> 1. While any sensor is on a person, power the Jetson from a **USB-C power bank (5 V, 3 A)**, never the wall adapter.
> 2. At the same time, don't connect the Jetson by cable to anything mains-powered: no HDMI monitor and no
>    Ethernet to a wall-powered switch. Use Wi-Fi (the kit's USB adapter) to view the dashboard from a laptop.
> 3. Only the 3.3 V pins power the sensors. Never connect 5 V to a sensor board.
> 4. Get school/ethics approval and supervision before any volunteer testing.

---

## Step 1: Buy the parts

**Core set: three boards plus the camera you already have**

| What it measures | Part | Connects by | Notes |
|---|---|---|---|
| Pulse, heart rate and its variability, SpO2, perfusion | **MAX30102** or **MAX30101** breakout | I2C, address 0x57 | Finger pad, or taped to a fingertip. Both chips use the same driver. |
| Core (chest) temperature | **TMP117** breakout | I2C, address 0x48 | ADD0 pin to GND |
| Finger temperature | **TMP117** breakout | I2C, address 0x49 | ADD0 pin to 3.3 V |
| Breathing, movement, backup heart rate | **Raspberry Pi HQ camera** (you have it) + a C/CS-mount lens | CSI ribbon | Breathing from chest movement, heart rate from face colour (rPPG). Needs Arducam's IMX477 driver for Jetson Nano. |

**Optional upgrades (the code uses them automatically if attached)**

| What it adds | Part | Connects by | Notes |
|---|---|---|---|
| ECG: most accurate heart-rate variability | **MAX30003** breakout | SPI | Choose a board with an on-board 32.768 kHz clock (ProtoCentral's is one). Needs electrodes, so more safety care. |
| Breathing when the camera can't see the chest | **LSM6DSO** breakout | I2C, address 0x6B | Taped to the chest. |

Also buy:
- Female-female jumper wires, plus a small breadboard or I2C hub to share the bus
- A basic 6 mm CS-mount lens for the HQ camera, if you don't have one
- (Only with the ECG upgrade: disposable Ag/AgCl ECG electrodes and snap leads)
- 1-2 m of thin 4-core cable to extend I2C sensors to the person (keep I2C runs short, under 1 m if possible)
- **USB-C power bank, 5 V / 3 A**
- 64 GB+ high-endurance microSD card (if your friend's doesn't already have one)

Reference devices to borrow for testing: a fingertip pulse oximeter, an ECG chest strap or
monitor, and a clinical thermometer.

## Step 2: Prepare the Jetson

Follow [JETSON_SETUP.md](JETSON_SETUP.md): flash, swap, Python packages, enable SPI.

## Step 3: Wire one sensor at a time

40-pin header (same layout as a Raspberry Pi):

| Signal | Pin | Goes to |
|---|---|---|
| 3.3 V | 1 (or 17) | VIN/VCC on every board (check each board accepts 3.3 V) |
| GND | 6, 9, 14, 20, 25 | GND on every board |
| I2C SDA (bus 1) | 3 | SDA on the pulse board and both TMP117s (and the LSM6DSO if used) |
| I2C SCL (bus 1) | 5 | SCL on the same boards |
| CSI camera port | ribbon | Raspberry Pi HQ camera (blue side of the ribbon as the Jetson's connector shows) |
| SPI MOSI / MISO / SCLK / CS0 | 19 / 21 / 23 / 24 | MAX30003 SDI / SDO / SCLK / CSB (only with the ECG upgrade) |

After each sensor, check it:
```bash
sudo i2cdetect -y -r 1                                  # should list 48 49 57 6b
python3 -m prodrome.jetson_sensors --check              # OK / NOT FOUND per sensor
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
   python3 -m prodrome.jetson_sensors --continuous --sink features --sink record
   ```
3. Check every number against the reference devices. Expect to tune LED current (`led_ma` in
   `MAX30101`) and ECG gain, and to calibrate SpO2: the `110 - 25R` formula in `signals.py` is a
   textbook default, not a calibration for this sensor.

**Done when:** heart rate, breathing rate, SpO2 and both temperatures are close to the
reference devices while sitting still, and the camera's heart rate agrees with the pulse board
(the app shows the difference as `hr_agreement`).

## Step 5: Full system on the Jetson

1. Copy the trained `results/` folder from your laptop.
2. Run the model live:
   ```bash
   python3 -m prodrome.jetson_sensors --continuous --sink features --sink record --sink model
   ```
3. View the dashboard from a laptop over Wi-Fi.
4. Measure model latency, memory and power on the Jetson for the write-up. Optionally convert
   the small distilled model to TensorRT.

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

- What was built: a wired bedside prototype on the Jetson, plus the wireless patch's gateway
  software (tested with a simulated patch).
- Validated: sensors on healthy volunteers; AI on simulated and, once available, MIMIC/eICU data.
- Not done: no testing on septic patients. It is not a medical device.
- Future work: the wearable wireless patch (custom PCB + nRF52840 firmware implementing `protocol.py`).

---

## Timeline

| Weeks | Work |
|---|---|
| 1 | Order parts, set up the Jetson, run the receiver/sensor code in simulated mode |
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
