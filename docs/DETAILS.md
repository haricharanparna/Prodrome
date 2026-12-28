# Technical details

The pipelines, the model, the code map and the data credits. To run the app, start with the [README](../README.md).

## Pipelines

| Pipeline | Command | What it does |
|---|---|---|
| Simulation + training | `prodrome-train [--quick]` | Simulated cohorts -> self-supervised pretraining -> ensemble (risk + progression) -> calibration -> alert policy -> report, ablations, distilled edge model |
| **Real data (open)** | `prodrome-mimic --source challenge2019 --root <dir> --sets A --out data/c2019_A.npz`, the same with `--sets B`, then `prodrome-train --data data/c2019_A.npz --external data/c2019_B.npz` | Reads Challenge 2019, or the eICU and MIMIC-IV demos; uses or finds Sepsis-3 onset; builds the same 5-minute grid. **eICU labels use antibiotics only** where no culture is recorded |
| Fairness audit | `prodrome-audit` | Bootstrap 95% intervals by skin tone, age and sex; optical-sensor accuracy on raw signals; "pulse board off, camera heart rate only" scenario |
| **Wired Raspberry Pi recording** | `prodrome-record --check`, then `prodrome-record --sink features --sink record --sink model` | Reads the pulse board, temperature boards and camera; saves raw windows; runs the model live |
| **Live dashboard** | `prodrome-app` (on the Raspberry Pi or a laptop with the recordings) | Shows the Raspberry Pi's live bed on the Ward tab, refreshing every 15 s |
| **Volunteer study** | `prodrome-study --template reference.csv`, then `prodrome-study --features ~/prodrome-recordings/features.jsonl --reference reference.csv` | Bland-Altman agreement with reference devices, by skin tone and activity, plus plots |
| **Edge export** | `prodrome-export [--benchmark]` | ONNX export checked against PyTorch, the TensorRT command for NVIDIA boards, latency/memory/power |
| Camera check | `prodrome-camera [--preview]` | 30 s camera test: breathing, movement, heart rate with quality |
| Wireless patch (future) | `prodrome-receive --simulate` | Bluetooth receiver for a future patch; protocol in `prodrome/protocol.py` |

Every command is also `python -m prodrome.<module>` (e.g. `python -m prodrome.server`). The old
`tools/run_experiment.py` / `tools/run_fairness.py` scripts still work.

## The SI model (`prodrome/model.py`)

- **Inputs:** every 5 minutes and for each sensor group: the value, how far it is from *this patient's*
  normal, and whether it was measured, plus derived signs (temperature trend, breathing variability,
  relative tachycardia) and a drift score.
- **Memory:** the last hour in detail, plus 12 hourly summaries covering the 12 hours before.
- **Network:** transformer attention across time, across sensors and across the hourly history.
  Whole sensors can be missing.
- **Outputs:** risk of sepsis within 6 h, and a **progression estimate** from a calibrated survival
  model (probability of onset within 2, 4, 6, 12 and 24 h). It answers two separate questions:
  *whether* (chance of onset within 6 h / 24 h) and *when* (timing if onset happens within 24 h),
  plus the risk trend. It has only been checked on simulated patients.
- **Training:** optional **self-supervised pretraining** (rebuild hidden signals, no labels needed),
  then a deep ensemble.
- **Uncertainty:** calibrated risk, plus conformal "I don't know" thresholds calibrated **per skin-tone
  group** where there's enough data, so abstention is equally reliable for every group.
- **Explanations:** how much each sensor raised the risk, and the vital signs furthest from normal.

## Phase 3: the real-data test (final test done)

[PHASE3_PLAN.md](plans/PHASE3_PLAN.md) fixes the question, patients, comparisons and decision rules **before** any training. The code
is in `prodrome/phase3/`, and [notebooks/phase3_colab.ipynb](../notebooks/phase3_colab.ipynb) trains on a free cloud GPU. The final
test was run once, on 26 December 2026: [the result](../results/final/report.md).

