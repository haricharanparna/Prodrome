# Prodrome fairness audit

> **Simulated data.** The simulator was built with known skin-tone effects on the optical sensor (lower PPG signal quality and SpO2 over-reading on darker skin, as reported for real pulse oximeters). This audit shows the method works and catches such effects. The sizes of the gaps say nothing about real patients until it is re-run on MIMIC/eICU and on the volunteer recordings.

Evaluation cohort: 450 new simulated patients (half skin type V-VI), 48 h each. Model and alert policy unchanged from training. 95% bootstrap intervals over patients (1000 resamples). A gap is flagged only when its interval excludes zero.

## Significant gaps

| Group | vs | Metric | Difference (95% CI) | Direction |
|---|---|---|---|---|
| V-VI (skin tone) | I-II | PPG rejected for poor quality | +10 pts (+10 pts to +11 pts) | worse |
| V-VI (skin tone) | I-II | AUROC | -0.04 (-0.07 to -0.01) | worse |
| V-VI (skin tone) | I-II | "I don't know" rate | +3 pts (+2 pts to +4 pts) | worse |
| III-IV (skin tone) | I-II | PPG rejected for poor quality | +2 pts (+1 pts to +2 pts) | worse |
| >75 (age) | 50-75 | Calibration error (ECE) | +0.01 (+0.00 to +0.02) | worse |
| V-VI (skin tone) | I-II | SpO2 bias (measured - true) | +1.31 (+1.27 to +1.35) | n/a |
| III-IV (skin tone) | I-II | SpO2 bias (measured - true) | +0.66 (+0.62 to +0.71) | n/a |
| >75 (age) | 50-75 | "I don't know" rate | -1 pts (-2 pts to -0 pts) | better |

## By skin tone (reference: I-II)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| I-II | 120 (32) | 100% (100%-100%) | 4.38 (3.33-5.67) | 0.25 (0.15-0.39) | 6% (6%-7%) | 0.925 (0.901-0.949) | 0.012 (0.008-0.017) | 1% (1%-1%) | 0.17 (0.14-0.21) |
| III-IV | 121 (41) | 100% (100%-100%) | 3.58 (2.92-4.42) | 0.23 (0.15-0.32) | 7% (6%-7%) | 0.884 (0.859-0.914) | 0.009 (0.006-0.015) | 3% (3%-3%) | 0.84 (0.81-0.87) |
| V-VI | 209 (67) | 100% (100%-100%) | 3.75 (3.17-4.29) | 0.14 (0.09-0.18) | 9% (9%-10%) | 0.885 (0.866-0.909) | 0.010 (0.005-0.015) | 12% (11%-12%) | 1.49 (1.46-1.51) |

## By age (reference: 50-75)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| <50 | 114 (37) | 100% (100%-100%) | 3.75 (2.92-4.38) | 0.25 (0.13-0.41) | 8% (7%-9%) | 0.894 (0.862-0.922) | 0.009 (0.006-0.015) | 6% (5%-7%) | 0.95 (0.84-1.05) |
| 50-75 | 255 (69) | 100% (100%-100%) | 4.00 (3.33-4.42) | 0.18 (0.13-0.22) | 8% (8%-9%) | 0.905 (0.886-0.922) | 0.005 (0.005-0.009) | 7% (6%-7%) | 0.96 (0.89-1.03) |
| >75 | 81 (34) | 100% (100%-100%) | 3.79 (2.92-4.75) | 0.16 (0.07-0.29) | 7% (6%-8%) | 0.876 (0.839-0.913) | 0.018 (0.010-0.026) | 6% (5%-8%) | 0.98 (0.85-1.10) |

## By sex (reference: female)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| female | 199 (65) | 100% (100%-100%) | 3.75 (3.17-4.33) | 0.17 (0.12-0.23) | 8% (7%-8%) | 0.894 (0.875-0.916) | 0.009 (0.005-0.015) | 7% (6%-8%) | 0.94 (0.86-1.02) |
| male | 251 (75) | 100% (100%-100%) | 3.92 (3.25-4.62) | 0.21 (0.14-0.29) | 8% (7%-8%) | 0.895 (0.877-0.919) | 0.007 (0.006-0.010) | 6% (6%-7%) | 0.98 (0.91-1.05) |

## Does the optical sensor cause the skin-tone gap?

Same patients, PPG sensor removed from the model input:

| Skin tone | Detection (with PPG) | Detection (no PPG) | AUROC (with PPG) | AUROC (no PPG) | False alarms/day (with) | (no PPG) |
|---|---|---|---|---|---|---|
| I-II | 100% (100%-100%) | 97% (89%-100%) | 0.925 (0.901-0.949) | 0.923 (0.902-0.948) | 0.25 (0.15-0.39) | 0.31 (0.19-0.47) |
| III-IV | 100% (100%-100%) | 100% (100%-100%) | 0.884 (0.859-0.914) | 0.896 (0.871-0.921) | 0.23 (0.15-0.32) | 0.21 (0.15-0.27) |
| V-VI | 100% (100%-100%) | 99% (95%-100%) | 0.885 (0.866-0.909) | 0.880 (0.861-0.902) | 0.14 (0.09-0.18) | 0.19 (0.14-0.24) |

Significant skin-tone gaps without PPG: PPG rejected for poor quality (V-VI), AUROC (V-VI), PPG rejected for poor quality (III-IV), "I don't know" rate (V-VI), SpO2 bias (measured - true) (V-VI), SpO2 bias (measured - true) (III-IV), False alarms per patient-day (V-VI).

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
| I-II | 100% (100%-100%) | 97% (89%-100%) | 91% (79%-100%) | 0.925 (0.901-0.949) | 0.923 (0.902-0.948) | 0.924 (0.899-0.953) | 0.05 (0.02-0.09) |
| III-IV | 100% (100%-100%) | 100% (100%-100%) | 93% (84%-100%) | 0.884 (0.859-0.914) | 0.896 (0.871-0.921) | 0.888 (0.865-0.918) | 0.03 (0.01-0.05) |
| V-VI | 100% (100%-100%) | 99% (95%-100%) | 91% (84%-97%) | 0.885 (0.866-0.909) | 0.880 (0.861-0.902) | 0.872 (0.853-0.898) | 0.06 (0.03-0.09) |

Significant skin-tone gaps with camera heart rate only: AUROC (V-VI), "I don't know" rate (V-VI).

## What to do with this

- Report these tables in the proposal as a core result, not an appendix.
- Re-run `python run_fairness.py` after MIMIC/eICU training; for real data, replace Fitzpatrick type with recorded race/ethnicity and, where available, measured skin tone.
- In the volunteer study, compare patch SpO2 with a reference by skin type (the SpO2 bias column).
- Options if a gap is real: weight PPG by its measured quality, lean more on ECG/temperature for affected patients, calibrate per group, or collect more data from under-represented groups. Re-audit after any change.
