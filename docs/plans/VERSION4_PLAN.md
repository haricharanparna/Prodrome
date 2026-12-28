# Version 4 plan

Written on 25 December 2026, **before any version 4 model was trained**. The patient split, the data rules and the lock stay the same. **The final test stays locked.**

**What we already knew:** everything in the [version 3 report](../../results/v3_validation/report.md), including its validation results. The plan of version 3 called set T its last try at correcting the
fault with blood tests. This is a new version with new inputs, not another try with the old ones, but it comes from the same wish, so it is one more look at the same patients.

## Why

Version 3 can lower its risk when a blood test gets worse. Correcting that alone cost accuracy (AUROC 0.010 to 0.020 lower). Version 4 keeps the correction and gives the model more to work with.

## What may change

- **Directions:** always on for blood tests, as in set T. A worse blood test can never lower the risk. For the vital signs, both free and set directions may be tried.
- **More inputs, all from the past only:** other blood tests in the record, the worst value of each test in 48 hours, longer averages and spread of the vital signs, how far temperature and white
  cells are from usual, and simple counts of abnormal readings, such as NEWS2.
- **Training:** size and number of trees, share of hours without sepsis, and counting up to 12 hours before sepsis as positive while training. Scoring always uses the original 6 hours.
- **Still never used:** time in the ICU, time before the ICU, the hospital, the unit, and whether a test was ordered (missing gets the usual value, with no flag).

Every setting is tried on the training folds only, and **every one tried is listed in the report**. Picking the best of several makes its training score look slightly too good.

## Rule

Version 4 replaces version 3 only if, on the training folds, with two seeds:
1. its AUROC isn't lower than version 3's;
2. at none of the three workloads does it catch over 2 points fewer beyond luck.

**Then validation, once.** It is dropped if its AUROC there is over 0.01 lower than version 3's, or lower than version 1's. The reasons check (up to 4 names, 90% of ALERT hours) is run again on
the validation patients. This is the validation patients' fourth use, so the locked final test is the only strong evidence left.

## Changes
- **26 December 2026, after the first tries and before the two-seed test: the recipe.** Tried on the training folds, one seed each (AUROC; version 3 has 0.746, set T of version 3 has 0.735):

  | | Directions | Leaves | Trees | Positive hours | Share kept | Inputs | AUROC |
  |---|---|---|---|---|---|---|---|
  | A | blood tests | 15 | 300 | 6 | 0.33 | all | 0.731 |
  | B | all | 15 | 300 | 6 | 0.33 | all | 0.722 |
  | C | blood tests | 7 | 300 | 12 | 0.15 | all | 0.739 |
  | D | blood tests | 15 | 150 | 12 | 0.15 | all | 0.737 |
  | E | blood tests | 7 | 300 | 12 | 0.15 | version 3's | 0.737 |
  | F | blood tests | 7 | 200 | 6 | 0.15 | all | 0.740 |
  | G | blood tests | 4 | 400 | 12 | 0.15 | all | 0.738 |
  | H | **none** | 7 | 300 | 12 | 0.15 | all | 0.750 |

  Averages of several were also tried: C+F 0.746, C+E+F 0.749, C+E+F+T 0.750, C+F+T+G 0.749, C+D+E+F+G+T 0.749, C+E+G+T 0.748, C+H 0.750.
  **Chosen: the plain average of C, E and F.** H is a little better alone, but it has no directions, so it could have the same fault. Each of the five voting models in the app is one C, one E and one F.
- **26 December 2026, results.** Both conditions passed on the training folds, and version 4 was kept after its one validation run. See the [report](../../results/v4_validation/report.md).
