# Prodrome - simulated-data results

> **All numbers come from SIMULATED patients.** They test that the software works end to end. They say nothing about clinical performance. Label: sepsis onset within 6 h (simulated Sepsis-3-like onset). Baselines use 4-hourly ward spot checks and 12-hourly blood tests (SIRS includes WBC; NEWS2 includes oxygen and Scale 2 for COPD).

**Alert policy** (tuned on validation patients only): risk >= 0.131 for 1 consecutive 5-min epochs; if ensemble spread > 0.249, conformal set ambiguous, or signal poor, raise REVIEW instead of ALERT; no repeat alarm for 4 h. Detection = ALERT in the 12 h before onset. False alarms = new ALERTs on never-septic patients.

## Held-out patients, site A

| | AUROC | patients_detected | patients_flagged_alert_or_review | median_hours_warning | median_hours_first_flag | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | review_precision |
|---|---|---|---|---|---|---|---|---|---|
| Prodrome | 0.871 | 1.000 | 1.000 | 4.000 | 4.458 | 0.548 | 0.717 | 0.778 | 0.268 |
| Prodrome, no abstention | 0.871 | 1.000 | 1.000 | 4.417 | 4.417 | 0.637 | 0.000 | 0.718 | nan |
| Prodrome, threshold only | 0.871 | 1.000 | 1.000 | 4.417 | 4.417 | 0.637 | 0.000 | 0.718 | nan |
| qSOFA | 0.525 | 0.400 | 0.400 | 1.250 | 1.250 | 0.287 | 0.000 | 0.091 | nan |
| SIRS | 0.545 | 0.300 | 0.300 | 1.417 | 1.417 | 0.140 | 0.000 | 0.161 | nan |
| NEWS2 | 0.613 | 0.525 | 0.525 | 1.500 | 1.500 | 0.185 | 0.000 | 0.189 | nan |

Calibration ECE 0.005.

## External site B (shifted population)

| | AUROC | patients_detected | patients_flagged_alert_or_review | median_hours_warning | median_hours_first_flag | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | review_precision |
|---|---|---|---|---|---|---|---|---|---|
| Prodrome | 0.847 | 1.000 | 1.000 | 3.583 | 3.583 | 0.412 | 0.623 | 0.769 | 0.294 |
| Prodrome, no abstention | 0.847 | 1.000 | 1.000 | 3.583 | 3.583 | 0.551 | 0.000 | 0.710 | nan |
| Prodrome, threshold only | 0.847 | 1.000 | 1.000 | 3.583 | 3.583 | 0.551 | 0.000 | 0.710 | nan |
| qSOFA | 0.579 | 0.446 | 0.446 | 3.500 | 3.500 | 0.468 | 0.000 | 0.133 | nan |
| SIRS | 0.600 | 0.277 | 0.277 | 2.292 | 2.292 | 0.042 | 0.000 | 0.414 | nan |
| NEWS2 | 0.630 | 0.492 | 0.492 | 3.042 | 3.042 | 0.306 | 0.000 | 0.196 | nan |

Calibration ECE 0.009.

## Progression estimate (when onset is likely)

Bands: under 2 h, 2-4 h, 4-6 h, 6-12 h, 12-24 h, later or never. Septic patients, windows before onset.

Survival model: P(onset within 2/4/6/12/24 h), non-decreasing, censored where the record ends, then calibrated per horizon on validation patients. Timing columns answer 'if onset happens within 24 h, when?' for septic windows in the 24 h before onset (chance = always guessing the commonest band).

| Site | AUROC onset <2 h | AUROC <6 h | AUROC <12 h | Calibration error, 6 h | Band correct | Within one band | Median time error | Windows |
|---|---|---|---|---|---|---|---|---|
| A (held-out) | 0.998 | 0.872 | 0.670 | 0.005 | 55% | 89% | 3.8 h (chance 42% band) | 9990 |
| B (external) | 0.990 | 0.852 | 0.676 | 0.009 | 52% | 86% | 4.2 h (chance 44% band) | 16691 |

## Is "I don't know" equally reliable for every skin tone?

