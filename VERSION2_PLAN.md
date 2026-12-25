# Version 2 plan

**In force from 24 December 2026.** Pushed before any version 2 training. If something has to change later, it is written under "Changes" with the
reason, before the affected result is looked at.

**What we already knew:** version 1's validation results and the three extra results in `results_real_validation/`. The final test is still locked.
The patient split, the data rules and the lock in [PHASE3_PLAN.md](PHASE3_PLAN.md) and [DATA_RULES.md](DATA_RULES.md) stay the same.

## 1. Goal: fewer false alarms

**At most 0.5 calls per patient per day**, counting ALERTs and REVIEWs, on patients who never got sepsis. We also report 1.0 calls and NEWS2's
workload (NEWS2 at 5 or more). Version 1 at 0.5 calls caught 48% of sepsis patients (41 to 54) and NEWS2 44% (38 to 50), so **fewer calls will mean
fewer sepsis patients caught**.

## 2. Inputs and models

**Readings used:** heart rate, breathing, oxygen and temperature. These are what our sensors measure and the dataset records. Blood pressure is not an
input: it is what a REVIEW asks for.

**One input code** (`prodrome/inputs.py`) for training, past patients and live beds. It is given readings with their times and the time now, and looks
back 12 hours in one-hour steps, so hourly and 5-minute readings go through the same lines. A test proves all three give the same numbers. The live app
keeps its current model for now.

**Missing readings.** A reading counts for 2 hours (temperature 8). After that the model gets the usual value, with no flag, so it can't learn from
*whether* something was measured. Version 1 does get such flags, and can also tell roughly how long a patient has been in the ICU (up to 12 hours).
That may give version 1 an advantage our sensors can't provide.

| Group | What it adds |
|---|---|
| Base | the latest value of each of the four |
| Change | latest value minus the value 3, 6 and 12 hours earlier |
| Variation | standard deviation and range over the last 12 hours, with 3 or more readings |
| Combinations | heart rate and breathing rising together (3 and 6 hours), heart rate and breathing both high, breathing against oxygen, heart rate against temperature, NEWS2 points of the four added up and the largest of them |
| Person | age and sex |
| Time since the last reading | hours since each was last recorded |

- **One group at a time** is added to the base. A group is kept if its AUROC is higher in at least 4 of the 5 folds (3 of 4 inside the nested check)
  and the patient-level 95% interval for the gain is above 0. All kept groups are then used together, unless the best single group scores higher alone.
- **Time since the last reading is tested and reported, but never used.** In these records it shows when a nurse wrote something down. Our sensors
  read all the time, so they can't provide it in the same way.
