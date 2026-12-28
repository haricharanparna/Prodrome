# Version 2: checks added afterwards, and models for the live bed

24 December 2026. Numbers in brackets are 95% intervals from resampled patients. **Nothing here changed a choice, and the final test has not been opened.**
The luck check and version 1's explanation check were asked for **after** the version 2 results were seen. The sensor check and live bed models were in the plan before.

## Luck

"Same hours, no sepsis" is the share of patients without sepsis who also had an alert in the same hours of their stay. "Beyond luck" is caught minus that.

**Training folds**

| Setting | Method | Caught | Same hours, no sepsis | Beyond luck | Patients with any alarm | Calls per patient per day |
|---|---|---|---|---|---|---|
| 0.5 | Version 1 | 47% (43 to 50) | 24% (23 to 26) | 22% (18 to 26) | 40% (39 to 41) | 0.49 |
| 0.5 | NEWS2 tuned | 43% (39 to 47) | 27% (25 to 29) | 16% (12 to 20) | 38% (37 to 39) | 0.49 |
| 0.5 | NEWS2 at 5 or more | 74% (71 to 78) | 58% (56 to 59) | 17% (13 to 20) | 70% (69 to 71) | 1.78 |
| 1.0 | Version 1 | 66% (63 to 70) | 51% (50 to 53) | 15% (11 to 18) | 67% (67 to 68) | 0.95 |
| 1.0 | NEWS2 tuned | 64% (60 to 67) | 50% (49 to 52) | 13% (10 to 17) | 67% (66 to 68) | 0.97 |
| 1.0 | NEWS2 at 5 or more | 74% (71 to 78) | 58% (56 to 59) | 17% (13 to 20) | 70% (69 to 71) | 1.78 |
| NEWS2 | Version 1 | 85% (82 to 88) | 79% (78 to 80) | 6% (3 to 8) | 92% (92 to 93) | 1.76 |
| NEWS2 | NEWS2 tuned | 83% (81 to 86) | 75% (74 to 76) | 8% (5 to 11) | 91% (90 to 91) | 1.74 |
| NEWS2 | NEWS2 at 5 or more | 74% (71 to 78) | 58% (56 to 59) | 17% (13 to 20) | 70% (69 to 71) | 1.78 |

**Validation**

| Setting | Method | Caught | Same hours, no sepsis | Beyond luck | Patients with any alarm | Calls per patient per day |
|---|---|---|---|---|---|---|
| 0.5 | Version 1 | 50% (44 to 57) | 22% (20 to 24) | 28% (22 to 35) | 38% (36 to 39) | 0.47 |
| 0.5 | NEWS2 tuned | 50% (44 to 57) | 27% (24 to 30) | 23% (16 to 31) | 38% (37 to 39) | 0.48 |
| 0.5 | NEWS2 at 5 or more | 74% (69 to 80) | 55% (53 to 57) | 19% (14 to 25) | 70% (69 to 71) | 1.76 |
| 1.0 | Version 1 | 74% (69 to 80) | 48% (46 to 50) | 26% (21 to 32) | 67% (66 to 68) | 0.95 |
| 1.0 | NEWS2 tuned | 67% (61 to 73) | 45% (43 to 47) | 23% (16 to 29) | 68% (66 to 69) | 0.96 |
| 1.0 | NEWS2 at 5 or more | 74% (69 to 80) | 55% (53 to 57) | 19% (14 to 25) | 70% (69 to 71) | 1.76 |
| NEWS2 | Version 1 | 92% (88 to 95) | 77% (76 to 78) | 15% (11 to 18) | 92% (92 to 93) | 1.74 |
| NEWS2 | NEWS2 tuned | 85% (81 to 90) | 75% (74 to 76) | 10% (6 to 15) | 93% (92 to 94) | 1.76 |
| NEWS2 | NEWS2 at 5 or more | 74% (69 to 80) | 55% (53 to 57) | 19% (14 to 25) | 70% (69 to 71) | 1.76 |

At NEWS2's workload, better alarm timing mostly spreads the alarms over more patients. Beyond luck, version 1 is not better than NEWS2 at 5 or more there.

## Version 1's explanations

In 99.4% of 4,000 ALERT hours, the named readings lowered the risk more than the others. The limit was 90%, so it **passed** and the app shows them.

## Which sensors matter (section 9b, version 2, validation)

Readings were erased from patients the model already knew how to score. No model was retrained here.

| | AUROC | Change | Caught, 0.5 setting | Calls per patient per day |
|---|---|---|---|---|
| All readings | 0.721 (0.694 to 0.749) |  | 57% (51 to 64) | 0.63 |
| Without temperature | 0.666 (0.640 to 0.692) | -0.055 (-0.078 to -0.033) | 24% (18 to 29) | 0.23 |
| Without oxygen | 0.712 (0.682 to 0.741) | -0.010 (-0.017 to -0.003) | 52% (45 to 59) | 0.48 |
| Without both | 0.652 (0.626 to 0.679) | -0.070 (-0.093 to -0.047) | 10% (7 to 14) | 0.07 |

## Models for the live bed (section 9c, validation, scored once)

Trained on ICU records. **Not tested with our sensors.** They use version 2's inputs because our sensors can provide them, not because they score better.

| Readings | AUROC | Minus NEWS2 | Caught, 0.5 setting | Calls | Caught, 1.0 setting | Calls | Reasons shown |
|---|---|---|---|---|---|---|---|
| heart rate and breathing | 0.670 (0.641 to 0.696) | -0.015 (-0.046 to 0.014) | 40% (34 to 46) | 0.45 | 59% (53 to 65) | 0.98 | yes, passed at 91% |
| heart rate, breathing and temperature | 0.712 (0.684 to 0.740) | 0.027 (-0.004 to 0.062) | 48% (42 to 55) | 0.48 | 68% (63 to 75) | 0.91 | yes, passed at 99% |
| heart rate, breathing and oxygen | 0.684 (0.656 to 0.710) | -0.001 (-0.032 to 0.030) | 43% (36 to 49) | 0.45 | 63% (57 to 68) | 0.97 | yes, passed at 94% |
| all readings | 0.721 (0.694 to 0.749) |  | 57% (51 to 64) | 0.63 | 72% (66 to 78) | 0.99 |  |
| NEWS2 tuned | 0.685 (0.655 to 0.714) |  | 50% (44 to 57) | 0.48 | 67% (61 to 73) | 0.96 |  |

**No small model is clearly better than NEWS2.** At 0.5 calls, both models without temperature caught fewer sepsis patients than tuned NEWS2: 10 points fewer with heart rate and breathing (3 to 16 fewer), and 7 fewer with oxygen added (1 to 14 fewer). NEWS2 here had all of its recorded readings, so it saw more. Adding temperature helps most; adding oxygen helps little.
