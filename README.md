# Prodrome

[![tests](https://github.com/haricharanparna/Prodrome/actions/workflows/tests.yml/badge.svg)](https://github.com/haricharanparna/Prodrome/actions/workflows/tests.yml)

Personalised, uncertainty-aware early warning for sepsis from low-cost bedside sensors: a pulse
board, two temperature sensors and a camera on a Jetson Nano. Prodrome learns each patient's normal,
watches for sustained drift, estimates when sepsis onset is likely, and says **"I don't know, please
review"** instead of raising an alarm when it isn't confident.

> **Research prototype. Not a medical device. Not for clinical decisions.** Real-data tests use open ICU records
> only: PhysioNet Challenge 2019, the eICU and MIMIC-IV demos, and BIDMC. The sensors still need validation on
> healthy volunteers. The MIMIC-IV demo is **not** an
> independent hospital: it comes from the same one as Challenge hospital A, and patients may overlap. **There is no valid
> real-data accuracy figure yet**: the early runs are out of date ([why](#real-data-results-and-credit)). How the data are
> treated: [DATA_RULES.md](DATA_RULES.md).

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
| **Real data (open)** | `prodrome-mimic --source challenge2019 --root <dir> --sets A --out data/c2019_A.npz`, the same with `--sets B`, then `prodrome-train --data data/c2019_A.npz --external data/c2019_B.npz` | Reads Challenge 2019, or the eICU and MIMIC-IV demos; uses or finds Sepsis-3 onset; builds the same 5-minute grid. **eICU labels use antibiotics only** where no culture is recorded |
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

## Phase 3: the real-data test (planned, not run)

[PHASE3_PLAN.md](PHASE3_PLAN.md) fixes the question, patients, comparisons and decision rules **before** any training. The code
is in `prodrome/phase3/`, and [notebooks/phase3_colab.ipynb](notebooks/phase3_colab.ipynb) trains on a free cloud GPU. The final
test patients are locked.

```bash
python -m prodrome.phase3.split --root <challenge2019> --used <used_patients.csv>     # patient lists, checked by checksum
python -m prodrome.phase3.run build --root <challenge2019> --out <folder outside Git>  # model inputs, in pieces
python -m prodrome.phase3.run all --out <same folder>                                  # train and choose; can be resumed
```
`prodrome-mimic --source challenge2019` needs the patient lists too: run the first command before it.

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
| `datasets/` | Challenge 2019, eICU demo and MIMIC-IV demo loaders; Sepsis-3 labels |
| `phase3/` | The Phase 3 split, training in pieces, measures and decision rules |
| `drivers.py`, `jetson_sensors.py` | Sensor chip drivers; wired recorder |
| `outputs.py` | Record / features / model outputs shared by the recorder and receiver |
| `gateway.py`, `server.py`, `ui/` | Live gateway runtime; web app server and UI |
| `study.py`, `edge.py` | Volunteer study analysis; ONNX/TensorRT export and benchmark |
| `protocol.py`, `receiver.py` | Wireless patch protocol and Bluetooth receiver (future work) |

The web app has tabs for Ward, Patient, Monitor, Vitals, Why, Clinical, Alerts, Model (with
Fairness) and About. Form details, notes and added readings stay in your browser tab.

## Data rules

- **ICU datasets:** never commit them or anything derived row-by-row, even though they are open. `data/` is
  git-ignored.
- **Volunteer recordings:** personal health data. `recordings/` is git-ignored; follow your ethics approval.
- The camera keeps two numbers per frame (chest position, average face colour). No images or video are stored.

## Hardware

A wired bedside prototype on a Jetson Nano 2GB. See [HARDWARE_PLAN.md](HARDWARE_PLAN.md) and
[JETSON_SETUP.md](JETSON_SETUP.md).

## License

Apache 2.0. See [LICENSE](LICENSE).

## Real-data results and credit

> **Early run, no longer valid.** Don't quote the accuracy numbers in [results_c2019](results_c2019/report.md),
> [results_eicudemo](results_eicudemo/report.md) or [results_eicu_hourly](results_eicu_hourly/report.md) as Prodrome's
> performance. We keep them unchanged as a record. A review of the data handling found that:
> - hourly values could be used up to an hour before they were known;
> - each hourly reading was counted about 12 times;
> - some septic patients had their onset after the 72 hours we observe, so no method could fairly catch them: 16 of 39
>   at hospital A and 11 of 39 at hospital B;
> - the eICU sepsis labels used different time windows from Challenge 2019, and the eICU runs used the same early model.
>
> The rules are now fixed in [DATA_RULES.md](DATA_RULES.md). There is no valid real-data accuracy figure until the model
> is retrained.

These early runs on real ICU records use the open
PhysioNet/CinC Challenge 2019 sepsis data (Reyna MA et al., *Early Prediction of Sepsis From Clinical Data:
The PhysioNet/Computing in Cardiology Challenge 2019*, Crit Care Med 2020; Goldberger et al., PhysioNet,
Circulation 2000), made available under the Open Database License (ODbL). The data themselves are not stored in
this repository; download them with `python -m prodrome.datasets.cli challenge2019 --help`.
