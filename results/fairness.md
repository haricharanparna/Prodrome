# Prodrome fairness audit

> **Simulated data.** The simulator was built with known skin-tone effects on the optical sensor (lower PPG signal quality and SpO2 over-reading on darker skin, as reported for real pulse oximeters). This audit shows the method works and catches such effects. The sizes of the gaps say nothing about real patients until it is re-run on MIMIC/eICU and on the volunteer recordings.

Evaluation cohort: 450 new simulated patients (half skin type V-VI), 48 h each. Model and alert policy unchanged from training. 95% bootstrap intervals over patients (1000 resamples). A gap is flagged only when its interval excludes zero.

## Significant gaps

| Group | vs | Metric | Difference (95% CI) | Direction |
|---|---|---|---|---|
| V-VI (skin tone) | I-II | PPG rejected for poor quality | +10 pts (+10 pts to +11 pts) | worse |
| V-VI (skin tone) | I-II | AUROC | -0.07 (-0.11 to -0.03) | worse |
| III-IV (skin tone) | I-II | PPG rejected for poor quality | +2 pts (+1 pts to +2 pts) | worse |
| >75 (age) | 50-75 | Calibration error (ECE) | +0.01 (+0.00 to +0.02) | worse |
| V-VI (skin tone) | I-II | SpO2 bias (measured - true) | +1.31 (+1.27 to +1.35) | n/a |
| III-IV (skin tone) | I-II | SpO2 bias (measured - true) | +0.66 (+0.62 to +0.71) | n/a |
| V-VI (skin tone) | I-II | Reviews per patient-day | -0.21 (-0.42 to -0.03) | better |

## By skin tone (reference: I-II)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| I-II | 120 (32) | 100% (100%-100%) | 5.12 (4.08-6.25) | 0.36 (0.28-0.46) | 8% (7%-9%) | 0.919 (0.893-0.948) | 0.005 (0.003-0.008) | 1% (1%-1%) | 0.17 (0.14-0.21) |
| III-IV | 121 (41) | 100% (100%-100%) | 4.42 (3.67-4.75) | 0.45 (0.33-0.57) | 8% (7%-9%) | 0.917 (0.901-0.934) | 0.005 (0.002-0.010) | 3% (3%-3%) | 0.84 (0.81-0.87) |
| V-VI | 209 (67) | 99% (95%-100%) | 4.33 (3.58-4.83) | 0.37 (0.30-0.43) | 9% (9%-10%) | 0.845 (0.817-0.881) | 0.007 (0.003-0.010) | 12% (11%-12%) | 1.49 (1.46-1.51) |

## By age (reference: 50-75)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| <50 | 114 (37) | 100% (100%-100%) | 4.58 (3.75-5.17) | 0.36 (0.27-0.44) | 9% (8%-10%) | 0.895 (0.867-0.922) | 0.004 (0.002-0.008) | 6% (5%-7%) | 0.95 (0.84-1.05) |
| 50-75 | 255 (69) | 99% (95%-100%) | 4.42 (3.92-5.00) | 0.38 (0.32-0.44) | 9% (8%-9%) | 0.878 (0.851-0.905) | 0.002 (0.002-0.005) | 7% (6%-7%) | 0.96 (0.89-1.03) |
| >75 | 81 (34) | 100% (100%-100%) | 4.46 (3.50-5.25) | 0.47 (0.31-0.64) | 8% (7%-10%) | 0.884 (0.855-0.915) | 0.013 (0.004-0.021) | 6% (5%-8%) | 0.98 (0.85-1.10) |

## By sex (reference: female)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| female | 199 (65) | 98% (95%-100%) | 4.21 (3.83-5.08) | 0.36 (0.29-0.43) | 9% (8%-9%) | 0.878 (0.855-0.905) | 0.007 (0.003-0.011) | 7% (6%-8%) | 0.94 (0.86-1.02) |
| male | 251 (75) | 100% (100%-100%) | 4.58 (4.08-4.96) | 0.41 (0.34-0.48) | 9% (8%-9%) | 0.889 (0.866-0.913) | 0.002 (0.002-0.005) | 6% (6%-7%) | 0.98 (0.91-1.05) |

## Does the optical sensor cause the skin-tone gap?

Same patients, PPG sensor removed from the model input:

