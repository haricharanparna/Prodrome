# Prodrome - simulated-data results

> **All numbers come from SIMULATED patients.** They test that the software works end to end. They say nothing about clinical performance. Label: sepsis onset within 6 h (simulated Sepsis-3-like onset). Baselines use 4-hourly ward spot checks and 12-hourly blood tests (SIRS includes WBC; NEWS2 includes oxygen and Scale 2 for COPD).

**Alert policy** (tuned on validation patients only): risk >= 0.187 for 1 consecutive 5-min epochs; if ensemble spread > 0.109, conformal set ambiguous, or signal poor, raise REVIEW instead of ALERT; no repeat alarm for 4 h. Detection = ALERT in the 12 h before onset. False alarms = new ALERTs on never-septic patients.

## Held-out patients, site A

| | AUROC | patients_detected | patients_flagged_alert_or_review | median_hours_warning | median_hours_first_flag | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | review_precision |
|---|---|---|---|---|---|---|---|---|---|
| Prodrome | 0.877 | 1.000 | 1.000 | 2.917 | 3.250 | 0.099 | 0.485 | 0.853 | 0.295 |
| Prodrome, no abstention | 0.877 | 1.000 | 1.000 | 3.250 | 3.250 | 0.214 | 0.000 | 0.777 | nan |
| Prodrome, threshold only | 0.877 | 1.000 | 1.000 | 3.250 | 3.250 | 0.214 | 0.000 | 0.777 | nan |
| qSOFA | 0.572 | 0.412 | 0.412 | 1.750 | 1.750 | 0.099 | 0.000 | 0.261 | nan |
| SIRS | 0.611 | 0.294 | 0.294 | 1.750 | 1.750 | 0.099 | 0.000 | 0.260 | nan |
| NEWS2 | 0.568 | 0.412 | 0.412 | 1.750 | 1.750 | 0.214 | 0.000 | 0.174 | nan |

Calibration ECE 0.014.

## External site B (shifted population)

| | AUROC | patients_detected | patients_flagged_alert_or_review | median_hours_warning | median_hours_first_flag | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | review_precision |
|---|---|---|---|---|---|---|---|---|---|
| Prodrome | 0.900 | 1.000 | 1.000 | 3.083 | 4.167 | 0.140 | 0.572 | 0.872 | 0.259 |
| Prodrome, no abstention | 0.900 | 1.000 | 1.000 | 4.167 | 4.167 | 0.330 | 0.000 | 0.779 | nan |
| Prodrome, threshold only | 0.900 | 1.000 | 1.000 | 4.167 | 4.167 | 0.330 | 0.000 | 0.779 | nan |
| qSOFA | 0.525 | 0.310 | 0.310 | 1.917 | 1.917 | 0.440 | 0.000 | 0.091 | nan |
| SIRS | 0.619 | 0.241 | 0.241 | 5.583 | 5.583 | 0.140 | 0.000 | 0.214 | nan |
| NEWS2 | 0.608 | 0.310 | 0.310 | 1.417 | 1.417 | 0.200 | 0.000 | 0.109 | nan |

Calibration ECE 0.015.

## Progression estimate (when onset is likely)

Bands: under 2 h, 2-4 h, 4-6 h, 6-12 h, 12-24 h, later or never. Septic patients, windows before onset.

Survival model: P(onset within 2/4/6/12/24 h), non-decreasing, censored where the record ends, then calibrated per horizon on validation patients. Timing columns answer 'if onset happens within 24 h, when?' for septic windows in the 24 h before onset (chance = always guessing the commonest band).

| Site | AUROC onset <2 h | AUROC <6 h | AUROC <12 h | Calibration error, 6 h | Band correct | Within one band | Median time error | Windows |
|---|---|---|---|---|---|---|---|---|
| A (held-out) | 0.994 | 0.878 | 0.760 | 0.015 | 53% | 86% | 4.0 h (chance 44% band) | 4383 |
| B (external) | 0.991 | 0.901 | 0.732 | 0.017 | 54% | 85% | 4.4 h (chance 46% band) | 7776 |

## Is "I don't know" equally reliable for every skin tone?

