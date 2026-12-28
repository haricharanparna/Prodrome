# Version 4 at hospitals it has never seen

Run on 26 December 2026. The rules were written first: [OUTSIDE_PLAN.md](../../docs/plans/OUTSIDE_PLAN.md). Brackets are 95% ranges. The locked final test wasn't opened, and the app's model didn't change.

**In short:** at a new hospital the SI still ranked patients better than NEWS2 in both directions of the hospital swap, by less than at home. On the eICU demo it did not. Its alert settings don't
carry over by themselves, so it needs a set-up period, and even then its alerts weren't clearly better than NEWS2's at both hospitals.

## Who would get sepsis? (AUROC)

| Test | Sepsis patients | Version 4 | NEWS2 | Difference | |
|---|---|---|---|---|---|
| Learned at A, tested at B | 194 | 0.710 (0.675 to 0.743) | 0.646 (0.613 to 0.678) | 0.065 (0.033 to 0.099) | better |
| Learned at B, tested at A | 453 | 0.673 (0.651 to 0.694) | 0.649 (0.629 to 0.668) | 0.024 (0.001 to 0.045) | better |
| eICU demo, the app's own model | 41 | 0.534 (0.443 to 0.626) | 0.553 (0.482 to 0.622) | -0.019 (-0.097 to 0.063) | not clear |
| eICU demo, with nurses' temperatures (second run) | 41 | 0.531 (0.432 to 0.618) | 0.567 (0.495 to 0.639) | -0.036 (-0.112 to 0.034) | not clear |

- Trained with patients from both hospitals, the same recipe scored 0.763 (0.731 to 0.792) at B and 0.728 (0.708 to 0.748) at A. A new hospital costs about 0.05.
- On eICU, NEWS2 with the nurses' consciousness check scored 0.658 (0.581 to 0.730), **clearly better than version 4**. Our model can't see consciousness.
- The eICU result is weak evidence either way: 41 sepsis patients, and sepsis times estimated from antibiotics. The rule in the plan needed all three tests, so we don't say it "works at a new hospital".

## Do its alerts carry over?

Sepsis patients caught beyond luck, version 4 minus NEWS2, in points. NEWS2's alert setting was chosen in the same way each time.

| | Setting | Tested at B | Tested at A |
|---|---|---|---|
| As it comes | 0.5 | +3 (-4 to +9), not clear | -2 (-9 to +5), not clear |
| As it comes | 1.0 | +3 (-4 to +11), not clear | -12 (-17 to -7), worse |
| Alerts set up on a third of the new hospital's patients | 0.5 | +5 (-3 to +14), not clear | -3 (-10 to +3), not clear |
| Alerts set up on a third of the new hospital's patients | 1.0 | +1 (-7 to +9), not clear | +1 (-7 to +8), not clear |
| Also taught with that third | 0.5 | +6 (-3 to +15), not clear | +0 (-7 to +8), not clear |
| Also taught with that third | 1.0 | +4 (-4 to +11), not clear | +11 (+4 to +18), better |

- As it comes, it was clearly worse than NEWS2 in one case. After the set-up period it no longer was.
- Teaching it with local patients made it rank better at both: 0.046 (0.024 to 0.069) at B and 0.036 (0.020 to 0.054) at A.
- By the rule in the plan, we **don't** say it catches more than NEWS2 after a set-up period, because no setting was clearly better at both.
- The set-up idea came after seeing the first results on the same patients, so it is weaker evidence.
