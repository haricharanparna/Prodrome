# Version 4: validation results

26 December 2026. **Not final results.** The locked final test hasn't been opened. Plan, written before training: [VERSION4_PLAN.md](../../docs/plans/VERSION4_PLAN.md).

**In short:** version 4 keeps version 3's gains, and a worse blood test can no longer lower its risk. On the validation patients it beat NEWS2 at NEWS2's own workload. Its lead over version 3 is
clear in the alerts there, but small and uncertain on the training folds, so part of it may be luck.

- **Model:** five models averaged, each made of three kinds of gradient-boosted trees. **Patients:** 16,890 for training (647 with sepsis), 6,175 for validation (230 with sepsis), all from PhysioNet Challenge 2019.
- **It needs a hospital record.** Our sensor kit can't take a blood test. Version 4 wasn't tested on vital signs alone.

## Ranking (AUROC: 0.5 is guessing, 1 is perfect)

| | Training folds | Validation |
|---|---|---|
| **Version 4** | 0.749 (0.732 to 0.765) | **0.765** (0.737 to 0.793) |
| Version 3 | 0.746 (0.728 to 0.763) | 0.759 (0.732 to 0.786) |
| Version 1 | 0.687 (0.670 to 0.704) | 0.734 (0.706 to 0.761) |
| NEWS2 | 0.661 (0.643 to 0.677) | 0.685 (0.655 to 0.714) |
| Version 4 minus version 3 | 0.004 (-0.005 to 0.013) | 0.006 (-0.009 to 0.020) |
| Version 4 minus version 1 | | 0.031 (0.005 to 0.056) |
| Version 4 minus NEWS2 | | 0.080 (0.049 to 0.112) |

## Alerts, validation patients

"Beyond luck" is the share caught minus the share of patients without sepsis flagged in the same hours.

| | Calls per day | Caught | Beyond luck | Patients with any alarm |
|---|---|---|---|---|
| Version 4, the Ward's setting | 0.48 | 63% | 38% (31 to 44) | 34% |
| Version 3, same setting | 0.47 | 57% | 29% (23 to 36) | 32% |
| Version 4, about one call a day | 0.96 | 82% | 33% (28 to 38) | 55% |
| Version 3, about one call a day | 0.94 | 78% | 31% (26 to 36) | 58% |
| Version 4, set for NEWS2's workload | 1.71 | 90% | 27% (23 to 31) | 67% |
| Version 3, set for NEWS2's workload | 1.48 | 90% | 23% (19 to 27) | 75% |
| **NEWS2 at 5 or more** | 1.76 | 74% | 19% (13 to 25) | 70% |

- **Against NEWS2 at 5 or more, beyond luck:** 8 points better at its workload (2 to 13), and 14 points better with about half its calls (7 to 21).
- **Against version 3, beyond luck:** 8 points better at the Ward's setting (3 to 14), 2 at about one call a day (-3 to 7), 4 at NEWS2's workload (1 to 7). On the training folds the three gains were
  3, 1 and 2 points, and none was certain.

## By age and sex, at the Ward's setting

| Group | With sepsis | Version 4 caught | Version 3 caught | Version 1 caught |
|---|---|---|---|---|
| Under 50 | 59 | 68% | 58% | 63% |
| 50 to 64 | 71 | 63% | 58% | 49% |
| 65 to 79 | 72 | 56% | 51% | 46% |
| 80 or over | 28 | 71% | 64% | 39% |
| Women | 90 | 61% | 53% | 50% |
| Men | 140 | 64% | 59% | 51% |

The groups are small. These records don't hold skin tone or race, so fairness for them is unknown.

## Checks

- **Blood tests:** built so that a worse result can never lower the risk. On 1,500 patient-hours and all 43 inputs with a set direction, the risk never fell. Glucose, white cells, potassium and
  a few others can be bad both ways, so they have no direction.
- **Reasons:** the readings named in an ALERT outweighed all the others in 99% of 5,062 ALERT hours (limit 90%).
- **Settings tried:** eight single models and seven averages, all listed in the plan. The best of many looks slightly too good on the training folds.

## What is still wrong

- **About one patient in three is missed** at the Ward's setting. One of the Ward's own six, Bed 1, gets no ALERT before sepsis.
- **Hospital A:** AUROC 0.740, against 0.751 for version 3. Hospital B rose from 0.752 to 0.779. It was later [tested at hospitals it didn't learn from](../outside_hospitals/report.md).
- **These validation patients have now been used four times.** The locked final test is the only strong evidence left.
- Low blood pressure, creatinine, bilirubin, platelets and lactate are part of how sepsis is defined, or close to it. Part of the gain may be seeing the definition being met early.
- These are hourly intensive care records from two US hospitals. No clinician has reviewed the results.
