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

| Sensor | Part | Connects by | Notes |
|---|---|---|---|
| ECG | **MAX30003** breakout | SPI | Choose a board with an on-board 32.768 kHz clock (ProtoCentral's board is one option). Digital output, so no ADC needed. |
| Optical pulse / SpO2 | **MAX30101** breakout | I2C, address 0x57 | Red + IR + green LEDs. Use it as a finger pad or tape it to a fingertip. |
| Core (chest) temperature | **TMP117** breakout | I2C, address 0x48 | ADD0 pin to GND |
| Peripheral (finger) temperature | **TMP117** breakout | I2C, address 0x49 | ADD0 pin to 3.3 V |
| Motion and breathing | **LSM6DSO** breakout | I2C, address 0x6B | Taped to the chest. Replaces the BMI270, which needs an 8 KB vendor config file uploaded at every startup. |

Also buy:
- Disposable Ag/AgCl ECG electrodes and snap leads
- Female-female jumper wires, plus a small breadboard or I2C hub to share the bus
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
| I2C SDA (bus 1) | 3 | SDA on MAX30101, both TMP117s, LSM6DSO |
| I2C SCL (bus 1) | 5 | SCL on the same boards |
| SPI MOSI | 19 | MAX30003 SDI |
| SPI MISO | 21 | MAX30003 SDO |
| SPI SCLK | 23 | MAX30003 SCLK |
| SPI CS0 | 24 | MAX30003 CSB |

After each sensor, check it:
```bash
sudo i2cdetect -y -r 1                                  # should list 48 49 57 6b
python3 -m prodrome.jetson_sensors --check              # OK / NOT FOUND per sensor
```

## Step 4: First recordings on yourself

1. Put on the sensors: ECG electrodes on the chest (lead I or across the sternum), MAX30101 and
   the peripheral TMP117 on a fingertip, the core TMP117 under the arm or on the chest under
   insulating tape, LSM6DSO taped to the chest.
2. Record and print vitals every 30 s:
   ```bash
   python3 -m prodrome.jetson_sensors --continuous --sink features --sink record
   ```
3. Check every number against the reference devices. Expect to tune LED current (`led_ma` in
   `MAX30101`) and ECG gain, and to calibrate SpO2: the `110 - 25R` formula in `signals.py` is a
   textbook default, not a calibration for this sensor.

**Done when:** heart rate, breathing rate, SpO2 and both temperatures are close to the
reference devices while sitting still.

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
