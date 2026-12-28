# The final test

Run once, on 26 December 2026, on 14,933 past ICU patients who had been locked away until every choice was fixed. 530 of them got sepsis in the record. The plan came first:
[FINAL_TEST_PLAN.md](../../docs/plans/FINAL_TEST_PLAN.md). Brackets are 95% ranges. They come from
random resampling, so the last digit can differ by one between tables.

**The answer: version 4 catches more sepsis patients than NEWS2.** At NEWS2's workload it caught 87% (85 to 90) against 74% (70 to 78), with slightly fewer calls
(1.60 a day against 1.65), and it was ahead at both hospitals.

**But beyond luck, that gap is not clear:** +3 (-1 to +8) points. Version 4 also flagged more patients without sepsis in the same hours (62% against 52%).
At the Ward's quieter setting it was clearly ahead both ways.

## Sepsis patients caught

"Caught" means an ALERT in the 12 hours before sepsis. "Beyond luck" takes away the share of patients without sepsis who had one in the same hours.

| | Calls a day for each patient | Caught | Beyond luck |
|---|---|---|---|
| **Version 4, the Ward's setting** | 0.44 | 58% (54 to 63) | 33% (28 to 36) |
| NEWS2, tuned the same way | 0.44 | 40% (36 to 44) | 18% (13 to 22) |
| **Version 4, about one call a day** | 0.89 | 78% (75 to 82) | 32% (29 to 36) |
| NEWS2, tuned the same way | 0.90 | 65% (61 to 70) | 21% (17 to 25) |
| **Version 4, at NEWS2's workload** | 1.60 | 87% (85 to 90) | 25% (23 to 28) |
| NEWS2, tuned for the same workload | 1.71 | 83% (80 to 86) | 11% (8 to 14) |
| NEWS2 at 5 or more, the usual rule | 1.65 | 74% (70 to 78) | 22% (18 to 26) |

## Version 4 minus NEWS2, in points

| Comparison | Caught | | Beyond luck | |
|---|---|---|---|---|
| Main: NEWS2's workload, against NEWS2 at 5 or more | +13 (+9 to +17) | **clear** | +3 (-1 to +8) | not clear |
| Extra 2: the Ward's setting, against NEWS2 tuned the same way | +18 (+13 to +23) | **clear** | +15 (+10 to +20) | **clear** |
| Extra 3: NEWS2's workload, against NEWS2 tuned the same way | +4 (+0 to +8) | not clear | +14 (+11 to +18) | **clear** |

The extra comparisons aren't corrected for making several. For extra 3, "caught" sits right at zero, so we don't call it clear.

## Who would get sepsis? (AUROC)

| Hospital | Version 4 | NEWS2 | Difference |
|---|---|---|---|
| Both | 0.768 (0.750 to 0.786) | 0.671 (0.653 to 0.690) | 0.097 (0.080 to 0.116) |
| A | 0.748 (0.722 to 0.770) | 0.658 (0.632 to 0.682) | 0.090 (0.064 to 0.114) |
| B | 0.770 (0.742 to 0.798) | 0.660 (0.631 to 0.688) | 0.110 (0.081 to 0.143) |

## Did the earlier results hold up?

| | Validation, 6,175 patients | Final test, 14,933 patients |
|---|---|---|
| AUROC, version 4 | 0.765 (0.737 to 0.793) | 0.768 (0.750 to 0.786) |
| AUROC, NEWS2 | 0.685 (0.655 to 0.714) | 0.671 (0.653 to 0.690) |
| Caught, the Ward's setting | 63% (57 to 69) | 58% (54 to 63) |
| Beyond luck, the Ward's setting | 38% (32 to 44) | 33% (28 to 36) |
| Beyond luck, NEWS2 tuned the same way | 23% (16 to 31) | 18% (13 to 22) |
| Caught, at NEWS2's workload | 90% (86 to 94) | 87% (85 to 90) |
| Caught, NEWS2 at 5 or more | 74% (69 to 80) | 74% (70 to 78) |

The ranking held up. The Ward's setting caught fewer than on the validation patients, as we expected. So did NEWS2 tuned the same way.

## By age, sex and hospital, at the Ward's setting

| Group | Sepsis patients | Caught, version 4 | Caught, NEWS2 tuned | Beyond luck, version 4 | Beyond luck, NEWS2 tuned |
|---|---|---|---|---|---|
| Under 50 | 112 | 61% (54 to 71) | 46% (37 to 54) | 38% (30 to 47) | 25% (17 to 34) |
| 50 to 64 | 159 | 57% (49 to 65) | 40% (31 to 47) | 31% (23 to 40) | 15% (7 to 22) |
| 65 to 79 | 187 | 57% (49 to 63) | 37% (31 to 43) | 31% (23 to 38) | 17% (11 to 23) |
| 80 or over | 72 | 62% (51 to 74) | 40% (28 to 51) | 39% (28 to 49) | 20% (8 to 32) |
| Women | 222 | 55% (48 to 62) | 40% (33 to 47) | 30% (23 to 37) | 19% (12 to 26) |
| Men | 308 | 61% (56 to 66) | 40% (35 to 45) | 35% (30 to 40) | 18% (13 to 23) |
| Hospital A | 300 | 63% (58 to 68) | 46% (40 to 52) | 31% (26 to 36) | 18% (13 to 25) |
| Hospital B | 230 | 52% (46 to 59) | 33% (27 to 39) | 34% (27 to 40) | 17% (11 to 23) |

These are only described. Groups are small, so the ranges are wide.

## What it can't do

- At the Ward's setting it **missed 42%** of sepsis patients (220 of 530), and 4,154 of 14,097 patients without sepsis had a false alarm at some point.
- Half of the warnings came 7 hours or more before sepsis. NEWS2 at 5 or more often warned earlier: 10 hours, against 9 for version 4 at the same workload.
- These are past, hourly records from the two hospitals the model learned from. [At a new hospital it does less well](../outside_hospitals/report.md).
- It reads blood tests, which our sensor kit can't take. It doesn't show that patients would do better.

These patients can never be a fresh test again. The model, its settings and the plan didn't change afterwards.
