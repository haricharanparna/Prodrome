# Version 2: cross-validation and validation results

**These are not final results. The final test has not been opened.** Written on 24 December 2026 from results.json. The plan is
[VERSION2_PLAN.md](../../docs/plans/VERSION2_PLAN.md). "Prodrome" here is a simple model on real past ICU patients, not the network in the app.

Training: 16890 patients, 647 with sepsis. Validation: 6175 patients, 230 with sepsis. "Caught" is an ALERT in the 12 hours before sepsis. Intervals are 95%.

## Which version: version 1 stays

| Test, on the training patients | Result | Passed |
|---|---|---|
| AUROC at least 0.01 higher | +0.001 (-0.009 to +0.012) | no |
| Higher in 4 of 5 folds, with the interval above 0 | 4 of 5, interval includes 0 | no |
| Catches more on average | +2.6, +1.5, +2.5 points at the three workloads | yes |
| Never more than 2 points fewer | yes | yes |

On the validation patients version 2's AUROC was -0.013 (-0.029 to 0.005) different from version 1's, and it caught -1.7 (-5.4 to +1.9) points on average. By the plan's limits it was worse there.
Version 1's own design was chosen earlier on these validation patients, so they flatter version 1.

## Training patients, each scored by a model that never saw them

**A and B** (647 sepsis patients)

| | Version 1 | Version 2 | NEWS2, tuned the same way |
|---|---|---|---|
| AUROC | 0.689 (0.672 to 0.705) | 0.690 (0.673 to 0.706) | 0.661 (0.643 to 0.677) |
| AUPRC | 0.015 (0.013 to 0.017) | 0.016 (0.014 to 0.018) | 0.012 (0.011 to 0.013) |
| Caught, set for 0.5 calls | 47% (43 to 50) | 49% (45 to 53) | 43% (39 to 47) |
| Calls per patient per day; typical warning | 0.49; 7 h | 0.51; 7 h | 0.49; 7 h |
| Caught, set for 1.0 calls | 66% (63 to 70) | 68% (64 to 71) | 64% (60 to 67) |
| Calls per patient per day; typical warning | 0.95; 7 h | 0.92; 7 h | 0.97; 7 h |
| Caught, set for NEWS2's workload | 85% (82 to 88) | 87% (85 to 90) | 83% (81 to 86) |
| Calls per patient per day; typical warning | 1.76; 7 h | 1.77; 7 h | 1.74; 8 h |

NEWS2 used the usual way (5 or more): caught 74% (71 to 78) with 1.78 calls, typical warning 9 h.

**A** (453 sepsis patients)

| | Version 1 | Version 2 | NEWS2, tuned the same way |
|---|---|---|---|
| AUROC | 0.676 (0.655 to 0.696) | 0.672 (0.651 to 0.692) | 0.649 (0.629 to 0.668) |
| AUPRC | 0.016 (0.014 to 0.019) | 0.016 (0.014 to 0.019) | 0.013 (0.011 to 0.015) |
| Caught, set for 0.5 calls | 48% (43 to 52) | 49% (44 to 54) | 46% (42 to 51) |
| Calls per patient per day; typical warning | 0.56; 7 h | 0.60; 7 h | 0.61; 7 h |
| Caught, set for 1.0 calls | 69% (65 to 73) | 68% (64 to 72) | 68% (63 to 72) |
| Calls per patient per day; typical warning | 1.06; 7 h | 1.04; 7 h | 1.13; 7 h |
| Caught, set for NEWS2's workload | 86% (83 to 89) | 87% (84 to 90) | 86% (82 to 89) |
| Calls per patient per day; typical warning | 1.89; 7 h | 1.87; 7 h | 1.90; 7 h |

NEWS2 used the usual way (5 or more): caught 79% (76 to 83) with 2.14 calls, typical warning 9 h.

**B** (194 sepsis patients)

| | Version 1 | Version 2 | NEWS2, tuned the same way |
|---|---|---|---|
| AUROC | 0.697 (0.665 to 0.728) | 0.712 (0.682 to 0.742) | 0.646 (0.613 to 0.678) |
| AUPRC | 0.012 (0.009 to 0.016) | 0.016 (0.012 to 0.021) | 0.011 (0.008 to 0.016) |
| Caught, set for 0.5 calls | 44% (37 to 51) | 49% (43 to 56) | 36% (30 to 43) |
| Calls per patient per day; typical warning | 0.39; 7 h | 0.40; 6 h | 0.33; 7 h |
| Caught, set for 1.0 calls | 60% (53 to 67) | 68% (62 to 74) | 55% (48 to 62) |
| Calls per patient per day; typical warning | 0.80; 6 h | 0.77; 7 h | 0.74; 8 h |
| Caught, set for NEWS2's workload | 82% (77 to 88) | 88% (83 to 92) | 78% (72 to 84) |
| Calls per patient per day; typical warning | 1.59; 7 h | 1.64; 7 h | 1.52; 8 h |

