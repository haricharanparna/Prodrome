# Prodrome

[![tests](https://github.com/haricharanparna/Prodrome/actions/workflows/tests.yml/badge.svg)](https://github.com/haricharanparna/Prodrome/actions/workflows/tests.yml)

Personalised, uncertainty-aware early warning for sepsis from low-cost bedside sensors: a pulse
board, two temperature sensors and a camera on a Jetson Nano. Prodrome learns each patient's normal,
watches for sustained drift, estimates when sepsis onset is likely, and says **"I don't know, please
review"** instead of raising an alarm when it isn't confident.

> **Research prototype. Not a medical device. Not for clinical decisions.** Results so far come from
> simulated patients. The sensors still need validation on healthy volunteers, and the model on
> MIMIC-IV/eICU.

**Using the app:** see the [user manual](MANUAL.md). The dashboard has a Care tab (sepsis hour-1 bundle,
medication log, SBAR handover), accessibility settings and keyboard shortcuts (press `?`).

## Quick start

```bash
pip install -e ".[model,dev]"        # or: pip install numpy scipy scikit-learn pandas torch pytest
prodrome-train --quick               # train + evaluate on simulated patients -> results/report.md
prodrome-train --quick --reuse-model # recalibrate + re-evaluate the saved model (~3 min, no retraining)
prodrome-audit                       # fairness audit (skin tone, age, sex; camera heart rate) -> results/fairness.md
prodrome-app                         # local web app -> http://127.0.0.1:8765
python -m pytest -q                  # tests
```
Every command is also `python -m prodrome.<module>` (e.g. `python -m prodrome.server`). The old
`run_experiment.py` / `run_fairness.py` scripts still work.

## Pipelines

| Pipeline | Command | What it does |
|---|---|---|
| Simulation + training | `prodrome-train [--quick]` | Simulated cohorts -> self-supervised pretraining -> ensemble (risk + progression) -> calibration -> alert policy -> report, ablations, distilled edge model |
| **Real data (MIMIC-IV / eICU)** | `prodrome-mimic --source mimic --root <dir> --out data/mimic.npz`, then `prodrome-train --data data/mimic.npz --external data/eicu.npz` | Reads the raw PhysioNet tables, labels Sepsis-3 onset (suspected infection + SOFA rise >= 2), builds the same 5-minute grid |
| Fairness audit | `prodrome-audit` | Bootstrap 95% intervals by skin tone, age and sex; optical-sensor accuracy on raw signals; "pulse board off, camera heart rate only" scenario |
| **Wired Jetson recording** | `prodrome-record --check`, then `prodrome-record --sink features --sink record --sink model` | Reads the pulse board, temperature boards and camera; saves raw windows; runs the model live |
| **Live dashboard** | `prodrome-app` (on the Jetson or a laptop with the recordings) | Shows the Jetson's live bed on the Ward tab, refreshing every 15 s |
| **Volunteer study** | `prodrome-study --template reference.csv`, then `prodrome-study --features recordings/features.jsonl --reference reference.csv` | Bland-Altman agreement with reference devices, by skin tone and activity, plus plots |
| **Edge export** | `prodrome-export [--benchmark]` | ONNX export checked against PyTorch, the TensorRT command for the Jetson, latency/memory/power |
| Camera check | `prodrome-camera [--preview]` | 30 s camera test: breathing, movement, heart rate with quality |
| Wireless patch (future) | `prodrome-receive --simulate` | Bluetooth receiver for a future patch; protocol in `prodrome/protocol.py` |

## The AI model (`prodrome/model.py`)

- **Inputs:** every 5 minutes and for each sensor group: the value, how far it is from *this patient's*
  normal, and whether it was measured, plus derived signs (temperature trend, breathing variability,
  relative tachycardia) and a drift score.
- **Memory:** the last hour in detail, plus 12 hourly summaries covering the 12 hours before.
- **Network:** transformer attention across time, across sensors and across the hourly history.
  Whole sensors can be missing.
- **Outputs:** risk of sepsis within 6 h, and a **progression estimate** from a calibrated survival
  model (probability of onset within 2, 4, 6, 12 and 24 h). It answers two separate questions:
  *whether* (chance of onset within 6 h / 24 h) and *when* (timing if onset happens within 24 h),
  plus the risk trend. On simulated data the timing is within one band 86% of the time, with a
  median error of about 4 h.
- **Training:** optional **self-supervised pretraining** (rebuild hidden signals, no labels needed),
  then a deep ensemble.
- **Uncertainty:** calibrated risk, plus conformal "I don't know" thresholds calibrated **per skin-tone
  group** where there's enough data, so abstention is equally reliable for every group.
- **Explanations:** how much each sensor raised the risk, and the vital signs furthest from normal.

## Code map

| Module | Role |
|---|---|
| `config.py` | Settings, sensor groups, feature lists (`prodrome_settings.json` can override simple values) |
| `simulate.py` | Simulated patients and raw sensor/camera signals |
| `signals.py`, `rppg.py`, `camera.py` | Signal quality and vital signs from raw signals; camera heart rate; camera breathing/movement |
| `baseline.py` | Personal baseline, drift detector, derived vital signs |
| `model.py`, `alerting.py` | AI model; alert policy (ALERT / REVIEW / quiet) |
| `train.py`, `evaluate.py`, `scores.py` | Training and evaluation; NEWS2/qSOFA/SIRS baselines |
| `fairness.py`, `audit.py` | Fairness audit |
| `datasets/` | MIMIC-IV and eICU loaders, Sepsis-3 labels |
| `drivers.py`, `jetson_sensors.py` | Sensor chip drivers; wired recorder |
| `outputs.py` | Record / features / model outputs shared by the recorder and receiver |
| `gateway.py`, `server.py`, `ui/` | Live gateway runtime; web app server and UI |
| `study.py`, `edge.py` | Volunteer study analysis; ONNX/TensorRT export and benchmark |
| `protocol.py`, `receiver.py` | Wireless patch protocol and Bluetooth receiver (future work) |

The web app has tabs for Ward, Patient, Monitor, Vitals, Why, Clinical, Alerts, Model (with
Fairness) and About. Form details, notes and added readings stay in your browser tab.

## Data rules

- **MIMIC-IV / eICU:** never commit them or anything derived row-by-row (PhysioNet's data use
  agreement). `data/` is git-ignored.
- **Volunteer recordings:** personal health data. `recordings/` is git-ignored; follow your ethics approval.
- The camera keeps two numbers per frame (chest position, average face colour). No images or video are stored.

## Hardware

A wired bedside prototype on a Jetson Nano 2GB. See [HARDWARE_PLAN.md](HARDWARE_PLAN.md) and
[JETSON_SETUP.md](JETSON_SETUP.md).

## License

Apache 2.0. See [LICENSE](LICENSE).

## Real-data results and credit

Results on real ICU records are in [results_c2019/report.md](results_c2019/report.md). They use the open
PhysioNet/CinC Challenge 2019 sepsis data (Reyna MA et al., *Early Prediction of Sepsis From Clinical Data:
The PhysioNet/Computing in Cardiology Challenge 2019*, Crit Care Med 2020; Goldberger et al., PhysioNet,
Circulation 2000), made available under the Open Database License (ODbL). The data themselves are not stored in
this repository; download them with `python -m prodrome.datasets.cli challenge2019 --help`.
