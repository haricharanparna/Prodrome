# Version 4 at hospitals it has never seen: the plan

Written on 26 December 2026, **before version 4 was run on any of this**. Every result is published, good or bad. **The final test stays locked**, and the validation patients aren't used again.

**What we already knew:** versions 1 and 2 were trained on one hospital and tried on the other ([report](../../results/v2_validation/report.md)), and were about level with NEWS2. An early
network scored 0.48 on the eICU demo, against 0.61 for NEWS2. Version 4 hasn't been tried in either way.

## Test 1: swap the hospitals
Train version 4's recipe on one hospital's training patients only. Then score the other hospital's training patients. Both ways.
- The recipe is unchanged (`v4.KINDS`), with 2 seeds. Missing values, calibration and alert settings come from the training hospital only, from out-of-fold scores (3 folds, 1 seed).
- **Weak point:** the recipe itself was picked on both hospitals' training patients. The model never sees the other hospital, but we had.
- Compared with NEWS2 tuned in the same way, NEWS2 at 5 or more, and version 4 trained with patients from both hospitals (its out-of-fold scores).

## Test 2: other US hospitals (the eICU demo)
The app's own version 4, frozen: same trees, usual values, calibration and alert setting. Nothing is fitted on eICU.
- Adults, one stay for each person (the first one that qualifies), and the same rules as our other data: at least 16 hours, no onset in the first 4 hours, 72 hours at most.
- Vital signs are averaged by hour and usable when the hour ends. Blood tests count from when they were filed. The onset comes from the original data (`DATA_RULES.md`, 4).
- NEWS2 is given the same information as in Challenge 2019, so without consciousness. NEWS2 with consciousness is shown too.
- **Weak points:** few sepsis patients, and a weaker sepsis label (the first antibiotic counts as suspected infection). We have looked at these patients with older models. A poor result can come
  from the model or the label, and this test can't tell which.

## What we will say
- **Main number:** AUROC of version 4 minus NEWS2, with a 95% range from resampled patients. Also: caught beyond luck at the 0.5 setting, with the calls each really made.
- **"Works at a new hospital"** only if the whole range is above zero in **both** directions of test 1 **and** in test 2.
- **"Better than NEWS2 at a hospital it didn't learn from"** for each test whose own range is above zero, naming that test.
- Otherwise: "not clear", or "worse" if the whole range is below zero.
- These results don't change version 4, its settings or the app's alerts.

## Changes
- **26 December 2026, after the first eICU result, before the second.** The first run found no clear difference: AUROC 0.534 for version 4 and 0.553 for NEWS2. It had a temperature in only 7% of hours,
  because our loader reads the monitors and most eICU hospitals write temperature in the nurses' notes. **One correction:** add those temperatures (usable once written down) for both version 4 and
  NEWS2, and run once more. Nothing else changes. The first result stays in the report and stays the main one, because this was decided after seeing it.
- **26 December 2026, after both swaps, before test 3.** In both swaps version 4 ranked patients better than NEWS2 (AUROC +0.065 and +0.024). Its **alert settings did not carry over**: caught beyond
  luck was not clearly different at the 0.5 setting, and learned from B and tested on A it was clearly **worse** at the 1.0 setting (12 points). We also tried a logistic regression beside the trees
  on the training folds (0.700 alone, 0.748 averaged with version 4's 0.749) and dropped it.

  **Test 3: a set-up period.** A random third of the new hospital's training patients is the set-up group. Every number comes from the other two thirds. Three ways:
  1. **As it comes:** nothing local, as in test 1.
  2. **Set up:** the same trees. Calibration and alert settings are chosen again on the set-up group.
  3. **Taught:** the trees are trained again with the set-up group added. Settings come from scores of set-up patients the trees didn't learn from (3 folds, 1 seed).

  NEWS2's alert setting is chosen on the same set-up group. **Main number:** caught beyond luck minus NEWS2's, at 0.5 and 1.0, for ways 2 and 3. We say "after a set-up period it catches more than
  NEWS2" only for a way whose range is above zero in both directions at the same setting. This idea came from seeing test 1 on the same patients, so it is weaker evidence than a test planned from the start.

- **26 December 2026, results.** All tests are finished: [report](../../results/outside_hospitals/report.md).
