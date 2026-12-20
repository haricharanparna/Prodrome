# Prodrome fairness audit

> **Simulated data.** The simulator was built with known skin-tone effects on the optical sensor (lower PPG signal quality and SpO2 over-reading on darker skin, as reported for real pulse oximeters). This audit shows the method works and catches such effects. The sizes of the gaps say nothing about real patients until it is re-run on MIMIC/eICU and on the volunteer recordings.

Evaluation cohort: 450 new simulated patients (half skin type V-VI), 48 h each. Model and alert policy unchanged from training. 95% bootstrap intervals over patients (1000 resamples). A gap is flagged only when its interval excludes zero.

## Significant gaps

| Group | vs | Metric | Difference (95% CI) | Direction |
|---|---|---|---|---|
| V-VI (skin tone) | I-II | PPG rejected for poor quality | +10 pts (+10 pts to +11 pts) | worse |
| III-IV (skin tone) | I-II | PPG rejected for poor quality | +2 pts (+1 pts to +2 pts) | worse |
| >75 (age) | 50-75 | Calibration error (ECE) | +0.01 (+0.00 to +0.02) | worse |
| V-VI (skin tone) | I-II | "I don't know" rate | +1 pts (+0 pts to +2 pts) | worse |
| V-VI (skin tone) | I-II | SpO2 bias (measured - true) | +1.31 (+1.27 to +1.35) | n/a |
| III-IV (skin tone) | I-II | SpO2 bias (measured - true) | +0.66 (+0.62 to +0.71) | n/a |

## By skin tone (reference: I-II)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| I-II | 120 (32) | 97% (90%-100%) | 4.42 (3.58-4.83) | 0.19 (0.10-0.32) | 5% (5%-5%) | 0.915 (0.892-0.941) | 0.007 (0.007-0.013) | 1% (1%-1%) | 0.17 (0.14-0.21) |
| III-IV | 121 (41) | 100% (100%-100%) | 3.92 (3.00-4.71) | 0.16 (0.10-0.23) | 5% (5%-6%) | 0.909 (0.887-0.931) | 0.011 (0.006-0.018) | 3% (3%-3%) | 0.84 (0.81-0.87) |
| V-VI | 209 (67) | 100% (100%-100%) | 4.00 (3.17-4.38) | 0.09 (0.06-0.13) | 6% (6%-7%) | 0.892 (0.873-0.914) | 0.010 (0.006-0.015) | 12% (11%-12%) | 1.49 (1.46-1.51) |

## By age (reference: 50-75)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| <50 | 114 (37) | 100% (100%-100%) | 4.08 (3.17-4.50) | 0.18 (0.08-0.32) | 5% (5%-6%) | 0.915 (0.894-0.935) | 0.009 (0.007-0.015) | 6% (5%-7%) | 0.95 (0.84-1.05) |
| 50-75 | 255 (69) | 99% (95%-100%) | 3.92 (3.50-4.42) | 0.13 (0.09-0.17) | 6% (5%-6%) | 0.898 (0.878-0.916) | 0.006 (0.005-0.010) | 7% (6%-7%) | 0.96 (0.89-1.03) |
| >75 | 81 (34) | 100% (100%-100%) | 3.96 (3.17-4.67) | 0.11 (0.04-0.19) | 6% (5%-6%) | 0.899 (0.867-0.932) | 0.020 (0.010-0.029) | 6% (5%-8%) | 0.98 (0.85-1.10) |

## By sex (reference: female)

| Group | n (septic) | Septic patients detected | Median hours of warning | False alarms per patient-day | "I don't know" rate | AUROC | Calibration error (ECE) | PPG rejected for poor quality | SpO2 bias (measured - true) |
|---|---|---|---|---|---|---|---|---|---|
| female | 199 (65) | 100% (100%-100%) | 3.92 (3.08-4.42) | 0.14 (0.09-0.19) | 5% (5%-6%) | 0.900 (0.886-0.918) | 0.011 (0.007-0.017) | 7% (6%-8%) | 0.94 (0.86-1.02) |
| male | 251 (75) | 99% (96%-100%) | 4.08 (3.67-4.75) | 0.14 (0.08-0.20) | 6% (5%-6%) | 0.904 (0.888-0.926) | 0.007 (0.006-0.011) | 6% (6%-7%) | 0.98 (0.91-1.05) |

## Does the optical sensor cause the skin-tone gap?

Same patients, PPG sensor removed from the model input:

| Skin tone | Detection (with PPG) | Detection (no PPG) | AUROC (with PPG) | AUROC (no PPG) | False alarms/day (with) | (no PPG) |
|---|---|---|---|---|---|---|
| I-II | 97% (90%-100%) | 97% (90%-100%) | 0.915 (0.892-0.941) | 0.918 (0.897-0.943) | 0.19 (0.10-0.32) | 0.22 (0.12-0.36) |
| III-IV | 100% (100%-100%) | 100% (100%-100%) | 0.909 (0.887-0.931) | 0.911 (0.892-0.931) | 0.16 (0.10-0.23) | 0.15 (0.10-0.21) |
| V-VI | 100% (100%-100%) | 99% (95%-100%) | 0.892 (0.873-0.914) | 0.895 (0.880-0.920) | 0.09 (0.06-0.13) | 0.14 (0.10-0.19) |

Significant skin-tone gaps without PPG: PPG rejected for poor quality (V-VI), PPG rejected for poor quality (III-IV), SpO2 bias (measured - true) (V-VI), SpO2 bias (measured - true) (III-IV).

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
| I-II | 97% (90%-100%) | 97% (90%-100%) | 100% (100%-100%) | 0.915 (0.892-0.941) | 0.918 (0.897-0.943) | 0.915 (0.892-0.941) | 0.08 (0.04-0.12) |
| III-IV | 100% (100%-100%) | 100% (100%-100%) | 98% (92%-100%) | 0.909 (0.887-0.931) | 0.911 (0.892-0.931) | 0.895 (0.871-0.919) | 0.08 (0.03-0.13) |
| V-VI | 100% (100%-100%) | 99% (95%-100%) | 97% (93%-100%) | 0.892 (0.873-0.914) | 0.895 (0.880-0.920) | 0.887 (0.869-0.912) | 0.05 (0.02-0.08) |

Significant skin-tone gaps with camera heart rate only: Calibration error (ECE) (III-IV).

## What to do with this

- Report these tables in the proposal as a core result, not an appendix.
- Re-run `python run_fairness.py` after MIMIC/eICU training; for real data, replace Fitzpatrick type with recorded race/ethnicity and, where available, measured skin tone.
- In the volunteer study, compare patch SpO2 with a reference by skin type (the SpO2 bias column).
- Options if a gap is real: weight PPG by its measured quality, lean more on ECG/temperature for affected patients, calibrate per group, or collect more data from under-represented groups. Re-audit after any change.