| Skin tone | Detection (with PPG) | Detection (no PPG) | AUROC (with PPG) | AUROC (no PPG) | False alarms/day (with) | (no PPG) |
|---|---|---|---|---|---|---|
| I-II | 100% (100%-100%) | 97% (89%-100%) | 0.919 (0.893-0.948) | 0.918 (0.894-0.944) | 0.36 (0.28-0.46) | 0.47 (0.38-0.58) |
| III-IV | 100% (100%-100%) | 100% (100%-100%) | 0.917 (0.901-0.934) | 0.909 (0.888-0.932) | 0.45 (0.33-0.57) | 0.64 (0.50-0.78) |
| V-VI | 99% (95%-100%) | 99% (95%-100%) | 0.845 (0.817-0.881) | 0.855 (0.829-0.888) | 0.37 (0.30-0.43) | 0.51 (0.43-0.60) |

Significant skin-tone gaps without PPG: False alarms per patient-day (III-IV), PPG rejected for poor quality (V-VI), AUROC (V-VI), PPG rejected for poor quality (III-IV), SpO2 bias (measured - true) (V-VI), SpO2 bias (measured - true) (III-IV).

## Camera heart rate (rPPG) and pulse board, measured on raw signals

Simulated windows: 6 skin types x heart rates [55, 75, 100, 125] x movement [0.0, 0.06, 0.15] x 8 repeats. 'Kept' = passed the quality check (score >= 0.5).

| Skin tone | Camera HR kept | Kept within 5 bpm | Error when kept (bpm) | Wrong (>=10 bpm) but kept | Pulse board kept | SpO2 bias |
|---|---|---|---|---|---|---|
| I-II | 80% (74-86) | 88% (83-93) | 2.4 (2.0-2.8) | 1% (0-3) | 92% (88-95) | -0.35 (-0.43--0.28) |
| III-IV | 51% (44-58) | 92% (86-97) | 2.0 (1.6-2.5) | 2% (0-4) | 95% (92-98) | 0.00 (-0.07-0.09) |
| V-VI | 8% (4-12) | 100% (100-100) | 1.1 (0.6-1.6) | 0% (0-0) | 93% (90-96) | 0.40 (0.32-0.48) |

Camera heart rate kept, by movement:

| Skin tone | movement 0.0 | movement 0.06 | movement 0.15 |
|---|---|---|---|
| I-II | 95% | 86% | 59% |
| III-IV | 83% | 53% | 17% |
| V-VI | 22% | 2% | 0% |

Significant sensor gaps vs I-II: Camera heart rate passes quality check III-IV -0.29 (-0.38 to -0.20); SpO2 bias, pulse board (measured - true) III-IV +0.35 (+0.24 to +0.46); Camera heart rate passes quality check V-VI -0.72 (-0.79 to -0.65); Kept camera readings within 5 bpm V-VI +0.12 (+0.07 to +0.17); Camera error when kept (bpm) V-VI -1.29 (-1.89 to -0.69); SpO2 bias, pulse board (measured - true) V-VI +0.75 (+0.64 to +0.85).

## Pulse board off: does camera heart rate keep Prodrome working for everyone?

Same patients. All pulse-board measures removed; heart rate from the camera only, available and accurate per skin tone and movement as measured above.

| Skin tone | Detected: all sensors | Detected: pulse off, no camera | Detected: pulse off + camera HR | AUROC: all | AUROC: pulse off | AUROC: + camera HR | False alarms/day: + camera HR |
|---|---|---|---|---|---|---|---|
| I-II | 100% (100%-100%) | 97% (89%-100%) | 97% (89%-100%) | 0.919 (0.893-0.948) | 0.918 (0.894-0.944) | 0.914 (0.884-0.942) | 0.10 (0.05-0.15) |
| III-IV | 100% (100%-100%) | 100% (100%-100%) | 100% (100%-100%) | 0.917 (0.901-0.934) | 0.909 (0.888-0.932) | 0.883 (0.860-0.916) | 0.13 (0.08-0.19) |
| V-VI | 99% (95%-100%) | 99% (95%-100%) | 97% (92%-100%) | 0.845 (0.817-0.881) | 0.855 (0.829-0.888) | 0.841 (0.815-0.877) | 0.09 (0.06-0.12) |

Significant skin-tone gaps with camera heart rate only: AUROC (V-VI), "I don't know" rate (V-VI).

## What to do with this

- Report these tables in the proposal as a core result, not an appendix.
- Re-run `python tools/run_fairness.py` after MIMIC/eICU training; for real data, replace Fitzpatrick type with recorded race/ethnicity and, where available, measured skin tone.
- In the volunteer study, compare patch SpO2 with a reference by skin type (the SpO2 bias column).
- Options if a gap is real: weight PPG by its measured quality, lean more on ECG/temperature for affected patients, calibrate per group, or collect more data from under-represented groups. Re-audit after any change.
