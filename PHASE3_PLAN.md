# Phase 3 plan

Written on 22 December 2026, **before any Phase 3 model was trained and before any result was seen**. Status: planned and
prepared (Part A), and approved by the team on 22 December 2026, before training. Training is Part B, the final test is Part C. `DATA_RULES.md` applies throughout.

If anything here changes later, the change, its date and its reason go in the last section. **Changed on 24 December 2026,
before any training: simple models only, no networks.**

## 1. Questions

**Main question: does Prodrome detect more septic patients than NEWS2 at the same false-alarm rate?**

Secondary questions:
1. Does the personal baseline help, and does its 18 bpm limit stop it learning for patients whose normal is unusual?
2. Does the network beat logistic regression and gradient boosting on the same inputs?
3. Does training on two hospitals work better than training on hospital A alone?

**eICU is exploratory only.** Every usable eICU demo stay was already tested on in the early runs, and its sepsis labels are
weaker. It is looked at after the final test, changes no decision, and its code isn't written yet.

## 2. Patients

Data: PhysioNet/CinC Challenge 2019, hospitals A and B. Eligible by `DATA_RULES.md`: 37,998 of 40,336 stays.

| Part | Used for | A: septic / late / never | B: septic / late / never | Patients |
|---|---|---|---|---|
| Training | learning | 453 / 247 / 9,031 | 194 / 120 / 6,845 | 16,890 |
| Validation | every choice, calibration, alert settings | 150 / 82 / 2,991 | 80 / 49 / 2,823 | 6,175 |
| **Final test (locked)** | one test at the end | **300** / 164 / 5,981 | **230** / 142 / 8,116 | 14,933 |

*Septic* = onset inside the observed record. *Late* = onset after it: left out of detection and false alarms, and counted
in the report.

- **Used patients.** All 4,000 patients of the early `results_c2019` run are in training. None is in validation or the
  final test.
- **Drawn at random** with seed 20261222, separately per hospital and group, so each part keeps its hospital's sepsis rate.
- **By person, as far as the data allow.** The dataset gives one file per patient and no person ID. We found no two
  identical files, but can't check whether someone appears twice under different numbers.
- **Checksums** of the lists are in `prodrome/phase3/split.json`. The lists stay outside Git and OneDrive.
- **Lock.** The code refuses to read the final test without `--open-final-test`, refuses if the choices aren't fixed yet,
  logs each opening, and won't run again once there is a result. The ordinary loader (`prodrome-mimic`) skips these patients.
- To make the split, the code opened every file but used only length of stay, time of first vital sign and onset. No model or score has
  been run on the final test patients.

### Why these sizes
Detection is a share of septic patients, so the number of septic patients decides the precision. With *n* of them:
- one method's detection: 95% interval of at most ±1.96 × √(0.25 / n);
- the difference between two methods on the same patients: about ±1.96 × √(d / n), where *d* is the share of septic
  patients that only one of the two detects. We don't know *d*, so we assume 0.3;
- the smallest true difference we would find 80% of the time: about 2.8 × √(d / n).

| | Septic | Detection | Difference, d = 0.3 | Smallest difference found 80% of the time |
|---|---|---|---|---|
| A and B | 530 | ±4.3 points | ±4.7 points (±6.0 if d = 0.5) | 6.7 points |
| Hospital A | 300 | ±5.7 | ±6.2 | 8.9 |
| Hospital B | 230 | ±6.5 | ±7.1 | 10.1 |

Targets: detection within ±6.5 points at each hospital, and the main difference within ±5. A larger final test at B would
leave too few septic patients there to train on. **A true difference under about 7 points may be missed**, and then the
honest answer is "no clear difference".

### The old multi-hospital model is dropped
The repository's settings mention an early model trained on several hospitals (`results_multi/`). Its patient list is
unknown. We don't load it, tune from it or report it, and **nothing from it was used here**: no weights, settings or
results. It isn't on the computer used for this work. Because we don't know its patients, some of them may be in our final
test. That can't affect our models, which are trained from scratch.