NEWS2 used the usual way (5 or more): caught 63% (56 to 70) with 1.29 calls, typical warning 9 h.

## Validation patients

**A and B** (230 sepsis patients)

| | Version 1 | Version 2 | NEWS2, tuned the same way |
|---|---|---|---|
| AUROC | 0.734 (0.706 to 0.761) | 0.721 (0.694 to 0.749) | 0.685 (0.655 to 0.714) |
| AUPRC | 0.018 (0.014 to 0.022) | 0.019 (0.015 to 0.025) | 0.013 (0.011 to 0.016) |
| Caught, set for 0.5 calls | 50% (44 to 57) | 57% (51 to 64) | 50% (44 to 57) |
| Calls per patient per day; typical warning | 0.47; 6 h | 0.63; 6 h | 0.48; 7 h |
| Caught, set for 1.0 calls | 74% (69 to 80) | 72% (66 to 78) | 67% (61 to 73) |
| Calls per patient per day; typical warning | 0.95; 5 h | 0.99; 6 h | 0.96; 7 h |
| Caught, set for NEWS2's workload | 92% (88 to 95) | 82% (77 to 87) | 85% (81 to 90) |
| Calls per patient per day; typical warning | 1.74; 6 h | 1.70; 7 h | 1.76; 7 h |

NEWS2 used the usual way (5 or more): caught 74% (69 to 80) with 1.76 calls, typical warning 9 h.

**A** (150 sepsis patients)

| | Version 1 | Version 2 | NEWS2, tuned the same way |
|---|---|---|---|
| AUROC | 0.705 (0.671 to 0.738) | 0.701 (0.666 to 0.738) | 0.650 (0.612 to 0.688) |
| AUPRC | 0.020 (0.015 to 0.027) | 0.023 (0.018 to 0.032) | 0.014 (0.011 to 0.018) |
| Caught, set for 0.5 calls | 53% (45 to 61) | 59% (51 to 66) | 50% (42 to 58) |
| Calls per patient per day; typical warning | 0.55; 6 h | 0.75; 6 h | 0.63; 6 h |
| Caught, set for 1.0 calls | 73% (66 to 81) | 72% (65 to 79) | 72% (65 to 79) |
| Calls per patient per day; typical warning | 1.07; 5 h | 1.13; 6 h | 1.17; 7 h |
| Caught, set for NEWS2's workload | 92% (88 to 96) | 85% (79 to 90) | 87% (82 to 92) |
| Calls per patient per day; typical warning | 1.89; 6 h | 1.83; 7 h | 1.92; 7 h |

NEWS2 used the usual way (5 or more): caught 79% (73 to 85) with 2.20 calls, typical warning 10 h.

**B** (80 sepsis patients)

| | Version 1 | Version 2 | NEWS2, tuned the same way |
|---|---|---|---|
| AUROC | 0.771 (0.726 to 0.815) | 0.744 (0.700 to 0.789) | 0.715 (0.669 to 0.761) |
| AUPRC | 0.015 (0.010 to 0.021) | 0.014 (0.010 to 0.020) | 0.012 (0.009 to 0.018) |
| Caught, set for 0.5 calls | 46% (36 to 57) | 55% (44 to 67) | 50% (39 to 61) |
| Calls per patient per day; typical warning | 0.38; 6 h | 0.49; 6 h | 0.33; 7 h |
| Caught, set for 1.0 calls | 76% (66 to 85) | 71% (62 to 81) | 59% (48 to 69) |
| Calls per patient per day; typical warning | 0.81; 5 h | 0.84; 7 h | 0.75; 7 h |
| Caught, set for NEWS2's workload | 91% (85 to 97) | 78% (69 to 86) | 81% (72 to 90) |
| Calls per patient per day; typical warning | 1.59; 7 h | 1.57; 7 h | 1.59; 7 h |

NEWS2 used the usual way (5 or more): caught 66% (56 to 76) with 1.30 calls, typical warning 9 h.

**Differences in patients caught, validation, A and B, in percentage points**

| | At 0.5 | At 1.0 | At NEWS2's workload |
|---|---|---|---|
| Version 1 minus NEWS2 tuned | +0.4 (-7.4 to +8.3) | +7.0 (+0.0 to +14.5) | +6.5 (+0.8 to +12.1) |
| Version 2 minus NEWS2 tuned | +7.4 (-0.4 to +14.8) | +4.3 (-3.5 to +12.3) | -3.0 (-9.2 to +3.4) |
| Version 2 minus Version 1 | +7.0 (+1.7 to +12.3) | -2.6 (-8.0 to +2.9) | -9.6 (-14.8 to -4.5) |
| Version 1 minus NEWS2 at 5 or more | | | +17.4 (+11.3 to +23.6) |

