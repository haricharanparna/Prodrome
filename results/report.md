# Prodrome - simulated-data results

> **All numbers come from SIMULATED patients.** They test that the software works end to end. They say nothing about clinical performance. Label: sepsis onset within 6 h (simulated Sepsis-3-like onset). Baselines use 4-hourly ward spot checks and 12-hourly blood tests (SIRS includes WBC; NEWS2 includes oxygen and Scale 2 for COPD).

**Alert policy** (tuned on validation patients only): risk >= 0.162 for 1 consecutive 5-min epochs; if ensemble spread > 0.095, conformal set ambiguous, or signal poor, raise REVIEW instead of ALERT; no repeat alarm for 4 h. Detection = ALERT in the 12 h before onset. False alarms = new ALERTs on never-septic patients.

## Held-out patients, site A

| | AUROC | patients_detected | patients_flagged_alert_or_review | median_hours_warning | median_hours_first_flag | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | review_precision |
|---|---|---|---|---|---|---|---|---|---|
| Prodrome | 0.848 | 1.000 | 1.000 | 2.833 | 3.083 | 0.263 | 0.709 | 0.805 | 0.216 |
| Prodrome, no abstention | 0.848 | 1.000 | 1.000 | 3.083 | 3.083 | 0.411 | 0.000 | 0.676 | nan |
| Prodrome, threshold only | 0.848 | 1.000 | 1.000 | 3.083 | 3.083 | 0.411 | 0.000 | 0.676 | nan |
| qSOFA | 0.572 | 0.412 | 0.412 | 1.750 | 1.750 | 0.099 | 0.000 | 0.261 | nan |
| SIRS | 0.611 | 0.294 | 0.294 | 1.750 | 1.750 | 0.099 | 0.000 | 0.260 | nan |
| NEWS2 | 0.568 | 0.412 | 0.412 | 1.750 | 1.750 | 0.214 | 0.000 | 0.174 | nan |

Calibration ECE 0.011.

## External site B (shifted population)

| | AUROC | patients_detected | patients_flagged_alert_or_review | median_hours_warning | median_hours_first_flag | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | review_precision |
|---|---|---|---|---|---|---|---|---|---|
| Prodrome | 0.875 | 1.000 | 1.000 | 3.833 | 4.583 | 0.160 | 0.766 | 0.917 | 0.359 |
| Prodrome, no abstention | 0.875 | 1.000 | 1.000 | 4.583 | 4.583 | 0.400 | 0.000 | 0.755 | nan |
| Prodrome, threshold only | 0.875 | 1.000 | 1.000 | 4.583 | 4.583 | 0.400 | 0.000 | 0.755 | nan |
| qSOFA | 0.525 | 0.310 | 0.310 | 1.917 | 1.917 | 0.440 | 0.000 | 0.091 | nan |
| SIRS | 0.619 | 0.241 | 0.241 | 5.583 | 5.583 | 0.140 | 0.000 | 0.214 | nan |
| NEWS2 | 0.608 | 0.310 | 0.310 | 1.417 | 1.417 | 0.200 | 0.000 | 0.109 | nan |

Calibration ECE 0.007.

## Ablations (test AUROC)

| variant | AUROC |
|---|---|
| without pulse | 0.845 |
| without temp | 0.853 |
| without breath | 0.847 |
| without derived | 0.838 |
| full model | 0.848 |
| single member, with personal baseline | 0.843 |
| single member, no personal baseline | 0.834 |

## Fairness audit - site A

| | n_patients | AUROC | patients_detected | patients_flagged_alert_or_review | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | signal_observed |
|---|---|---|---|---|---|---|---|---|
| age <50 | 15 | 0.867 | 1.000 | 1.000 | 0.357 | 0.605 | 0.736 | 0.987 |
| age 50-75 | 20 | 0.810 | 1.000 | 1.000 | 0.232 | 0.820 | 0.844 | 0.977 |
| age >75 | 13 | 0.925 | 1.000 | 1.000 | 0.204 | 0.661 | 0.843 | 0.978 |
| sex F | 25 | 0.834 | 1.000 | 1.000 | 0.340 | 0.825 | 0.779 | 0.978 |
| sex M | 23 | 0.860 | 1.000 | 1.000 | 0.191 | 0.586 | 0.843 | 0.983 |
| skin I-II | 22 | 0.841 | 1.000 | 1.000 | 0.270 | 0.719 | 0.756 | 0.994 |
| skin III-IV | 13 | 0.865 | 1.000 | 1.000 | 0.291 | 0.867 | 0.814 | 0.985 |
| skin V-VI | 13 | 0.826 | 1.000 | 1.000 | 0.218 | 0.531 | 0.838 | 0.951 |

## Fairness audit - site B

| | n_patients | AUROC | patients_detected | patients_flagged_alert_or_review | false_alarms_per_patient_day | reviews_per_patient_day | alert_precision | signal_observed |
|---|---|---|---|---|---|---|---|---|
| age <50 | 6 | 0.869 | 1.000 | 1.000 | 0.127 | 0.533 | 0.932 | 0.974 |
| age 50-75 | 38 | 0.900 | 1.000 | 1.000 | 0.196 | 0.665 | 0.945 | 0.975 |
| age >75 | 36 | 0.853 | 1.000 | 1.000 | 0.121 | 0.916 | 0.896 | 0.974 |
| sex F | 40 | 0.892 | 1.000 | 1.000 | 0.151 | 0.725 | 0.940 | 0.976 |
| sex M | 40 | 0.862 | 1.000 | 1.000 | 0.170 | 0.810 | 0.897 | 0.973 |
| skin I-II | 15 | 0.964 | 1.000 | 1.000 | 0.255 | 0.620 | 0.934 | 0.993 |
| skin III-IV | 32 | 0.922 | 1.000 | 1.000 | 0.127 | 0.821 | 0.924 | 0.985 |
| skin V-VI | 33 | 0.772 | 1.000 | 1.000 | 0.146 | 0.781 | 0.897 | 0.956 |

## Which sensors drove true alerts (mean risk drop when removed)

- pulse: +0.033
- temp: -0.033
- breath: -0.008
- derived: +0.009

## Edge model

Ensemble: 38,658 params, AUROC 0.848, 1.5 ms/inference (CPU).  
Student: 4,401 params, AUROC 0.865, 0.4 ms/inference (CPU).  
Laptop CPU latency. Jetson numbers need TensorRT conversion on the device.