On 24 December 2026 the simple models were trained and checked on validation patients:
[validation results, not final results](../results/real_validation/report.md). No network was trained. The personal baseline
didn't help and is dropped from the real-data model. [Three extra looks](../results/real_validation/extra.md) were added after seeing the results. To repeat it:
`python -m prodrome.phase3.simple all --root <challenge2019> --out <folder outside Git> --results <new folder>`.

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
| `baseline.py` | Personal baseline, drift detector, derived vital signs. The baseline [didn't help on real hourly records](../results/real_validation/report.md#did-the-personal-baseline-help) and is untested on 5-minute readings |
| `model.py`, `alerting.py` | SI model; alert policy (ALERT / REVIEW / quiet) |
| `train.py`, `evaluate.py`, `scores.py` | Training and evaluation; NEWS2/qSOFA/SIRS baselines |
| `fairness.py`, `audit.py` | Fairness audit |
| `datasets/` | Challenge 2019, eICU demo and MIMIC-IV demo loaders; Sepsis-3 labels |
| `phase3/` | The Phase 3 split, training in pieces, measures and decision rules |
| `drivers.py`, `pi_sensors.py` | Sensor chip drivers; wired recorder |
| `outputs.py` | Record / features / model outputs shared by the recorder and receiver |
| `gateway.py`, `server.py` | Live gateway runtime; web app server |
| `ui/` | The dashboard: `index.html` (page), `app.css` (look and motion), `app.js` (behavior); `lab.html`, `lab.css`, `lab.js` (research pages) |
| `records.py` | Real ICU records for the Ward tab, with the final test patients locked |
| `bedside.py` | The "What changed" sentence, "Check one thing" and time since the last good reading |
| `research/` | The research pages: `engine.py` (faults, scoring, explanations), `experiments.py`, `datacheck.py`, `lab.py` (runs, saved work, reports), `cli.py` |
| `access.py`, `vault.py` | Accounts, roles, sign-in, access record and HTTPS certificate; optional encryption of saved files |
| `study.py`, `edge.py` | Volunteer study analysis; ONNX/TensorRT export and benchmark |
| `protocol.py`, `receiver.py` | Wireless patch protocol and Bluetooth receiver (future work) |

## Data rules

- **ICU datasets:** never commit them or anything derived row-by-row, even though they are open. `data/` is
  git-ignored.
- **Volunteer recordings:** personal health data. they save to `prodrome-recordings` in your home folder, outside
  the project (set `PRODROME_RECORDINGS` to change it). Follow your ethics approval.
- The camera keeps two numbers per frame (chest position, average face color). No images or video are stored.

## Real-data results and credit

> **Early run, no longer valid.** Don't quote the accuracy numbers in [results/c2019](../results/c2019/report.md),
> [results/eicudemo](../results/eicudemo/report.md) or [results/eicu_hourly](../results/eicu_hourly/report.md) as Prodrome's
> performance. We keep them unchanged as a record. A review of the data handling found that:
> - hourly values could be used up to an hour before they were known;
> - each hourly reading was counted about 12 times;
> - some septic patients had their onset after the 72 hours we observe, so no method could fairly catch them: 16 of 39
>   at hospital A and 11 of 39 at hospital B;
> - the eICU sepsis labels used different time windows from Challenge 2019, and the eICU runs used the same early model.
>
> The rules are now fixed in [DATA_RULES.md](plans/DATA_RULES.md). These early runs stay invalid. The valid
> validation results are in [results/real_validation](../results/real_validation/report.md).

These early runs on real ICU records use the open
PhysioNet/CinC Challenge 2019 sepsis data (Reyna MA et al., *Early Prediction of Sepsis From Clinical Data:
The PhysioNet/Computing in Cardiology Challenge 2019*, Crit Care Med 2020; Goldberger et al., PhysioNet,
Circulation 2000), made available under the Open Database License (ODbL). The data themselves are not stored in
this repository; download them with `python -m prodrome.datasets.cli challenge2019 --help`.