Target coverage 80% (true answer inside the model's prediction set). Pooled thresholds vs thresholds calibrated per skin-tone group.

- I-II: 14 septic / 52 other validation patients -> shared thresholds (not enough patients)
- III-IV: 13 septic / 35 other validation patients -> shared thresholds (not enough patients)
- V-VI: 3 septic / 33 other validation patients -> shared thresholds (not enough patients)

| Site | Skin tone | Coverage, pooled | Coverage, per group | Abstain, pooled | Abstain, per group |
|---|---|---|---|---|---|
| A | I-II | 83.5% | 83.5% | 8.2% | 8.2% |
| A | III-IV | 86.1% | 86.1% | 7.5% | 7.5% |
| A | V-VI | 77.0% | 77.0% | 10.1% | 10.1% |
| B | I-II | 84.3% | 84.3% | 7.3% | 7.3% |
| B | III-IV | 85.8% | 85.8% | 7.6% | 7.6% |
| B | V-VI | 83.1% | 83.1% | 8.9% | 8.9% |

## Ablations (test AUROC)

| variant | AUROC |
|---|---|
| without pulse | 0.874 |
| without temp | 0.877 |
| without breath | 0.864 |
| without derived | 0.869 |
| full model | 0.871 |
| single member | 0.869 |
| single member, no personal baseline | 0.868 |
| single member, no long memory (1 h only) | 0.850 |
| single member, no progression head | 0.839 |
| single member, with self-supervised pretraining | 0.872 |

## Fairness audit - site A

| | n_patients | AUROC | patients_detected | patients_flagged_alert_or_review | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | signal_observed |
|---|---|---|---|---|---|---|---|---|
| age <50 | 27 | 0.946 | 1.000 | 1.000 | 0.751 | 0.720 | 0.642 | 0.987 |
| age 50-75 | 68 | 0.841 | 1.000 | 1.000 | 0.545 | 0.763 | 0.826 | 0.983 |
| age >75 | 25 | 0.891 | 1.000 | 1.000 | 0.340 | 0.593 | 0.843 | 0.977 |
| sex F | 60 | 0.869 | 1.000 | 1.000 | 0.644 | 0.923 | 0.775 | 0.984 |
| sex M | 60 | 0.874 | 1.000 | 1.000 | 0.461 | 0.513 | 0.782 | 0.982 |
| skin I-II | 51 | 0.881 | 1.000 | 1.000 | 0.538 | 0.704 | 0.779 | 0.993 |
| skin III-IV | 43 | 0.878 | 1.000 | 1.000 | 0.437 | 0.479 | 0.771 | 0.986 |
| skin V-VI | 26 | 0.845 | 1.000 | 1.000 | 0.765 | 1.138 | 0.788 | 0.956 |

## Fairness audit - site B

| | n_patients | AUROC | patients_detected | patients_flagged_alert_or_review | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | signal_observed |
|---|---|---|---|---|---|---|---|---|
| age <50 | 22 | 0.808 | 1.000 | 1.000 | 0.467 | 0.782 | 0.818 | 0.965 |
| age 50-75 | 98 | 0.864 | 1.000 | 1.000 | 0.395 | 0.486 | 0.724 | 0.976 |
| age >75 | 80 | 0.839 | 1.000 | 1.000 | 0.422 | 0.758 | 0.804 | 0.972 |
| sex F | 85 | 0.883 | 1.000 | 1.000 | 0.437 | 0.649 | 0.810 | 0.971 |
| sex M | 115 | 0.817 | 1.000 | 1.000 | 0.394 | 0.604 | 0.732 | 0.975 |
| skin I-II | 59 | 0.812 | 1.000 | 1.000 | 0.366 | 0.670 | 0.740 | 0.992 |
| skin III-IV | 49 | 0.881 | 1.000 | 1.000 | 0.335 | 0.572 | 0.861 | 0.986 |
| skin V-VI | 92 | 0.854 | 1.000 | 1.000 | 0.485 | 0.620 | 0.750 | 0.954 |

## Which sensors drove true alerts (mean risk drop when removed)

- pulse: +0.011
- temp: -0.010
- breath: +0.009
- derived: +0.014

## Edge model

Ensemble: 43,808 params, AUROC 0.871, 4.0 ms/inference (CPU).  
Student: 5,712 params, AUROC 0.851, 1.5 ms/inference (CPU).  
Laptop CPU latency. Jetson numbers need TensorRT conversion on the device.
