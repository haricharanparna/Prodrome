# The final test: version 4 on the locked patients

**Done:** [the result](../../results/final/report.md). Nothing below changed after the test, only this line was added.

Written on 26 December 2026, **before the locked patients were opened**. Both team members agreed to run it. It follows rule 3 of [PHASE3_PLAN.md](PHASE3_PLAN.md) and section 10 of
[VERSION2_PLAN.md](VERSION2_PLAN.md), now with version 4, the model in the app.

- **Patients:** the 14,933 locked ones from Challenge 2019 (530 with sepsis in the record, 306 with later sepsis, 14,097 without). No model or score has ever been run on them.
- **Model:** version 4 exactly as it is in the app. Its fingerprint, its alert settings and NEWS2's are saved in [choices.json](../../results/final/choices.json). The code stops if they differ.
- **NEWS2's tuned settings** come from the same training patients and the same options as version 4's.
- **Once.** The code won't run again after there is a result. If the computer stops halfway, it may carry on, with nothing changed.

## Main question

**Does version 4 catch more sepsis patients than NEWS2 at 5 or more, at NEWS2's workload?** Hospitals A and B together. "Caught" is an ALERT in the 12 hours before sepsis.

| Result | What we say |
|---|---|
| Version 4's workload is more than 10% above NEWS2's | not answered |
| The 95% range of the difference is above 0 | version 4 catches more, adding "but not at both hospitals" if it is behind at A or B |
| The range includes 0 | no clear difference |
| The range is below 0 | NEWS2 catches more |

**The luck check is always beside it:** the share of patients without sepsis flagged in the same hours, and what is left beyond that. If "beyond luck" isn't clearly above NEWS2's,
we say so in the same place as the main answer.

## Extra comparisons
1. AUROC, version 4 minus NEWS2.
2. Caught at the Ward's setting (tuned for 0.5 calls a day), against NEWS2 tuned the same way.
3. Caught at NEWS2's workload, against NEWS2 tuned the same way.

Each also gets its "beyond luck" difference. They aren't corrected for making several comparisons. Everything else (hospitals, age, sex, calibration, warning time) is only described.

## What we expect
On validation patients version 4 had an AUROC of 0.765 and caught 63% at the Ward's setting, 38% beyond luck. Those patients were used four times, so **we expect the final numbers to be a little lower**.

## Rules
- **Everything is published, good or bad**, in the app, the README and a report. The final numbers replace the validation numbers as our main result.
- **The model, its settings and the plan don't change afterwards.** These patients can never be a fresh test again.
- Only group results are saved. No patient is ever shown.
- **Rehearsal first:** the same code runs on the validation patients and must give their published numbers exactly.

## What it can't show
These are past, hourly intensive care records from the same two hospitals the model learned from. It doesn't test a new hospital ([that was done separately](../../results/outside_hospitals/report.md)), our
sensors, or whether patients would do better.

## Changes from the older plans
- Version 4 replaces version 1. It was chosen on the training folds and checked on validation patients.
- "Beyond luck" differences are added to each comparison. This was decided before opening.