- **Models:** gradient boosting (version 1's settings: 15 leaves, 300 trees), logistic regression (C = 0.1), and the average of their two calibrated
  scores. The one with the highest AUROC is used. A simpler one wins a tie within 0.002: logistic regression, then gradient boosting, then the average.
- Groups are tested with gradient boosting and 1 seed. The final models use 5 seeds.
- No personal baseline. It didn't help on hourly records and is untested on 5-minute readings. No more versions of it are tried.

## 3. Cross-validation

- **5 folds of the 16,890 training patients**, split by person (seed 0), separately per hospital and septic, late or never. Version 1 is trained again
  in the same folds with 5 seeds.
- **Version 2's own choices are checked fairly.** For each fold, groups and model are chosen again on the other four folds only, and the result scores
  the fifth. So version 2 is judged as a whole recipe, including its choices. The version used in the end is chosen on all five folds.
- Calibration and alert settings for a fold come from the other four folds. The same goes for version 1 and NEWS2.

### Alert settings tried (all combinations, for version 1, version 2 and NEWS2)

| Setting | Values |
|---|---|
| ALERT threshold | 30 values, from the top 40% to the top 0.05% of patient-hours (NEWS2: every whole number) |
| Hours in a row above it | 1, 2, 3 |
| Risk must be rising | no; yes: higher than 3 hours earlier |
| Quiet time after a call | 4, 8 or 12 hours |
| Quiet time ends early | if the patient gets worse: odds of sepsis at least 1.5 times those at the last call (NEWS2: 2 points higher), and at least 1 hour later |

**Chosen:** the most sepsis patients caught within the allowed calls. Ties go to the earlier warning, then to fewer calls. "Caught" is still an ALERT
in the 12 hours before onset.

## 4. REVIEW: a middle zone

| Zone | Status |
|---|---|
| Risk below L | OK |
| Risk from L up to H | REVIEW: take one blood pressure |
| Risk H or above | ALERT |

- H is the ALERT threshold. L is 1/4, 1/3, 1/2 or 2/3 of H. H and L are chosen together inside 0.5 calls. Hours in a row, rising risk and quiet time
  are the ones chosen without REVIEW, and apply to both zones.
- **Blood pressure rule, fixed:** systolic 100 or below moves the patient to ALERT. Above 100 moves them back to OK, and the quiet time starts. This is
  the published qSOFA cutoff. It isn't tuned.
- **Which reading:** systolic recorded in the hour of the REVIEW, or else the next hour. The ALERT counts from the hour of that reading.
- **No blood pressure:** it stays a REVIEW. That is work, and not sepsis caught.
- **Every REVIEW is one call.** If it becomes an ALERT, that is a second call.

**Compared, each within 0.5 calls:** (1) no REVIEW; (2) REVIEW without a blood pressure; (3) REVIEW with one; (4) the same ALERTs, plus as many blood
pressures as in (3) asked at random patient-hours of the same hospital (200 draws).

**REVIEW is on only if (3) catches more sepsis patients than (1), with a 95% interval above 0. Otherwise it is off**, and we say that saying "not sure"
didn't help. This is decided on the training folds.

**How low blood pressure helps unfairly.** It is part of the sepsis definition, so the rule partly checks the answer against itself. We report what (4)
catches, the result with only blood pressures taken more than 6 hours before onset, the share of sepsis patients with a systolic of 100 or below in the
6 hours before onset, and how often a blood pressure existed.

## 5. No calm OK without good readings

**"No recent reading" replaces OK**, for Prodrome and NEWS2 alike, when heart rate, breathing or oxygen is:
- **missing or late:** nothing from the last 2 hours;
- **impossible:** the newest value is outside heart rate 20 to 300, breathing 3 to 80, oxygen 50 to 100 (temperature 25 to 45). Such values are never used;
- **frozen:** the same heart rate 6 or more times in a row over at least an hour. Oxygen and breathing can really stay the same (100%, or a ventilator).

It never replaces an ALERT or a REVIEW, isn't counted as a call, and must not look calm. We report how many patient-hours it covers.

## 6. Explanations

Each ALERT names the 2 or 3 readings that raised the risk most. For each vital sign, all its readings are replaced by the usual value, and the drop in
risk is its share. Only drops are named. **Check:** in the ALERT hours of the training folds, replacing the named readings together must lower the risk
more than replacing the unnamed ones, in at least 90% of hours. If not, the explanations aren't shown. Age is never named as a reading.

## 7. Choosing version 1 or version 2

On the out-of-fold results of section 3. **Version 2 is chosen only if all four are true:**
1. its AUROC, averaged over the 5 folds, is at least 0.01 higher than version 1's;
2. it is higher in at least 4 of the 5 folds, and the patient-level 95% interval for the difference is above 0 (1,000 resamples);
3. sepsis patients caught, averaged over the three workloads (0.5 calls, 1.0 calls and NEWS2's), is higher than version 1's;
4. at none of the three is it more than 2 percentage points lower.

**Otherwise version 1 stays**, with alert settings from its own training folds.

**Then validation, once, only to confirm.** Both versions are scored with the settings chosen in training. If version 2 was chosen, it is dropped for
version 1 if on validation patients its AUROC is more than 0.01 lower, its average share caught is more than 3 points lower, or the 95% interval of
either difference is entirely below 0. Validation can't make version 2 win.

## 8. A hospital it has never seen
Train and make every choice on one hospital's training patients, then score the other hospital's validation patients. Both ways, for version 1, version 2
and NEWS2. This is reported and changes no choice. It is part of the one validation run.

## 9. Checks for mistakes
- Labels shuffled between rows must give an AUROC of 0.45 to 0.55.
- Cutting records short must not change any earlier input.
- No patient is in two folds, or in both training and validation.
- An AUROC above 0.80, or 20 points more sepsis patients caught than NEWS2, is investigated before it is reported.
- The luck check (alerts in the same hours of patients without sepsis) is reported beside detection.

## 9b. Report only: which sensors does the live bed need?

Run on the validation patients after the choice between version 1 and version 2 is fixed. **It changes no choice**, and it is not a second chance for
any version. The chosen version is scored three more times, each time as if a sensor had never been there:
1. no temperature;
2. no oxygen;
3. neither.

- **How:** those readings are erased from every record before the inputs are built, with the same input code. The model isn't trained again. The
  calibration and alert settings stay as chosen.
- **Reported beside the full version:** AUROC, and at each of the three workload settings, sepsis patients caught and calls per patient per day, with
  the differences and 95% intervals from the same resampled patients, for both hospitals together and each alone. Calls can change because the settings
  don't, so a change in sepsis patients caught is always read together with the change in calls.
- **"No recent reading"** is counted with the erased sensor treated as not fitted, not as broken.
- **What it can't show:** a model trained without that sensor might do better than this, and hourly ICU readings are not our sensors' readings.

## 9c. Report only: a model for the live bed

A live bed may have no oxygen or temperature reading, and the full model counts a missing reading as a usual one (oxygen 98%, temperature 37). So three more
models are trained for the live bed. **They change no choice and never enter the final test.** They run after section 9b, once version 1, version 2 and NEWS2 have
been compared.

| Live bed has | Model used |
|---|---|
| Heart rate and breathing | New model 1 |
| Heart rate, breathing and temperature | New model 2 |
| Heart rate, breathing and oxygen | New model 3 |
| All four | Version 2, as already trained |

Without a recent heart rate or breathing rate there is no model to use, and the bed says "No recent reading".

- **Version 2's inputs, not version 1's.** Version 1 was chosen for past patients, but its inputs include whether each reading was just taken. A nurse decides
  when to measure in a hospital, and our sensors measure all the time, so they can't match it. The reason is sensor fit, not performance.
- **Same recipe:** version 2's kept groups, kind of model, seeds and calibration. Nothing is chosen again except the alert settings.
- **How:** the readings that aren't there are erased from every training patient before the inputs are built, with the same input code. Inputs that no
  longer change are dropped, so no model learns from a stand-in value for a reading it doesn't have.
- **Alert settings:** chosen the same way as in section 3, on out-of-fold scores of the training patients, for the same three workloads. Settings tuned on
  simulated patients are never used.
- **Scored once on the validation patients,** beside version 2 with all four readings and NEWS2, which keeps all its readings: AUROC, AUPRC, sepsis patients caught,
  calls per patient per day and warning time, with 95% intervals, for both hospitals together and each alone. The figures are reported whatever they are.

**Rules for the live bed**
- **A missing reading never counts as normal:** not oxygen as 98%, and not temperature as 37. There is a model for every combination. The bed says "Oxygen
  not measured" or "Temperature not measured", and the words stay beside any OK.
- **Temperature:** a chest skin reading isn't used until a thermometer reading has corrected it. Until then it counts as not measured.
- **Typed readings:** staff can type an oxygen or temperature reading with the time it was taken. Oxygen counts for 2 hours and temperature for 8 (the
  same limits as in training), then they expire and the bed goes back to the model without them. Impossible values and times in the future are refused.
- **Changing model isn't getting worse.** A new model has its own threshold, so the change alone never ends an ALERT.
- **Label:** "Trained on ICU records. Not tested with our sensors."

## 10. The final test

Opened once, for the chosen version only, after the team says so. Every setting is fixed before it opens.

- **Main question, unchanged from the original plan:** does Prodrome catch more sepsis patients than NEWS2 at 5 or more, at NEWS2's workload? Hospitals A
  and B together, with the wording rules of PHASE3_PLAN.md (rule 3).
- **Extra 1:** the difference in AUROC.
- **Extra 2:** sepsis patients caught at 0.5 calls or fewer, both tuned with the same options.
- **Extra 3, always reported right beside the main result:** sepsis patients caught, version 1 against NEWS2 **tuned with the same options**, both at NEWS2's
  workload. On validation patients most of the gain over the usual NEWS2 came from tuning when alarms are raised, so the main result alone would credit
  the model with too much.

**The luck check is always reported beside every "sepsis patients caught" number,** the main result included: in the same table row and the same sentence.
For each method and setting it gives four things, each with a 95% interval: the share caught, the share of patients without sepsis who had an alert in the same
hours of their stay, the difference between the two ("beyond luck"), and the share of patients who got any alarm at all. A caught number never appears without
them. This is a description, not another comparison, and it changes no choice.

**What we will say with the main result, whichever way it comes out:** at NEWS2's workload, most of the gain comes from alarming on more patients, not from
better predictions. On validation patients, version 1 caught 92% (88 to 95) and NEWS2 at 5 or more caught 74% (69 to 80). But 92% of all patients got an alarm from
version 1, against 70% from NEWS2. Beyond luck, version 1 was not better: 15% (11 to 18) against 19% (14 to 25). If the final test shows something else, we
will give its numbers and say that it differs.

Nothing else is compared on the final test. Everything else is only described. With 530 sepsis patients, a true difference under about 7 points may be
missed, so **"no clear difference" is a likely answer** to the main question.

## Changes
- **24 December 2026, 11:35, while the first models were training:** section 9b added (score the chosen version without temperature, without oxygen, and
  without both). Asked for by the team. It is report-only. No comparison of version 1, version 2 or NEWS2 had been calculated. The only thing seen was
  that the first of the five inner checks kept the "change" group.
- **24 December 2026, 13:49, while models were still training:** section 9c added (two models for a live bed with fewer sensors). Asked for by the team. It
  is report-only. No comparison of version 1, version 2 or NEWS2 had been seen, and the sensor check of section 9b had not run. The only things seen were
  the groups and kind of model kept in the five inner checks.
- **24 December 2026, 13:53, while models were still training:** a third live bed model added to section 9c (heart rate, breathing and oxygen), so a missing
  temperature never counts as normal on a live bed either. Asked for by the team. It is report-only, with the same recipe and rules. No comparison had
  been calculated, and no live bed model had been trained on the real training patients.
- **24 December 2026, 15:57, after the cross-validation and validation results were seen and approved:** three changes asked for by the team.
  1. **Final test:** extra 3 added (version 1 against NEWS2 tuned the same way, at NEWS2's workload). The final test had not been opened.
  2. **Live bed models** (section 9c) use version 2's inputs, not version 1's. **What had been seen:** no live bed model had been trained or scored, and the
     sensor check of section 9b had given no result. The full results of versions 1 and 2 had been seen, and on validation patients version 2 was the weaker
     one. So the change isn't made to get better figures.
  3. **Added checks,** which change no choice between versions: the luck check at all three workloads for version 1, NEWS2 tuned and NEWS2 at 5 or more, on the
     training folds and validation patients, with the share of patients who get any alarm; and the explanation check of section 6 for version 1, with the
     same 90% limit. If version 1 fails it, the app doesn't show the AI's reasons for it.
- **24 December 2026, 16:00: the sensor check of section 9b is run on version 2, not version 1.** The run on version 1 stopped itself before giving any result: its
  own input code starts a record at the first reading, so erasing a sensor also removes patient-hours. The check is there to show which sensors a live bed
  needs, and live beds now use version 2.
- **The explanation check for version 1** puts the usual value in place of a vital sign's readings at the same times, as section 6 says, for the same reason.
- **24 December 2026, before the final test was opened: the luck check is reported beside every caught number,** the main result included, with a plain sentence that at
  NEWS2's workload most of the gain comes from alarming on more patients (section 10). Asked for by the team after the validation luck check was seen. No comparison,
  setting or model changed.
- **24 December 2026, after the validation results were seen: curves and fairness by age and sex, report only.** `prodrome/phase3/v2_curves.py` draws ROC, precision-recall and
  calibration for version 1 and NEWS2 on the same validation patients, and splits the results by age and sex. It trains nothing, changes no choice and adds no final-test comparison.
  Version 1 caught fewer older patients (39% at 80 or over, 63% under 50, with wide ranges).