Target coverage 80% (true answer inside the model's prediction set). Pooled thresholds vs thresholds calibrated per skin-tone group.

- I-II: 2 septic / 22 other validation patients -> shared thresholds (not enough patients)
- III-IV: 8 septic / 20 other validation patients -> shared thresholds (not enough patients)
- V-VI: 3 septic / 6 other validation patients -> shared thresholds (not enough patients)

| Site | Skin tone | Coverage, pooled | Coverage, per group | Abstain, pooled | Abstain, per group |
|---|---|---|---|---|---|
| A | I-II | 85.2% | 85.2% | 4.9% | 4.9% |
| A | III-IV | 78.4% | 78.4% | 4.8% | 4.8% |
| A | V-VI | 77.0% | 77.0% | 6.2% | 6.2% |
| B | I-II | 81.6% | 81.6% | 4.4% | 4.4% |
| B | III-IV | 85.4% | 85.4% | 5.5% | 5.5% |
| B | V-VI | 75.4% | 75.4% | 7.6% | 7.6% |

## Ablations (test AUROC)

| variant | AUROC |
|---|---|
| without pulse | 0.870 |
| without temp | 0.881 |
| without breath | 0.879 |
| without derived | 0.856 |
| full model | 0.877 |
| single member | 0.869 |
| single member, no personal baseline | 0.868 |
| single member, no long memory (1 h only) | 0.850 |
| single member, no progression head | 0.839 |
| single member, with self-supervised pretraining | 0.872 |

## Fairness audit - site A

| | n_patients | AUROC | patients_detected | patients_flagged_alert_or_review | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | signal_observed |
|---|---|---|---|---|---|---|---|---|
| age <50 | 15 | 0.883 | 1.000 | 1.000 | 0.153 | 0.525 | 0.878 | 0.987 |
| age 50-75 | 20 | 0.860 | 1.000 | 1.000 | 0.093 | 0.425 | 0.854 | 0.977 |
| age >75 | 13 | 0.915 | 1.000 | 1.000 | 0.051 | 0.529 | 0.793 | 0.978 |
| sex F | 25 | 0.891 | 1.000 | 1.000 | 0.102 | 0.655 | 0.879 | 0.978 |
| sex M | 23 | 0.851 | 1.000 | 1.000 | 0.096 | 0.306 | 0.822 | 0.983 |
| skin I-II | 22 | 0.851 | 1.000 | 1.000 | 0.090 | 0.385 | 0.853 | 0.994 |
| skin III-IV | 13 | 0.867 | 1.000 | 1.000 | 0.146 | 0.818 | 0.838 | 0.985 |
| skin V-VI | 13 | 0.896 | 1.000 | 1.000 | 0.073 | 0.338 | 0.871 | 0.951 |

## Fairness audit - site B

| | n_patients | AUROC | patients_detected | patients_flagged_alert_or_review | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | signal_observed |
|---|---|---|---|---|---|---|---|---|
| age <50 | 6 | 0.768 | 1.000 | 1.000 | 0.000 | 0.533 | 1.000 | 0.974 |
| age 50-75 | 38 | 0.915 | 1.000 | 1.000 | 0.216 | 0.665 | 0.901 | 0.975 |
| age >75 | 36 | 0.897 | 1.000 | 1.000 | 0.073 | 0.475 | 0.845 | 0.974 |
| sex F | 40 | 0.914 | 1.000 | 1.000 | 0.094 | 0.341 | 0.939 | 0.976 |
| sex M | 40 | 0.887 | 1.000 | 1.000 | 0.191 | 0.826 | 0.817 | 0.973 |
| skin I-II | 15 | 0.939 | 1.000 | 1.000 | 0.102 | 0.503 | 0.972 | 0.993 |
| skin III-IV | 32 | 0.938 | 1.000 | 1.000 | 0.076 | 0.429 | 0.894 | 0.985 |
| skin V-VI | 33 | 0.830 | 1.000 | 1.000 | 0.218 | 0.744 | 0.797 | 0.956 |

## Which sensors drove true alerts (mean risk drop when removed)

- pulse: +0.055
- temp: -0.011
- breath: +0.008
- derived: -0.003

## Edge model

Ensemble: 43,808 params, AUROC 0.877, 4.0 ms/inference (CPU).  
Student: 5,712 params, AUROC 0.851, 1.5 ms/inference (CPU).  
Laptop CPU latency. Jetson numbers need TensorRT conversion on the device.
