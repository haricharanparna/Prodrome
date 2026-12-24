# Three more looks at the validation results

**Added after seeing validation results.** They use the saved predictions. Nothing was trained, no choice changed, and the final test is still locked. Brackets are 95% intervals from the same 1,000 resampled groups of patients.

"Prodrome" is version 1: gradient boosting, not our network. A call is an ALERT. Neither method gives REVIEWs here.

**Read these with care.** There are many comparisons here, so one clear difference among them can be luck. The cutoffs are read off the same patients they are scored on. Prodrome ranks patients better overall, but at 1 call per patient per day or fewer no difference in patients caught is clear. The only clear one is near NEWS2's usual cutoff of 5.

## 1. AUROC and AUPRC, Prodrome minus NEWS2

| Hospital | AUROC | AUPRC |
|---|---|---|
| A and B | +0.049 (+0.017 to +0.084) | +0.0041 (+0.0013 to +0.0082) |
| A | +0.054 (+0.013 to +0.099) | +0.0056 (+0.0019 to +0.0121) |
| B | +0.056 (+0.004 to +0.107) | +0.0023 (-0.0024 to +0.0077) |

## 2. Sepsis patients caught at the same number of false calls

NEWS2 only has whole-number cutoffs, so between two cutoffs this uses the straight line between them.

**A and B**

| False calls per patient per day | Prodrome | NEWS2 | Difference |
|---|---|---|---|
| 0.25 | 33% (27 to 39) | 30% (24 to 36) | +3.2 points (-3.9 to +10.6) |
| 0.5 | 48% (41 to 54) | 44% (38 to 50) | +3.9 points (-3.8 to +11.9) |
| 1 | 65% (59 to 72) | 62% (56 to 69) | +3.4 points (-4.3 to +11.8) |
| 1.76 | 82% (77 to 87) | 74% (69 to 80) | +7.8 points (+1.5 to +14.0) |

**A**

| False calls per patient per day | Prodrome | NEWS2 | Difference |
|---|---|---|---|
| 0.25 | 32% (25 to 40) | 26% (19 to 33) | +5.7 points (-2.1 to +15.3) |
| 0.5 | 45% (37 to 53) | 39% (32 to 47) | +5.5 points (-3.3 to +15.5) |
| 1 | 65% (58 to 73) | 57% (50 to 64) | +8.4 points (-0.7 to +18.3) |
| 1.76 | 81% (74 to 87) | 73% (67 to 80) | +7.7 points (-0.1 to +15.9) |

**B**

| False calls per patient per day | Prodrome | NEWS2 | Difference |
|---|---|---|---|
| 0.25 | 29% (19 to 39) | 35% (25 to 45) | -5.8 points (-20.0 to +6.3) |
| 0.5 | 48% (37 to 58) | 49% (38 to 60) | -1.2 points (-14.5 to +11.8) |
| 1 | 67% (56 to 77) | 61% (50 to 71) | +6.1 points (-7.3 to +19.4) |
| 1.76 | 84% (76 to 92) | 77% (68 to 84) | +7.3 points (-2.5 to +17.2) |

**Every NEWS2 cutoff, A and B**

| NEWS2 cutoff | False calls per patient per day | NEWS2 caught | Prodrome caught at that rate | Difference |
|---|---|---|---|---|
| 1 or more | 5.55 (5.52 to 5.58) | 99% (98 to 100) | 98% (96 to 100) | -1.3 points (-3.8 to +0.9) |
| 2 or more | 4.79 (4.75 to 4.83) | 99% (97 to 100) | 98% (96 to 100) | -0.9 points (-3.5 to +1.4) |
| 3 or more | 3.78 (3.73 to 3.83) | 94% (91 to 97) | 97% (94 to 99) | +2.5 points (-1.0 to +6.0) |
| 4 or more | 2.68 (2.62 to 2.73) | 88% (84 to 92) | 91% (87 to 94) | +2.6 points (-2.8 to +7.9) |
| 5 or more | 1.76 (1.72 to 1.81) | 74% (69 to 80) | 82% (78 to 87) | +7.8 points (+1.5 to +14.2) |
| 6 or more | 1.07 (1.03 to 1.11) | 64% (58 to 71) | 68% (62 to 74) | +3.7 points (-4.2 to +11.9) |
| 7 or more | 0.59 (0.56 to 0.62) | 48% (42 to 55) | 52% (46 to 59) | +4.2 points (-3.4 to +12.0) |
| 8 or more | 0.30 (0.28 to 0.32) | 33% (28 to 40) | 34% (29 to 41) | +0.9 points (-6.7 to +8.7) |
| 9 or more | 0.14 (0.13 to 0.15) | 21% (15 to 26) | 21% (16 to 27) | +0.0 points (-5.8 to +7.6) |
| 10 or more | 0.06 (0.05 to 0.07) | 10% (6 to 13) | 10% (7 to 15) | +0.7 points (-4.3 to +6.1) |
| 11 or more | 0.02 (0.02 to 0.03) | 5% (3 to 8) | 6% (2 to 9) | +0.5 points (-4.5 to +4.6) |

