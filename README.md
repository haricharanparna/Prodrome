# Prodrome — software prototype

Research prototype on **simulated** data. Not a medical device.

```
python run_experiment.py --quick   # train + evaluate (~5 min CPU) -> results/report.md
python run_gateway_demo.py         # one patient through the full gateway -> results/dashboard.html
python -m pytest -q tests
python -m prodrome.server          # interactive app -> http://127.0.0.1:8765
```

The app has tabs for: **Ward** (six simulated beds at a glance; click one to open it), **Patient** (a form:
age, sex, skin tone, resting HR, optional medical history with height/weight, conditions and medications,
plus the scenario and infection source), **Monitor** (risk with uncertainty, replay, live tiles, CSV export),
**Vitals** (pick signals incl. derived ones, raw or vs-your-normal, signal quality), **Why** (sensor
contributions, biggest deviations, drift detector), **Clinical** (Prodrome vs NEWS2/qSOFA/SIRS, nurse
observations and blood tests, add your own readings), **Alerts** (event log with notes), **Model**
(performance, plus a Fairness sub-view) and **About**. Form details, notes and added readings stay in your
browser tab and are never written to disk.

| Module | Stage |
|---|---|
| `prodrome/simulate.py` | Synthetic cohort (5-min features) and raw 30 s ECG/PPG/IMU/temp windows |
| `prodrome/signals.py` | Signal quality (heuristic + small CNN), NLMS motion cancellation, feature extraction |
| `prodrome/baseline.py` | Personal baseline, CUSUM drift detector, and derived vitals (temperature trend, breathing variability, relative tachycardia) |
| `prodrome/model.py` | Cross-modal temporal transformer, ensemble, Platt calibration, Mondrian conformal abstention, occlusion attribution, distilled student |
| `prodrome/scores.py` | qSOFA, SIRS (with WBC), NEWS2 (with oxygen and COPD Scale 2), shock index |
| `prodrome/evaluate.py` | AUROC/AUPRC, sensitivity at fixed specificity, ECE, hours of warning, false alarms/patient-day, fairness tables |
| `prodrome/protocol.py` | BLE protocol v2: GATT UUIDs, packet format, loss-tolerant window rebuild (firmware must match) |
| `prodrome/jetson_sensors.py` | Wired sensors on the Jetson header: MAX30003 ECG (SPI), MAX30101 PPG, 2x TMP117, LSM6DSO (I2C); FIFO reading, 30 s windows, `--check` wiring test |
| `prodrome/camera.py` | Camera capture (Raspberry Pi HQ camera or USB webcam) and breathing/movement from chest-shift tracking; no images stored |
| `prodrome/rppg.py` | Camera heart rate (remote PPG, POS method) from forehead and cheek skin colour: backup when the pulse board is off, and a cross-check when both work |
| `prodrome/fairness.py`, `run_fairness.py` | Fairness audit by skin tone, age and sex with bootstrap confidence intervals |
| `prodrome/receiver.py` | BLE receiver for the Jetson: connect/reconnect, window assembly, record / features / model outputs, `--simulate` mode |
| `prodrome/gateway.py`, `dashboard.py` | Streaming gateway runtime and clinician dashboard |

**Swapping in real data:** write a loader that returns a `Cohort` (see `simulate.py`) from MIMIC/eICU and use it in `run_experiment.load_cohort`. Only features those datasets contain (ECG → HR/HRV, PPG → SpO₂/perfusion, temperature, resp rate) can be pretrained there; the core–peripheral gap and IMU activity will only come from your own patch recordings.

Hardware: a wired bedside prototype on a Jetson Nano. Build plan in [HARDWARE_PLAN.md](HARDWARE_PLAN.md), Jetson setup in [JETSON_SETUP.md](JETSON_SETUP.md).
