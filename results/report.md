# Prodrome - simulated-data results

> **All numbers come from SIMULATED patients.** They test that the software works end to end. They say nothing about clinical performance. Label: sepsis onset within 6 h (simulated Sepsis-3-like onset). Baselines use 4-hourly ward spot checks and 12-hourly blood tests (SIRS includes WBC; NEWS2 includes oxygen and Scale 2 for COPD).

**Alert policy** (tuned on validation patients only): risk >= 0.097 for 3 consecutive 5-min epochs; if ensemble spread > None, conformal set ambiguous, or signal poor, raise REVIEW instead of ALERT; no repeat alarm for 4 h. Detection = ALERT in the 12 h before onset. False alarms = new ALERTs on never-septic patients.

## Held-out patients, site A

| | AUROC | patients_detected | patients_flagged_alert_or_review | median_hours_warning | median_hours_first_flag | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | review_precision |
|---|---|---|---|---|---|---|---|---|---|
| Prodrome | 0.842 | 1.000 | 1.000 | 2.833 | 3.333 | 0.230 | 0.373 | 0.682 | 0.168 |
| Prodrome, no abstention | 0.842 | 1.000 | 1.000 | 3.333 | 3.333 | 0.428 | 0.000 | 0.569 | nan |
| Prodrome, threshold only | 0.842 | 1.000 | 1.000 | 3.500 | 3.500 | 0.592 | 0.000 | 0.533 | nan |
| qSOFA | 0.572 | 0.412 | 0.412 | 1.750 | 1.750 | 0.099 | 0.000 | 0.261 | nan |
| SIRS | 0.611 | 0.294 | 0.294 | 1.750 | 1.750 | 0.099 | 0.000 | 0.260 | nan |
| NEWS2 | 0.568 | 0.412 | 0.412 | 1.750 | 1.750 | 0.214 | 0.000 | 0.174 | nan |

Calibration ECE 0.016.

## External site B (shifted population)

| | AUROC | patients_detected | patients_flagged_alert_or_review | median_hours_warning | median_hours_first_flag | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | review_precision |
|---|---|---|---|---|---|---|---|---|---|
| Prodrome | 0.869 | 1.000 | 1.000 | 4.000 | 4.083 | 0.320 | 0.112 | 0.705 | 0.331 |
| Prodrome, no abstention | 0.869 | 1.000 | 1.000 | 4.083 | 4.083 | 0.400 | 0.000 | 0.680 | nan |
| Prodrome, threshold only | 0.869 | 1.000 | 1.000 | 4.417 | 4.417 | 0.520 | 0.000 | 0.637 | nan |
| qSOFA | 0.525 | 0.310 | 0.310 | 1.917 | 1.917 | 0.440 | 0.000 | 0.091 | nan |
| SIRS | 0.619 | 0.241 | 0.241 | 5.583 | 5.583 | 0.140 | 0.000 | 0.214 | nan |
| NEWS2 | 0.608 | 0.310 | 0.310 | 1.417 | 1.417 | 0.200 | 0.000 | 0.109 | nan |

Calibration ECE 0.014.

## Progression estimate (when onset is likely)

Bands: under 2 h, 2-4 h, 4-6 h, 6-12 h, 12-24 h, later or never. Septic patients, windows before onset.

| Site | Band correct | Within one band | Expected-hours error, last 12 h (h) | Windows |
|---|---|---|---|---|
| A (held-out) | 29% | 67% | 12.1 | 5644 |
| B (external) | 28% | 68% | 12.4 | 9928 |

## Is "I don't know" equally reliable for every skin tone?

