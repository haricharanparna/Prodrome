# Version 3 plan

Written on 25 December 2026, **before any version 3 model was trained**. The patient split, data rules and lock in
[PHASE3_PLAN.md](PHASE3_PLAN.md) and [DATA_RULES.md](DATA_RULES.md) stay the same. **The final test stays locked.**

**What we already knew:** all results of versions 1 and 2, including on the validation patients. Those patients have been looked at
several times, so a validation result here is weaker evidence than the locked final test would be.

## 1. Why

Version 1 reads four vital signs. NEWS2 also gets blood pressure and oxygen support. A hospital has blood pressure and blood tests on file,
so version 3 may use them. It is for patients with a hospital record. **It isn't for our sensor kit**, which can't take a blood test.

## 2. Inputs

| Set | Readings |
|---|---|
| P | heart rate, breathing, oxygen, temperature, systolic, mean and diastolic pressure, age |
| L | P, plus white cells, platelets, creatinine, urea, bilirubin, lactate, glucose, bicarbonate, pH, CO2, haemoglobin, potassium, inspired oxygen |

- **Vital signs:** latest value (up to 8 hours old), change from 3, 6 and 12 hours earlier, and the lowest, highest and mean of 12 hours.
  Also heart rate divided by systolic pressure, and heart rate divided by oxygen.
- **Blood tests:** latest value (up to 24 hours old) and change from the one before.
- **Missing readings get the usual value** (the training patients' median) and no flag, so the model isn't told that a test was ordered.
  A value exactly at the median can still hint at it.
- **Never used:** time in the ICU, time before the ICU, the hospital or the unit. They predict sepsis without saying anything about the patient.
- **Report only, set M:** L with missing values left visible. It shows how much comes from which tests staff ordered. It can't be chosen.

## 3. Training and choosing

- Gradient boosting with version 1's settings. Every patient-hour before sepsis and a random third of the others (weighted 3). Seeds 0 and 1 in
  cross-validation, 0 to 4 for the final model.
- The same 5 folds of training patients as before. Version 1 is trained again in the same folds, with the same seeds and all its rows.
- Calibration and alert settings for a fold come from the other four, with the options of [VERSION2_PLAN.md](VERSION2_PLAN.md), section 3.

**L is compared with version 1 first, then P if L fails.** A set replaces version 1 only if, on the training folds:
1. its AUROC is at least 0.01 higher, higher in at least 4 of 5 folds, and the 95% interval is above 0;
2. at 0.5 calls a day it catches more beyond luck than version 1;
3. at none of the three workloads does it catch over 2 points fewer beyond luck.

**Then validation, once, for the chosen set only.** It is dropped if its AUROC there is lower than version 1's.

## 4. Always reported

- AUROC, sepsis patients caught, the luck check and calls per day, beside version 1, NEWS2 tuned and NEWS2 at 5 or more.
- The same by age group and sex.
- What gets worse, and set M.

## 5. Checks for mistakes

- NEWS2 at 5 or more must give the published result (74% caught, 1.78 calls on training patients).
- Changing later hours of a record must not change earlier inputs.
- An AUROC above 0.85 is investigated before it is reported.

Low blood pressure, creatinine, bilirubin, platelets and lactate are part of how sepsis is defined, or close to it. Using them before onset is fair, but part of
any gain is seeing the definition being met early.

## Changes
- **25 December 2026, while the models were still training: the check on the AI's reasons.** Only the ranking scores (AUROC) of the first two folds of set L had been
  seen. It changes no choice. The rule is section 6 of [VERSION2_PLAN.md](VERSION2_PLAN.md): each ALERT names the 2 or 3 readings that raised the risk most,
  found by putting the usual value in place of each reading. Here a reading is one of the 4 vital signs, blood pressure (all three numbers together) or one of the 13
  blood tests. Age is never named. In up to 4,000 ALERT hours of the training patients, replacing the named readings together must lower the risk more than replacing
  all the others together, in at least 90% of hours. If not, the app doesn't show reasons for version 3.
- **25 December 2026, after the training-fold choice, the reasons check and the validation results were seen: a second rule for the AI's reasons.** The first check **failed**:
  the 2 or 3 named readings carried more of the risk than all the others together in 86% of 4,000 ALERT hours, under the 90% limit. With 18 readings instead of 4, two or three
  are often too few. **New rule:** name up to 4 readings: the top two, and the next two if each has at least a third of the top one's effect. It was picked on training patients, where
  other limits were tried too (3 to 6 names). **Test, once:** the same comparison with the same 90% limit, on every ALERT hour of the validation patients, whose reasons nobody
  had looked at. If it fails, no reasons are shown. It changes no status, setting or result.
- **25 December 2026, after the validation results of set L were seen: set S, "sensible directions".** Trying the sliders in the app showed that raising lactate could *lower* the
  risk of set L. No clinician would accept that. **Set S** is set L with the same inputs, rows, seeds and settings, but the trees may only move one way for readings whose
  direction is well known. Fixed before training: more risk with a **higher** heart rate, breathing rate, heart rate divided by pressure or by oxygen, lactate, creatinine, urea, bilirubin and
  inspired oxygen; more risk with **lower** oxygen, blood pressure, platelets, bicarbonate and pH. Each covers the value and its changes. No direction for temperature, white cells, glucose,
  CO2, haemoglobin, potassium and age, where both ends can be bad or it isn't clear.
  **Rule:** S replaces L if on the training folds its AUROC is at most 0.005 lower and at none of the three workloads it catches over 2 points fewer beyond luck. The aim is a model
  that behaves, not a higher score. **Then validation, once for S,** and it is dropped if its AUROC is lower than version 1's. The validation patients have now been used once more, which makes that
  result weaker evidence. L's results stay in the report. The second reasons rule is tested again for S on the validation ALERT hours, with the same 90% limit.
- **25 December 2026, later: set S failed, and one last try, set T.** S scored 0.717, 0.741, 0.729, 0.724 and 0.715 in the five training folds, about 0.02 lower than L, over the limit of 0.005. So S
  is dropped. It was never run on validation patients. **Set T** gives directions to the blood tests and inspired oxygen only, because those were the ones seen to misbehave, and
  leaves the vital signs free. Same rule and same limits as S. **This is the last try.** If T fails, L stays, and the app says that a worse blood test can lower its risk.
- **25 December 2026, last entry: set T failed too.** Its AUROC was 0.010 lower than L's (95% interval 0.002 to 0.018 lower), over the limit. **Set L stays.** Neither S nor T was run on
  validation patients, so those were used once, for L. The app says next to the sliders that a worse blood test can lower the risk. The numbers are in `results/v3_validation/ways.json`.
