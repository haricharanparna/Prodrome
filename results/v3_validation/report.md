# Version 3: validation results

25 December 2026. **Not final results.** The locked final test hasn't been opened. Plan, written before training, with every later change: [VERSION3_PLAN.md](../../docs/plans/VERSION3_PLAN.md).

**In short:** adding blood pressure and blood tests made the AI better at ranking patients, and it catches more sepsis with fewer alarms. The gain over version 1 is clear on the training
folds but not certain on the validation patients. It has one known fault: a worse blood test can lower its risk.

- **Model:** gradient boosting, five models averaged. **Patients:** 16,890 for training (647 with sepsis), 6,175 for validation (230 with sepsis), all from PhysioNet Challenge 2019.
- **It needs a hospital record.** Our sensor kit can't take a blood test.

## Ranking (AUROC: 0.5 is guessing, 1 is perfect)

| | Training folds | Validation |
|---|---|---|
| **Version 3** | 0.746 (0.728 to 0.763) | **0.759** (0.732 to 0.786) |
| Version 1 | 0.687 (0.670 to 0.704) | 0.734 (0.706 to 0.761) |
| NEWS2 | 0.661 (0.643 to 0.677) | 0.685 (0.655 to 0.714) |
| Version 3 minus version 1 | 0.058 (0.042 to 0.075) | 0.025 (-0.003 to 0.052) |
| Version 3 minus NEWS2 | 0.085 (0.067 to 0.101) | 0.074 (0.044 to 0.108) |

## Alerts, validation patients

"Beyond luck" is the share caught minus the share of patients without sepsis flagged in the same hours.

| | Calls per day | Caught | Beyond luck | Patients with any alarm |
|---|---|---|---|---|
| Version 3, the Ward's setting | 0.47 | 57% | 29% (23 to 36) | 32% |
| Version 1, same setting | 0.47 | 50% | 28% (22 to 35) | 38% |
| Version 3, about one call a day | 0.94 | 78% | 31% (26 to 36) | 58% |
| Version 1, about one call a day | 0.95 | 74% | 26% (21 to 32) | 67% |
| Version 3, set for NEWS2's workload | 1.48 | 90% | 23% (19 to 27) | 75% |
| Version 1, set for NEWS2's workload | 1.74 | 92% | 15% (11 to 18) | 92% |
| **NEWS2 at 5 or more** | 1.76 | 74% | 19% (14 to 25) | 70% |

- At about one call a day, version 3 beat NEWS2 at 5 or more beyond luck by 12 points (5 to 18), with about half its calls.
- At NEWS2's workload the lead was 4 points (-2 to 10), so it isn't certain.
- At the Ward's setting, version 3 was only 1 point ahead of version 1 (-7 to 9).

## By age and sex, at the Ward's setting

| Group | With sepsis | Version 3 caught | Version 1 caught |
|---|---|---|---|
| Under 50 | 59 | 58% | 63% |
| 50 to 64 | 71 | 58% | 49% |
| 65 to 79 | 72 | 51% | 46% |
| 80 or over | 28 | 64% | 39% |
| Women | 90 | 53% | 50% |
| Men | 140 | 59% | 51% |

The groups are small. These records don't hold skin tone or race, so fairness for them is unknown.

## What got worse, and what failed

- **Hospital B:** AUROC 0.752, against 0.771 for version 1 (difference -0.019, -0.062 to 0.024). It has never been tested at a hospital it didn't train on.
- **Under 50:** 58% caught, against 63%.
- **Without blood tests it isn't clearly better** than version 1 (0.010 higher, -0.005 to 0.024). Nearly all of the gain needs a laboratory.
- **Knowing which tests staff ordered** would score higher still (0.762 on training folds). We didn't use it, because it copies the staff's own suspicion.
- **It can react wrongly.** Raising lactate can lower the risk. Two corrected versions, sets S and T, scored 0.020 and 0.010 lower on the training folds. The limit, set beforehand, was 0.005, so they weren't used.
- **The first check on the AI's reasons failed** (86% of hours, limit 90%). A new rule, picked on training patients, passed on the validation patients (96% of 4,969 hours).

## Limits

- The validation patients had been looked at before, for versions 1 and 2. The locked final test is stronger evidence.
- Low blood pressure, creatinine, bilirubin, platelets and lactate are part of how sepsis is defined, or close to it. Part of the gain may be seeing the definition being met early.
- These are hourly intensive care records from two US hospitals. No clinician has reviewed the results.