## 3. What is compared

Every network: same design, 2 passes of self-supervised pretraining, 5 passes of training, **5 seeds**. The seeds are
reported one by one, and their average is the model.

| Networks | Personal baseline | Trained on |
|---|---|---|
| `current` | on, today's limit: a reading over 2.5 baseline SDs away isn't learned (18 bpm for a new patient's heart rate) | A and B |
| `wide` | on, limit 4 SDs (about 29 bpm for a new patient) | A and B |
| `open6` | on, no limit in the first 6 hours after a vital sign's first reading, then today's | A and B |
| `off` | none anywhere | A and B |
| chosen baseline, `A` | as chosen by rule 1 | hospital A only |
| chosen baseline, `AB_small` | as chosen by rule 1 | A and B, but only as many patients as A alone |

That is 30 networks. `AB_small` is there because A and B together is also *more* patients: it separates variety from quantity.
The `A` model is also calibrated and given its alert settings on hospital A only, as if B were a new hospital.

**Simple models:** logistic regression (3 strengths) and gradient boosting (300 trees, 2 tree sizes, 5 seeds). They get
exactly the inputs the network gets. The setting with the best validation AUROC is kept.

**Clinical scores:** NEWS2 at 5 or more (its usual urgent-review level); qSOFA and SIRS at 2 or more, for context.

### What NEWS2 sees that Prodrome doesn't
Prodrome uses heart rate, breathing rate, oxygen saturation, temperature and time. NEWS2 also uses **blood pressure, oxygen
support and consciousness**. In this dataset, though, NEWS2 is missing part of that:
- blood pressure: recorded for nearly everyone;
- oxygen support: only known from inspired oxygen (FiO2), recorded at least once for 59% of patients at A and 29% at B
  (sample of 1,400 training patients). Not recorded counts as breathing room air;
- **consciousness: not recorded at all**, so every patient counts as alert.

So NEWS2 may score lower here than on a ward. A win for Prodrome would be a win over NEWS2 *as this dataset allows it*, and
every report must say so.

## 4. How it is measured

- **One decision per patient per hour**, when that hour's values become known, for every method.
- **Detection:** a new ALERT in the 12 hours before onset. A REVIEW doesn't count as detection; "ALERT or REVIEW" is
  reported separately.
- **Workload, our false-alarm rate:** new ALERTs **plus new REVIEWs** per patient-day, on never-septic patients. ALERTs and
  REVIEWs are also shown separately. A REVIEW is a nurse walking to the bed, so it isn't free.
- The same patient isn't called about again for 4 hours, for every method. An ALERT may follow a REVIEW at once.
- **Same rate:** NEWS2's workload is measured on validation patients. Each model then gets the alert settings (threshold, 1 to
  3 hours in a row, "I don't know" on or off) that detect the most septic validation patients within that workload.
- **"I don't know":** when the calibrated risk fits both answers or neither (80% coverage), or fewer than 2 of the 4 vital
  signs are present. The older `prodrome-train` can't be used for this: it expects sensors that ICU records don't have, so on
  hourly data it would call every hour "poor signal".
- **Also reported:** AUROC and AUPRC for "onset within 6 hours" per hour, calibration (slope, intercept, observed over
  expected, ECE), and median warning time among detected patients.
- **95% intervals:** 1,000 bootstrap samples of whole patients, drawn within each hospital. Differences use the same samples
  for both methods.
- Results are given for A and B together, for A, and for B.

## 5. Decision rules

"Clearly better" means all three, on validation patients: average AUROC over the seeds at least **0.01** higher, better in
at least **4 of 5** seeds, and a 95% interval for the difference above 0.

**Rule 1: the baseline.**
1. Keep today's limit unless `wide` or `open6` is clearly better. If both are, take the higher average AUROC.
2. Keep a baseline at all only if the one from step 1 is clearly better than `off`.
3. **If the baseline doesn't help, we drop it from the real-data model** and say plainly that learning each patient's normal
   didn't help on hourly ICU data. We don't try more variants. The demo and README wording is changed to match. That wouldn't
   show whether it helps with 5-minute bedside data, which we can't test here.

