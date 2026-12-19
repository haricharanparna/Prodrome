# Prodrome fairness audit

> **Simulated data.** The simulator was built with known skin-tone effects on the optical sensor (lower PPG signal quality and SpO2 over-reading on darker skin, as reported for real pulse oximeters). This audit shows the method works and catches such effects. The sizes of the gaps say nothing about real patients until it is re-run on MIMIC/eICU and on the volunteer recordings.

Evaluation cohort: 450 new simulated patients (half skin type V-VI), 48 h each. Model and alert policy unchanged from training. 95% bootstrap intervals over patients (1000 resamples). A gap is flagged only when its interval excludes zero.

## Significant gaps

| Group | vs | Metric | Difference (95% CI) | Direction |
|---|---|---|---|---|
| V-VI (skin tone) | I-II | PPG rejected for poor quality | +10 pts (+10 pts to +11 pts) | worse |
| III-IV (skin tone) | I-II | PPG rejected for poor quality | +2 pts (+1 pts to +2 pts) | worse |
| >75 (age) | 50-75 | Calibration error (ECE) | +0.01 (+0.00 to +0.02) | worse |
| V-VI (skin tone) | I-II | SpO2 bias (measured - true) | +1.31 (+1.27 to +1.35) | n/a |
| III-IV (skin tone) | I-II | SpO2 bias (measured - true) | +0.66 (+0.62 to +0.71) | n/a |
| V-VI (skin tone) | I-II | False alarms per patient-day | -0.08 (-0.17 to -0.00) | better |

## By skin tone (reference: I-II)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| I-II | 120 (32) | 100% (100%-100%) | 4.38 (3.58-5.33) | 0.20 (0.13-0.28) | 1% (1%-1%) | 0.915 (0.886-0.942) | 0.007 (0.004-0.011) | 1% (1%-1%) | 0.17 (0.14-0.21) |
| III-IV | 121 (41) | 100% (100%-100%) | 4.17 (3.08-4.75) | 0.20 (0.12-0.28) | 1% (1%-1%) | 0.875 (0.847-0.910) | 0.006 (0.003-0.010) | 3% (3%-3%) | 0.84 (0.81-0.87) |
| V-VI | 209 (67) | 100% (100%-100%) | 3.75 (3.00-4.29) | 0.12 (0.08-0.17) | 1% (1%-1%) | 0.879 (0.857-0.903) | 0.005 (0.002-0.008) | 12% (11%-12%) | 1.49 (1.46-1.51) |

## By age (reference: 50-75)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| <50 | 114 (37) | 100% (100%-100%) | 3.83 (3.25-4.50) | 0.12 (0.06-0.18) | 1% (1%-1%) | 0.900 (0.871-0.937) | 0.004 (0.002-0.008) | 6% (5%-7%) | 0.95 (0.84-1.05) |
| 50-75 | 255 (69) | 100% (100%-100%) | 4.00 (3.08-4.42) | 0.19 (0.14-0.24) | 1% (1%-1%) | 0.891 (0.867-0.912) | 0.004 (0.002-0.007) | 7% (6%-7%) | 0.96 (0.89-1.03) |
| >75 | 81 (34) | 100% (100%-100%) | 4.21 (3.25-5.42) | 0.14 (0.07-0.23) | 1% (1%-1%) | 0.864 (0.824-0.901) | 0.012 (0.005-0.020) | 6% (5%-8%) | 0.98 (0.85-1.10) |

## By sex (reference: female)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| female | 199 (65) | 100% (100%-100%) | 3.75 (3.12-4.25) | 0.17 (0.11-0.24) | 1% (1%-1%) | 0.878 (0.854-0.906) | 0.005 (0.002-0.009) | 7% (6%-8%) | 0.94 (0.86-1.02) |
| male | 251 (75) | 100% (100%-100%) | 4.25 (3.54-5.00) | 0.16 (0.12-0.20) | 1% (1%-1%) | 0.895 (0.873-0.918) | 0.003 (0.002-0.006) | 6% (6%-7%) | 0.98 (0.91-1.05) |

## Does the optical sensor cause the skin-tone gap?

Same patients, PPG sensor removed from the model input:

| Skin tone | Detection (with PPG) | Detection (no PPG) | AUROC (with PPG) | AUROC (no PPG) | False alarms/day (with) | (no PPG) |
|---|---|---|---|---|---|---|
| I-II | 100% (100%-100%) | 100% (100%-100%) | 0.915 (0.886-0.942) | 0.917 (0.887-0.946) | 0.20 (0.13-0.28) | 0.23 (0.12-0.35) |
| III-IV | 100% (100%-100%) | 100% (100%-100%) | 0.875 (0.847-0.910) | 0.886 (0.859-0.918) | 0.20 (0.12-0.28) | 0.20 (0.13-0.27) |
| V-VI | 100% (100%-100%) | 100% (100%-100%) | 0.879 (0.857-0.903) | 0.889 (0.871-0.913) | 0.12 (0.08-0.17) | 0.13 (0.08-0.17) |

Significant skin-tone gaps without PPG: PPG rejected for poor quality (V-VI), PPG rejected for poor quality (III-IV), SpO2 bias (measured - true) (V-VI), SpO2 bias (measured - true) (III-IV), Calibration error (ECE) (V-VI), Calibration error (ECE) (III-IV).

## What to do with this

- Report these tables in the proposal as a core result, not an appendix.
- Re-run `python run_fairness.py` after MIMIC/eICU training; for real data, replace Fitzpatrick type with recorded race/ethnicity and, where available, measured skin tone.
- In the volunteer study, compare patch SpO2 with a reference by skin type (the SpO2 bias column).
- Options if a gap is real: weight PPG by its measured quality, lean more on ECG/temperature for affected patients, calibrate per group, or collect more data from under-represented groups. Re-audit after any change.
