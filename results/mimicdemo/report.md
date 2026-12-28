# Prodrome - real-data results

> **Read first:** here "external site B" is the **MIMIC-IV demo** (100 open patients, 2008-2019), not Challenge hospital B. Only 6 stays developed sepsis, 5 of them within about 9 h of ICU arrival, so every score (Prodrome and NEWS2/qSOFA/SIRS alike) is below chance. Too few cases for a meaningful result; reported for completeness only.

> **Real, de-identified ICU records** (`data/c2019_A.npz`; external site `data/mimic_demo.npz`). Challenge 2019 data are hourly, so the model sees hourly vitals and labs only (no raw waveforms). Label: sepsis onset within 6 h (Sepsis-3 onset from the dataset's labels). Source: PhysioNet/CinC Challenge 2019 (Reyna et al., Crit Care Med 2020), ODbL licence. This is a research result, not a clinical validation. Baselines use the same hourly measurements.

**Alert policy** (tuned on validation patients only): risk >= 0.021 for 3 consecutive 5-min epochs; if ensemble spread > 0.059, conformal set ambiguous, or signal poor, raise REVIEW instead of ALERT; no repeat alarm for 4 h. Detection = ALERT in the 12 h before onset. False alarms = new ALERTs on never-septic patients.

## Held-out patients, site A

| | AUROC | patients_detected | patients_flagged_alert_or_review | median_hours_warning | median_hours_first_flag | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | review_precision |
|---|---|---|---|---|---|---|---|---|---|
| Prodrome | 0.749 | 0.077 | 0.205 | 6.083 | 10.708 | 0.058 | 0.467 | 0.022 | 0.053 |
| Prodrome, no abstention | 0.749 | 0.205 | 0.205 | 9.333 | 9.333 | 0.286 | 0.000 | 0.051 | nan |
| Prodrome, threshold only | 0.749 | 0.231 | 0.231 | 9.000 | 9.000 | 0.352 | 0.000 | 0.046 | nan |
| qSOFA | 0.487 | 0.051 | 0.051 | 8.500 | 8.500 | 0.513 | 0.000 | 0.009 | nan |
| SIRS | 0.577 | 0.000 | 0.000 | nan | nan | 0.079 | 0.000 | 0.000 | nan |
| NEWS2 | 0.630 | 0.051 | 0.051 | 6.000 | 6.000 | 0.427 | 0.000 | 0.007 | nan |

Calibration ECE 0.002.

## External site B (shifted population)

| | AUROC | patients_detected | patients_flagged_alert_or_review | median_hours_warning | median_hours_first_flag | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | review_precision |
|---|---|---|---|---|---|---|---|---|---|
| Prodrome | 0.244 | 0.000 | 0.000 | nan | nan | 0.024 | 0.447 | 0.000 | 0.000 |
| Prodrome, no abstention | 0.244 | 0.000 | 0.000 | nan | nan | 0.246 | 0.000 | 0.000 | nan |
| Prodrome, threshold only | 0.244 | 0.000 | 0.000 | nan | nan | 0.334 | 0.000 | 0.000 | nan |
| qSOFA | 0.377 | 0.000 | 0.000 | nan | nan | 1.843 | 0.000 | 0.000 | nan |
| SIRS | 0.336 | 0.000 | 0.000 | nan | nan | 0.056 | 0.000 | 0.000 | nan |
| NEWS2 | 0.335 | 0.000 | 0.000 | nan | nan | 1.700 | 0.000 | 0.000 | nan |

Calibration ECE 0.000.

## Progression estimate (when onset is likely)

Bands: under 2 h, 2-4 h, 4-6 h, 6-12 h, 12-24 h, later or never. Septic patients, windows before onset.

Survival model: P(onset within 2/4/6/12/24 h), non-decreasing, censored where the record ends, then calibrated per horizon on validation patients. Timing columns answer 'if onset happens within 24 h, when?' for septic windows in the 24 h before onset (chance = always guessing the commonest band).

| Site | AUROC onset <2 h | AUROC <6 h | AUROC <12 h | Calibration error, 6 h | Band correct | Within one band | Median time error | Windows |
|---|---|---|---|---|---|---|---|---|
| A (held-out) | 0.740 | 0.763 | 0.753 | 0.003 | 50% | 76% | 5.9 h (chance 50% band) | 7023 |
| B (external) | 0.232 | 0.291 | 0.357 | 0.001 | 26% | 44% | 10.6 h (chance 26% band) | 558 |

## Is "I don't know" equally reliable for every skin tone?

Target coverage 80% (true answer inside the model's prediction set). Pooled thresholds vs thresholds calibrated per skin-tone group.


| Site | Skin tone | Coverage, pooled | Coverage, per group | Abstain, pooled | Abstain, per group |
|---|---|---|---|---|---|
| - | not recorded in this dataset | - | - | - | - |

## Ablations (test AUROC)

| variant | AUROC |
|---|---|
| without pulse | 0.767 |
| without temp | 0.725 |
| without breath | 0.758 |
| without derived | 0.745 |
| full model | 0.749 |
| single member | 0.607 |
| single member, no personal baseline | 0.693 |
| single member, no long memory (1 h only) | 0.713 |
| single member, no progression head | 0.678 |
| single member, with self-supervised pretraining | 0.720 |

## Fairness audit - site A

| | n_patients | AUROC | patients_detected | patients_flagged_alert_or_review | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | signal_observed |
|---|---|---|---|---|---|---|---|---|
| age <50 | 128 | 0.815 | 0.000 | 0.375 | 0.061 | 0.550 | 0.000 | 0.355 |
| age 50-75 | 312 | 0.695 | 0.111 | 0.111 | 0.058 | 0.430 | 0.031 | 0.379 |
| age >75 | 160 | 0.769 | 0.077 | 0.231 | 0.056 | 0.474 | 0.020 | 0.378 |
| sex F | 261 | 0.722 | 0.059 | 0.176 | 0.041 | 0.439 | 0.041 | 0.366 |
| sex M | 339 | 0.767 | 0.091 | 0.227 | 0.072 | 0.491 | 0.016 | 0.380 |
| skin I-II | 600 | 0.749 | 0.077 | 0.205 | 0.058 | 0.467 | 0.022 | 0.374 |

## Fairness audit - site B

| | n_patients | AUROC | patients_detected | patients_flagged_alert_or_review | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | signal_observed |
|---|---|---|---|---|---|---|---|---|
| age <50 | 19 | 0.553 | 0.000 | 0.000 | 0.000 | 0.681 | nan | 0.355 |
| age 50-75 | 40 | 0.210 | 0.000 | 0.000 | 0.045 | 0.473 | 0.000 | 0.374 |
| age >75 | 16 | 0.066 | 0.000 | 0.000 | 0.000 | 0.106 | nan | 0.369 |
| sex F | 39 | 0.256 | 0.000 | 0.000 | 0.000 | 0.534 | nan | 0.365 |
| sex M | 36 | 0.229 | 0.000 | 0.000 | 0.052 | 0.342 | 0.000 | 0.372 |
| skin I-II | 75 | 0.244 | 0.000 | 0.000 | 0.024 | 0.447 | 0.000 | 0.368 |

## Which sensors drove true alerts (mean risk drop when removed)

- pulse: -0.003
- temp: +0.000
- breath: -0.002
- derived: -0.001

## Edge model

Ensemble: 43,808 params, AUROC 0.749, 5.5 ms/inference (CPU).  
Student: 5,712 params, AUROC 0.759, 2.0 ms/inference (CPU).  
Laptop CPU latency. Jetson numbers need TensorRT conversion on the device.