**Rule 2: the network or a simple model.** The network stays only if it is clearly better than the best simple model.
**If a simple model wins or ties, it becomes Prodrome's risk model** for the main question, with the same alert rules, and
we say so.

**Rule 3: the main question**, on the final test, A and B together, with the model from rules 1 and 2:

| Final test result | What we say |
|---|---|
| Prodrome's workload is more than 10% above NEWS2's | not answered: the rates weren't the same |
| 95% interval for the difference in detection above 0 | Prodrome detects more, adding "but not at both hospitals" if it is behind at A or B |
| Interval includes 0 | no clear difference |
| Interval below 0 | NEWS2 detects more |

A comparison with the threshold chosen again on the final test patients, to match NEWS2's workload exactly, is reported as
secondary and can't change the answer.

**Rule 4: one hospital or two.** Reported, not used to choose. "Two hospitals help" needs a final test AUROC difference at
hospital B whose 95% interval is above 0. If only the full A and B model does better and `AB_small` doesn't, the reason may
simply be more patients.

**Rule 5: whatever happens, it is published**, in full and including results we don't like. The final test isn't repeated
after a disappointing result. Secondary results aren't corrected for multiple comparisons and are described that way.

**Rule 6: the live app** keeps the model trained on simulated 5-minute data unless a new model also passes a separate test on
5-minute data.

These rules are also code (`choose` and `answer` in `prodrome/phase3/run.py`), so they can't be bent afterwards without it
showing in Git.

## 6. Running it

| Measured on this laptop (i3-1125G4, 8 GB, no usable GPU) | |
|---|---|
| Building the inputs | about 9 s per 300 patients: 11 minutes for training and validation, 4 GB of disk |
| Training step (256 patient-hours) | 0.5 s at first, 0.9 to 1.1 s once the laptop slows down (measured on battery) |
| Peak memory while training | 1.2 GB |

30 networks need about 434,000 steps.

| | Laptop | Free cloud GPU (Colab T4) |
|---|---|---|
| Networks | **2.5 to 5.5 days** without a break | about 1 to 2.5 hours (**estimate**: 10 to 20 ms per step, not measured) |
| Inputs, simple models, choices | about 1 to 1.5 hours | about 1 to 1.5 hours |
| Memory | 1.2 GB for training, about 2 GB for the simple models (estimate) | well inside Colab's usual 12 GB, and under 2 GB on the GPU |

**Recommendation: the free cloud GPU**, with `notebooks/phase3_colab.ipynb`. It measures its own speed before training. Free
sessions can stop at any time, so checkpoints go to Google Drive about every 2 minutes and the notebook carries on from there.

- **The final test never goes to the cloud.** The notebook gets a zip of training and validation patients only. The final test
  runs on this laptop in Part C (about 2 hours).
- Everything is processed in pieces of 300 patients. A run stopped halfway and continued gives exactly the same network as an
  unbroken one (tested on a laptop CPU).
- The notebook uses one exact commit, so the code can't change partway through training.
- Laptop and GPU results can differ in the last decimals, so **all 30 networks are trained in the same place**.

## 7. What this can't show
- It isn't a clinical validation. These are past ICU records, not ward patients with our sensors.
- Skin tone isn't in the data, so fairness by skin tone can't be checked here.
- Hourly values hide faster changes. Temperature trend and breathing variability can't be calculated.
- Warning times can be understated by up to an hour (`DATA_RULES.md`, 2).

## Changes to this plan
- **24 December 2026, after the validation results:** version 2 has its own plan, [VERSION2_PLAN.md](VERSION2_PLAN.md). The main question, the split
  and the lock stay the same. The final test now has two extra comparisons: AUROC, and sepsis patients caught at 0.5 calls or fewer.
### 24 December 2026: simple models only, on this laptop
Written and committed **before any Phase 3 model was trained and before any result was seen**.