The settings were fixed on training patients, so the calls on validation patients are not exactly equal. Read each difference together with the calls.

## A hospital it has never seen (validation patients)

**Trained on A, tested on B**

| | Version 1 | Version 2 | NEWS2, tuned the same way |
|---|---|---|---|
| AUROC | 0.731 (0.690 to 0.772) | 0.720 (0.672 to 0.768) | 0.715 (0.669 to 0.761) |
| AUPRC | 0.011 (0.008 to 0.015) | 0.014 (0.010 to 0.021) | 0.012 (0.009 to 0.018) |
| Caught, set for 0.5 calls | 41% (31 to 52) | 54% (43 to 65) | 44% (33 to 55) |
| Calls per patient per day; typical warning | 0.39; 4 h | 0.38; 5 h | 0.25; 6 h |
| Caught, set for 1.0 calls | 62% (52 to 73) | 70% (59 to 80) | 56% (45 to 67) |
| Calls per patient per day; typical warning | 0.74; 6 h | 0.81; 7 h | 0.52; 7 h |
| Caught, set for NEWS2's workload | 92% (86 to 98) | 91% (85 to 97) | 84% (75 to 91) |
| Calls per patient per day; typical warning | 1.97; 7 h | 1.98; 8 h | 1.35; 7 h |

NEWS2 used the usual way (5 or more): caught 66% (56 to 76) with 1.30 calls, typical warning 9 h.

**Trained on B, tested on A**

| | Version 1 | Version 2 | NEWS2, tuned the same way |
|---|---|---|---|
| AUROC | 0.666 (0.628 to 0.703) | 0.655 (0.619 to 0.692) | 0.650 (0.612 to 0.688) |
| AUPRC | 0.017 (0.013 to 0.022) | 0.017 (0.014 to 0.024) | 0.014 (0.011 to 0.018) |
| Caught, set for 0.5 calls | 49% (41 to 57) | 52% (44 to 60) | 61% (54 to 69) |
| Calls per patient per day; typical warning | 0.52; 5 h | 0.66; 6 h | 0.89; 7 h |
| Caught, set for 1.0 calls | 70% (62 to 77) | 71% (64 to 78) | 76% (69 to 82) |
| Calls per patient per day; typical warning | 1.05; 6 h | 1.29; 6 h | 1.35; 7 h |
| Caught, set for NEWS2's workload | 78% (71 to 85) | 71% (64 to 78) | 79% (72 to 86) |
| Calls per patient per day; typical warning | 1.43; 7 h | 1.49; 7 h | 1.56; 7 h |

NEWS2 used the usual way (5 or more): caught 79% (73 to 85) with 2.20 calls, typical warning 10 h.

## What failed or didn't help

- **Version 2** failed two of its four tests.
- **REVIEW stays off.** Within 0.5 calls: no REVIEW caught 47% (43 to 50); REVIEW without a blood pressure 23% (20 to 26); REVIEW with one 23% (20 to 26); the same number of pressures asked at random 21%. A pressure existed for 93% of REVIEWs. 38% of sepsis patients had a systolic of 100 or below in the 6 hours before.
- **Age and sex** didn't help. The amount each vital sign varies and the combinations each helped alone, but all together scored less than the changes over 3, 6 and 12 hours alone, so only the changes were used.
- **Logistic regression and the average** scored lower than gradient boosting.
- **Shuffled labels.** The three planned runs gave an AUROC of 0.467, 0.446 and 0.495, so the plan's check (0.45 to 0.55) **failed**. Investigated afterwards: 57 more shuffles averaged 0.478, and 3 of them were also outside. A leak of the answers would push it above 0.5. The cause found: only 0.65% of patient-hours are labelled, and a model trained on such rare random labels gives unusual vital signs slightly lower scores, which are the ones sepsis patients have. With random labels made half and half, the same test gave 0.499. The check is still reported as failed.

## Other checks

- **Luck:** at the 0.5 setting, version 1 caught 47%, and also alerted in the same hours of 24% of patients without sepsis (version 2: 48% and 22%; NEWS2: 43% and 27%).
- **No recent reading** would cover 6.3% of patient-hours for version 1, 6.6% for version 2 and 6.0% for NEWS2.
- **Explanations** passed for version 2: in 98% of ALERT hours the named readings lowered the risk more than the others. Version 1, which was chosen, was checked afterwards and passed too: see [after.md](after.md).
- **Records cut short:** none of 327 patient-hours changed.
- **Version 1 may lean on ICU habits.** Its inputs include whether each reading was just taken. In a hospital that partly shows how worried staff are, and our sensors can't provide it the same way.
