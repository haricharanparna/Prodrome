# Version 2 plan

**DRAFT, not in force.** The model and inputs (section 2) wait for the team's "AI version 2" message. Nothing here has been trained or scored.
The plan is pushed, with that gap filled, before any training.

**Written after seeing version 1's validation results** (24 December 2026). The final test is still locked. The patient split, the data rules
and the lock in [PHASE3_PLAN.md](PHASE3_PLAN.md) stay the same.

## 1. Goal: fewer false alarms

**At most 0.5 calls per patient per day**, counting ALERTs and REVIEWs, on patients who never got sepsis. Version 1 made 1.64 calls and caught
80% of sepsis patients. At 0.5 calls it caught 48% (41 to 54) and NEWS2 44% (38 to 50), so **fewer calls will mean fewer sepsis patients caught**.

## 2. Model and inputs

**To be filled in from the team's message.** Already fixed:
- No personal baseline. It didn't help on hourly records, and no more versions are tried. It is untested on 5-minute readings.
- Same training patients, validation patients and data rules as version 1.

## 3. How everything is chosen

- **5-fold cross-validation on the 16,890 training patients only**, split by person (seed 0), separately per hospital and septic, late or never.
  Every setting is chosen on risks from models that didn't see that patient. Risks are calibrated on the same out-of-fold risks.
- The final version 2 is then trained on all training patients with those settings.
- **Validation patients are scored once**, for section 6. They were already used for version 1, so they can't give a fresh answer. Only the final
  test can.

### Alert settings tried (all combinations)

| Setting | Values |
|---|---|
| ALERT threshold | 30 values, from the top 40% to the top 0.05% of patient-hours |
| Hours in a row above it | 1, 2, 3 |
| Risk must be rising | no; yes: at least 1.25 times the risk 3 hours earlier |
| Quiet time after a call | 4, 8 or 12 hours |
| Quiet time ends early if the patient gets worse | risk at least 1.5 times what it was at the last call |

**Chosen:** the most sepsis patients caught with at most 0.5 calls. Ties go to the earlier warning, then to fewer calls. NEWS2 and version 1 get the
same choices, on the same patients, so neither is held back by worse alert rules.

## 4. REVIEW: a middle zone

Version 1's "unsure" limit (0.0083) sat just under its alert threshold (0.0084), so the model could almost never say REVIEW because it was unsure.

| Zone | Status |
|---|---|
| Risk below L | OK |
| Risk from L up to H | REVIEW: take one blood pressure |
| Risk H or above | ALERT |

- H is the ALERT threshold. L is one of 1/4, 1/3, 1/2 or 2/3 of H. Both are chosen together as in section 3, inside the same 0.5 calls. The other
  alert settings apply to both zones.
- **The blood pressure rule, fixed now:** systolic 100 or below moves the patient to ALERT. Above 100 moves them back to OK, and the quiet time starts.
  This is the published qSOFA cutoff, and it isn't tuned.
- **Which reading:** systolic recorded in the hour of the REVIEW or the next hour. An ALERT counts from the hour of the reading, not of the REVIEW.
- **No reading:** the patient stays on REVIEW. It counts as work, and not as sepsis caught.
- **Every REVIEW is one call.** If it becomes an ALERT, that is a second call.
- Missing vital signs no longer cause a REVIEW. They give "No recent reading", reported separately.

### Compared, each at 0.5 calls or fewer
1. No REVIEW.
2. REVIEW without a blood pressure: it stays REVIEW, and only ALERTs count as caught.
3. REVIEW with a blood pressure.
4. The same number of blood pressures asked at random: patient-hours from the same hospital and the same 12-hour part of the stay, outside quiet
   time, 200 draws, seed 0, same rule.

REVIEW is kept only if 3 catches more sepsis patients than 1, with a 95% interval above 0, in cross-validation. **If not, it is switched off** and
we say that saying "not sure" didn't help. Reported: how often a blood pressure existed, for patients with and without sepsis.

### How far low blood pressure could help unfairly
Low blood pressure is part of the sepsis definition (SOFA), so the rule partly checks the answer against itself. We report:
- how much the blood pressure rule catches when asked at random (4). That part comes from blood pressure, not from Prodrome;
- the result again, counting only blood pressures taken more than 6 hours before onset;
- the share of sepsis patients with a systolic of 100 or below in the 6 hours before onset.

## 5. Checks
The same as version 1: shuffled labels must give an AUROC of 0.45 to 0.55, cut-short records must change nothing, and results that look too good are
investigated first. The luck check (alerts in the same hours without sepsis) is reported beside every detection figure.

## 6. Version 1 or version 2

Both are tuned to at most 0.5 calls with section 3's choices, on training patients only, then scored once on the validation patients.

**Version 2 is chosen only if both are true:**
1. it catches more sepsis patients than version 1, and the 95% interval for the difference is above 0 (1,000 resamples of patients);
2. its calls on validation patients are no more than 10% above version 1's.

**Otherwise version 1 stays**, with its new alert settings. Nothing else, such as AUROC or how one hospital looks, can change this.

## 7. The final test

Opened once, for the chosen version only, after the team says so. Every cutoff is fixed before it opens.

- **Main comparison:** the share of sepsis patients caught, Prodrome minus NEWS2, both tuned to at most 0.5 calls, hospitals A and B together.
  This replaces the main question in PHASE3_PLAN.md, because the goal changed after the validation results.
- **Extra 1:** false calls per patient per day when both catch the same share of sepsis patients.
- **Extra 2:** REVIEW with a blood pressure compared with no REVIEW. If REVIEW was switched off, this is not run and nothing replaces it.

| Main result | What we say |
|---|---|
| Prodrome's calls more than 10% above NEWS2's | not answered: the workload wasn't the same |
| 95% interval above 0 | Prodrome catches more sepsis patients |
| Interval includes 0 | no clear difference |
| Interval below 0 | NEWS2 catches more |

With 530 sepsis patients, a true difference under about 7 points may be missed. On validation patients version 1's lead at 0.5 calls was 3.9 points
(-3.8 to +11.9), so **"no clear difference" is a likely answer**. Each hospital alone, and all other numbers, are only described.
