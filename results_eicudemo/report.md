# Prodrome - real-data results

> **Read first:** here "external site B" is the **eICU demo** (1,807 stays from many US hospitals, 62 septic). eICU lists blood cultures for few hospitals, so suspected infection uses the first antibiotic (`--abx-only`), a weaker Sepsis-3 proxy. Vitals are charted every 5 minutes. Result: Prodrome, trained on Challenge hospital A only, does not transfer here (AUROC 0.48 vs NEWS2 0.61). An honest limitation.

> **Real, de-identified ICU records** (`data/c2019_A.npz`; external site `data/eicu_demo.npz`). Challenge 2019 data are hourly, so the model sees hourly vitals and labs only (no raw waveforms). Label: sepsis onset within 6 h (Sepsis-3 onset from the dataset's labels). Source: PhysioNet/CinC Challenge 2019 (Reyna et al., Crit Care Med 2020), ODbL licence. This is a research result, not a clinical validation. Baselines use the same hourly measurements.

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
| Prodrome | 0.481 | 0.000 | 0.065 | nan | 5.625 | 0.016 | 0.516 | 0.000 | 0.004 |
| Prodrome, no abstention | 0.481 | 0.065 | 0.065 | 2.375 | 2.375 | 0.378 | 0.000 | 0.004 | nan |
| Prodrome, threshold only | 0.481 | 0.113 | 0.113 | 3.417 | 3.417 | 0.448 | 0.000 | 0.004 | nan |
| qSOFA | 0.608 | 0.629 | 0.629 | 7.917 | 7.917 | 1.482 | 0.000 | 0.008 | nan |
| SIRS | 0.551 | 0.000 | 0.000 | nan | nan | 0.026 | 0.000 | 0.000 | nan |
| NEWS2 | 0.613 | 0.516 | 0.516 | 7.083 | 7.083 | 1.146 | 0.000 | 0.006 | nan |

Calibration ECE 0.005.

## Progression estimate (when onset is likely)

Bands: under 2 h, 2-4 h, 4-6 h, 6-12 h, 12-24 h, later or never. Septic patients, windows before onset.

Survival model: P(onset within 2/4/6/12/24 h), non-decreasing, censored where the record ends, then calibrated per horizon on validation patients. Timing columns answer 'if onset happens within 24 h, when?' for septic windows in the 24 h before onset (chance = always guessing the commonest band).

| Site | AUROC onset <2 h | AUROC <6 h | AUROC <12 h | Calibration error, 6 h | Band correct | Within one band | Median time error | Windows |
|---|---|---|---|---|---|---|---|---|
| A (held-out) | 0.740 | 0.763 | 0.753 | 0.003 | 50% | 76% | 5.9 h (chance 50% band) | 7023 |
| B (external) | 0.511 | 0.493 | 0.494 | 0.007 | 36% | 63% | 7.2 h (chance 36% band) | 11421 |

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
| age <50 | 358 | 0.635 | 0.000 | 0.250 | 0.014 | 0.487 | 0.000 | 0.235 |
| age 50-75 | 934 | 0.471 | 0.000 | 0.059 | 0.012 | 0.511 | 0.000 | 0.265 |
| age >75 | 515 | 0.449 | 0.000 | 0.042 | 0.022 | 0.544 | 0.000 | 0.267 |
| sex F | 709 | 0.459 | 0.000 | 0.032 | 0.015 | 0.557 | 0.000 | 0.252 |
| sex M | 1098 | 0.504 | 0.000 | 0.097 | 0.016 | 0.490 | 0.000 | 0.265 |
| skin I-II | 1807 | 0.481 | 0.000 | 0.065 | 0.016 | 0.516 | 0.000 | 0.260 |

## Which sensors drove true alerts (mean risk drop when removed)

- pulse: -0.003
- temp: +0.000
- breath: -0.002
- derived: -0.001

## Edge model

Ensemble: 43,808 params, AUROC 0.749, 5.5 ms/inference (CPU).  
Student: 5,712 params, AUROC 0.759, 2.0 ms/inference (CPU).  
Laptop CPU latency. Jetson numbers need TensorRT conversion on the device.