**Reason:** this laptop would need days to train the 30 networks, and we submit on Sunday 27 December. Gradient boosting and
logistic regression were already in the plan and take hours.

**What changes**
- **No networks are trained.** Only the simple models of section 3 are used, with the same settings and seeds.
- **Rule 1 (the baseline)** uses gradient boosting with its 5 seeds, trained on A and B, on all four versions: `current`, `wide`,
  `open6` and `off`. "Clearly better" means exactly what it meant before.
- **Rule 2 is not tested. Prodrome's network has no valid real-patient result**, and we say so wherever results are shown.
  "Prodrome" in the real-data results means the better simple model (higher validation AUROC) with Prodrome's inputs, baseline
  version from rule 1 and alert rules.
- **Rule 4** compares simple models trained on `A`, on A and B, and on `AB_small`, with the baseline version from rule 1. Both
  kinds are trained. As before, only the final test can answer it. On validation patients it is only described.

**What stays the same:** the main question, rule 3, rules 5 and 6, the patient split, the alert rules, the measures and the locked
final test.

**How validation results are reported.** Alert settings chosen and scored on the same patients look better than they are. So
validation patients are also split into 5 groups by person (seed 0, separately per hospital and septic, late or never). Calibration,
"I don't know" limits, NEWS2's workload and alert settings come from 4 groups and are scored on the fifth, in turn. **These
results come first in the report.** The settings for the final test still come from all validation patients, as planned. All of it is
called validation results, never final results.

**Each hospital at its own NEWS2 workload** (added later the same day, still before any model was trained on the full training set):
the settings match NEWS2's workload for A and B together, so inside one hospital the workloads can differ. The same comparison is
therefore also given with settings chosen, the same way, on that hospital's validation patients only. It changes no decision.

**Checks**
- Sepsis labels are shuffled between training rows, 3 times, and gradient boosting (15 leaves) is trained on them. Validation
  AUROC must be between 0.45 and 0.55 each time. If not, no result is reported until the cause is found.
- For real training patients, cutting a record short must not change any input or score before the cut.
- A validation AUROC above 0.80, or a detection rate more than 20 points above NEWS2's, is treated as a possible mistake and
  investigated before it is reported.

**One extra question, exploratory:** when Prodrome says REVIEW, does the blood pressure recorded in that hour turn it into the right
answer more often? It changes no decision and can't be called a finding. Fixed now:
- **Which REVIEWs:** every new REVIEW Prodrome gives validation patients, with the settings chosen on all of them. Late-onset
  patients are left out. If the chosen settings have "I don't know" switched off, the best settings with it switched on, within the
  same workload, are used for this question only.
- **Blood pressure:** the systolic value in the row of the hour that caused the REVIEW. Nothing is carried forward. We report how
  many REVIEWs have one. The rest are left out of the comparison.
- **Answer with blood pressure:** the app's own rule. Systolic 100 or below means "get a clinician now", above 100 means "keep
  watching".
- **Right answer:** "get a clinician now" is right if sepsis starts within the next 12 hours, the same window as detection.
  "Keep watching" is right if it doesn't.
- **Main measure: balanced accuracy**, the average of the share right when sepsis follows and the share right when it doesn't. Plain
  accuracy misleads here: sepsis follows few REVIEWs, so always saying "keep watching" would look good. Any fixed answer
  scores 50% on balanced accuracy.
- **Without blood pressure:** Prodrome forced to choose by its own risk. The REVIEWs with the highest risk get "get a clinician now",
  as many as the blood pressure rule picked.
- **"It helps"** needs a 95% interval for balanced accuracy above 50%. **"It adds to Prodrome's own risk"** also needs the
  interval for the difference between the two to be above 0. Whole patients are resampled 1,000 times.
- With fewer than 20 REVIEWs followed by sepsis, the answer is "too few to say".
- Known weakness: low blood pressure is part of the sepsis definition itself (SOFA), which favours the blood pressure rule.