## 3. False calls when both catch the same share

At each NEWS2 cutoff, the calls Prodrome needs to catch the same share of sepsis patients.

**A and B**

| NEWS2 cutoff | Share caught by both | NEWS2 false calls | Prodrome false calls | Fewer with Prodrome |
|---|---|---|---|---|
| 3 or more | 94% | 3.78 (3.73 to 3.83) | 3.16 (2.50 to 3.99) | +0.62 (-0.21 to +1.26) |
| 4 or more | 88% | 2.68 (2.62 to 2.73) | 2.36 (1.78 to 2.95) | +0.31 (-0.28 to +0.90) |
| 5 or more | 74% | 1.76 (1.72 to 1.81) | 1.30 (1.04 to 1.70) | +0.46 (+0.07 to +0.73) |
| 6 or more | 64% | 1.07 (1.03 to 1.11) | 0.97 (0.67 to 1.20) | +0.10 (-0.13 to +0.39) |
| 7 or more | 48% | 0.59 (0.56 to 0.62) | 0.51 (0.40 to 0.67) | +0.08 (-0.09 to +0.19) |
| 8 or more | 33% | 0.30 (0.28 to 0.32) | 0.27 (0.17 to 0.41) | +0.03 (-0.11 to +0.13) |
| 9 or more | 21% | 0.14 (0.13 to 0.15) | 0.14 (0.09 to 0.19) | +0.00 (-0.05 to +0.05) |

**A**

| NEWS2 cutoff | Share caught by both | NEWS2 false calls | Prodrome false calls | Fewer with Prodrome |
|---|---|---|---|---|
| 3 or more | 95% | 4.25 (4.19 to 4.32) | 3.53 (2.62 to 4.36) | +0.72 (-0.11 to +1.61) |
| 4 or more | 90% | 3.19 (3.12 to 3.26) | 2.82 (1.90 to 3.55) | +0.37 (-0.38 to +1.26) |
| 5 or more | 79% | 2.20 (2.14 to 2.27) | 1.59 (1.21 to 2.20) | +0.61 (+0.03 to +1.01) |
| 6 or more | 69% | 1.38 (1.33 to 1.44) | 1.17 (0.76 to 1.52) | +0.21 (-0.15 to +0.62) |
| 7 or more | 50% | 0.78 (0.73 to 0.82) | 0.59 (0.40 to 0.78) | +0.19 (-0.02 to +0.37) |
| 8 or more | 36% | 0.41 (0.38 to 0.45) | 0.29 (0.17 to 0.49) | +0.12 (-0.09 to +0.25) |
| 9 or more | 23% | 0.20 (0.18 to 0.22) | 0.16 (0.10 to 0.23) | +0.04 (-0.03 to +0.11) |

**B**

| NEWS2 cutoff | Share caught by both | NEWS2 false calls | Prodrome false calls | Fewer with Prodrome |
|---|---|---|---|---|
| 3 or more | 92% | 3.27 (3.19 to 3.34) | 2.60 (1.68 to 3.92) | +0.66 (-0.64 to +1.59) |
| 4 or more | 85% | 2.13 (2.06 to 2.20) | 1.83 (1.26 to 2.82) | +0.30 (-0.71 to +0.85) |
| 5 or more | 66% | 1.30 (1.24 to 1.36) | 0.98 (0.59 to 1.49) | +0.31 (-0.19 to +0.70) |
| 6 or more | 56% | 0.74 (0.70 to 0.79) | 0.77 (0.38 to 1.12) | -0.03 (-0.38 to +0.35) |
| 7 or more | 45% | 0.38 (0.35 to 0.41) | 0.43 (0.29 to 0.83) | -0.05 (-0.44 to +0.09) |
| 8 or more | 29% | 0.18 (0.16 to 0.20) | 0.24 (0.12 to 0.42) | -0.06 (-0.24 to +0.06) |
| 9 or more | 16% | 0.07 (0.06 to 0.08) | 0.12 (0.03 to 0.23) | -0.05 (-0.16 to +0.04) |