Target coverage 80% (true answer inside the model's prediction set). Pooled thresholds vs thresholds calibrated per skin-tone group.

| Site | Skin tone | Coverage, pooled | Coverage, per group | Abstain, pooled | Abstain, per group |
|---|---|---|---|---|---|
| A | I-II | 85.1% | 99.0% | 6.4% | 13.7% |
| A | III-IV | 75.5% | 75.3% | 6.3% | 25.6% |
| A | V-VI | 81.7% | 95.5% | 8.3% | 15.0% |
| B | I-II | 87.1% | 99.2% | 5.8% | 12.6% |
| B | III-IV | 83.4% | 82.8% | 7.7% | 26.3% |
| B | V-VI | 74.2% | 95.0% | 9.9% | 21.9% |

## Ablations (test AUROC)

| variant | AUROC |
|---|---|
| without pulse | 0.843 |
| without temp | 0.844 |
| without breath | 0.846 |
| without derived | 0.830 |
| full model | 0.842 |
| single member | 0.831 |
| single member, no personal baseline | 0.849 |
| single member, no long memory (1 h only) | 0.836 |
| single member, no progression head | 0.833 |
| single member, with self-supervised pretraining | 0.836 |

## Fairness audit - site A

| | n_patients | AUROC | patients_detected | patients_flagged_alert_or_review | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | signal_observed |
|---|---|---|---|---|---|---|---|---|
| age <50 | 15 | 0.820 | 1.000 | 1.000 | 0.255 | 0.202 | 0.655 | 0.987 |
| age 50-75 | 20 | 0.827 | 1.000 | 1.000 | 0.185 | 0.546 | 0.880 | 0.977 |
| age >75 | 13 | 0.923 | 1.000 | 1.000 | 0.255 | 0.309 | 0.410 | 0.978 |
| sex F | 25 | 0.828 | 1.000 | 1.000 | 0.272 | 0.340 | 0.610 | 0.978 |
| sex M | 23 | 0.860 | 1.000 | 1.000 | 0.191 | 0.408 | 0.817 | 0.983 |
| skin I-II | 22 | 0.862 | 1.000 | 1.000 | 0.120 | 0.770 | 0.907 | 0.994 |
| skin III-IV | 13 | 0.796 | 1.000 | 1.000 | 0.510 | 0.000 | 0.506 | 0.985 |
| skin V-VI | 13 | 0.853 | 1.000 | 1.000 | 0.218 | 0.000 | 0.860 | 0.951 |

## Fairness audit - site B

| | n_patients | AUROC | patients_detected | patients_flagged_alert_or_review | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | signal_observed |
|---|---|---|---|---|---|---|---|---|
| age <50 | 6 | 0.783 | 1.000 | 1.000 | 0.255 | 0.213 | 0.735 | 0.974 |
| age 50-75 | 38 | 0.897 | 1.000 | 1.000 | 0.353 | 0.106 | 0.705 | 0.975 |
| age >75 | 36 | 0.852 | 1.000 | 1.000 | 0.291 | 0.102 | 0.704 | 0.974 |
| sex F | 40 | 0.888 | 1.000 | 1.000 | 0.321 | 0.085 | 0.698 | 0.976 |
| sex M | 40 | 0.853 | 1.000 | 1.000 | 0.319 | 0.140 | 0.713 | 0.973 |
| skin I-II | 15 | 0.951 | 1.000 | 1.000 | 0.000 | 0.581 | 1.000 | 0.993 |
| skin III-IV | 32 | 0.926 | 1.000 | 1.000 | 0.408 | 0.000 | 0.677 | 0.985 |
| skin V-VI | 33 | 0.760 | 1.000 | 1.000 | 0.388 | 0.000 | 0.650 | 0.956 |

## Which sensors drove true alerts (mean risk drop when removed)

- pulse: +0.032
- temp: -0.017
- breath: +0.011
- derived: +0.005

## Edge model

Ensemble: 43,874 params, AUROC 0.842, 5.8 ms/inference (CPU).  
Student: 5,729 params, AUROC 0.841, 1.7 ms/inference (CPU).  
Laptop CPU latency. Jetson numbers need TensorRT conversion on the device.
