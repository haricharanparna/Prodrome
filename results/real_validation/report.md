# Real-patient validation results

**Validation results, not final results.** The final test patients have not been opened. Run on 2026-12-24 with the plan in [PHASE3_PLAN.md](../../docs/plans/PHASE3_PLAN.md), changed on 24 December 2026 before any training.

- Data: PhysioNet/CinC Challenge 2019, two US hospitals, past ICU records. Trained on 16,890 patients, checked on 6,175 others.
- **"Prodrome" here is gradient boosting** with Prodrome's inputs and alert rules, not our network. **The network has no valid real-patient result.**
- NEWS2 is missing part of what it uses on a ward: consciousness is never recorded here, and oxygen support often isn't.
- Brackets are 95% intervals. Not a clinical validation, not our sensors, and not a medical device.

## Prodrome and NEWS2

Alert settings were chosen on four fifths of the validation patients and scored on the rest, in turn. They were set to stay within NEWS2's workload.

| Hospital | Method | Sepsis patients caught | False ALERTs per patient per day | REVIEWs per patient per day | Both together | Typical warning, hours | AUROC | AUPRC |
|---|---|---|---|---|---|---|---|---|
| A and B | Prodrome | 80% (75 to 85) | 1.64 (1.60 to 1.69) | 0.00 (0.00 to 0.00) | 1.64 (1.60 to 1.69) | 9.0 (8.0 to 9.0) | 0.734 (0.706 to 0.761) | 0.018 (0.014 to 0.022) |
| A and B | NEWS2 | 74% (69 to 80) | 1.76 (1.72 to 1.81) | 0.00 (0.00 to 0.00) | 1.76 (1.72 to 1.81) | 9.0 (9.0 to 10.0) | 0.685 (0.655 to 0.714) | 0.013 (0.011 to 0.016) |
| A | Prodrome | 83% (76 to 89) | 1.86 (1.80 to 1.91) | 0.00 (0.00 to 0.00) | 1.86 (1.80 to 1.91) | 8.5 (7.0 to 9.0) | 0.705 (0.671 to 0.738) | 0.020 (0.015 to 0.027) |
| A | NEWS2 | 79% (73 to 85) | 2.20 (2.14 to 2.27) | 0.00 (0.00 to 0.00) | 2.20 (2.14 to 2.27) | 10.0 (9.0 to 10.0) | 0.650 (0.612 to 0.688) | 0.014 (0.011 to 0.018) |
| B | Prodrome | 75% (64 to 84) | 1.42 (1.36 to 1.47) | 0.00 (0.00 to 0.00) | 1.42 (1.36 to 1.47) | 9.0 (7.0 to 10.0) | 0.771 (0.726 to 0.815) | 0.015 (0.010 to 0.021) |
| B | NEWS2 | 66% (56 to 76) | 1.30 (1.24 to 1.36) | 0.00 (0.00 to 0.00) | 1.30 (1.24 to 1.36) | 9.0 (8.0 to 9.5) | 0.715 (0.669 to 0.761) | 0.012 (0.009 to 0.018) |

Difference in sepsis patients caught, Prodrome minus NEWS2:

- A and B: +5.7 points (-0.9 to +12.1). 230 sepsis patients, 5,814 without sepsis, 131 left out because sepsis came after the 72 hours we look at, or after the record ended.
- A: +4.0 points (-3.4 to +11.8). 150 sepsis patients, 2,991 without sepsis, 82 left out because sepsis came after the 72 hours we look at, or after the record ended.
- B: +8.8 points (-3.6 to +20.3). 80 sepsis patients, 2,823 without sepsis, 49 left out because sepsis came after the 72 hours we look at, or after the record ended.

The settings match NEWS2's workload for both hospitals together, so it can differ inside one hospital. With settings chosen separately in each hospital, to match its own NEWS2 workload:

| Hospital | Method | Sepsis patients caught | False ALERTs per patient per day | REVIEWs per patient per day | Both together | Typical warning, hours | AUROC | AUPRC |
|---|---|---|---|---|---|---|---|---|
| A | Prodrome | 84% (78 to 90) | 2.01 (1.96 to 2.07) | 0.00 (0.00 to 0.00) | 2.01 (1.96 to 2.07) | 9.0 (7.0 to 9.0) | 0.705 (0.671 to 0.738) | 0.020 (0.015 to 0.027) |
| A | NEWS2 | 79% (73 to 85) | 2.20 (2.14 to 2.27) | 0.00 (0.00 to 0.00) | 2.20 (2.14 to 2.27) | 10.0 (9.0 to 10.0) | 0.650 (0.612 to 0.688) | 0.014 (0.011 to 0.018) |
| B | Prodrome | 72% (62 to 82) | 1.18 (1.13 to 1.24) | 0.00 (0.00 to 0.00) | 1.18 (1.13 to 1.24) | 8.0 (6.5 to 9.0) | 0.771 (0.726 to 0.815) | 0.015 (0.010 to 0.021) |
| B | NEWS2 | 66% (56 to 76) | 1.30 (1.24 to 1.36) | 0.00 (0.00 to 0.00) | 1.30 (1.24 to 1.36) | 9.0 (8.0 to 9.5) | 0.715 (0.669 to 0.761) | 0.012 (0.009 to 0.018) |

- A: +5.3 points (-2.6 to +13.1).
- B: +6.2 points (-6.2 to +18.3).

By the plan's rule 3 this would read: *no clear difference*. Only the final test can answer it.

With settings chosen and scored on the same patients, which flatters Prodrome:

| Hospital | Method | Sepsis patients caught | False ALERTs per patient per day | REVIEWs per patient per day | Both together | Typical warning, hours | AUROC | AUPRC |
|---|---|---|---|---|---|---|---|---|
| A and B | Prodrome | 80% (75 to 86) | 1.64 (1.60 to 1.68) | 0.00 (0.00 to 0.00) | 1.64 (1.60 to 1.68) | 9.0 (8.0 to 9.0) | 0.734 (0.706 to 0.761) | 0.018 (0.014 to 0.022) |
| A and B | NEWS2 | 74% (69 to 80) | 1.76 (1.72 to 1.81) | 0.00 (0.00 to 0.00) | 1.76 (1.72 to 1.81) | 9.0 (9.0 to 10.0) | 0.685 (0.655 to 0.714) | 0.013 (0.011 to 0.016) |
| A | Prodrome | 83% (76 to 89) | 1.85 (1.79 to 1.91) | 0.00 (0.00 to 0.00) | 1.85 (1.79 to 1.91) | 8.5 (7.0 to 9.0) | 0.705 (0.671 to 0.738) | 0.020 (0.015 to 0.027) |
| A | NEWS2 | 79% (73 to 85) | 2.20 (2.14 to 2.27) | 0.00 (0.00 to 0.00) | 2.20 (2.14 to 2.27) | 10.0 (9.0 to 10.0) | 0.650 (0.612 to 0.688) | 0.014 (0.011 to 0.018) |
| B | Prodrome | 76% (66 to 86) | 1.41 (1.36 to 1.47) | 0.00 (0.00 to 0.00) | 1.41 (1.36 to 1.47) | 9.0 (7.0 to 10.0) | 0.771 (0.726 to 0.815) | 0.015 (0.010 to 0.021) |
| B | NEWS2 | 66% (56 to 76) | 1.30 (1.24 to 1.36) | 0.00 (0.00 to 0.00) | 1.30 (1.24 to 1.36) | 9.0 (8.0 to 9.5) | 0.715 (0.669 to 0.761) | 0.012 (0.009 to 0.018) |

## How much of this is luck?

**Added after the results were seen.** It changes no choice. Both methods alert often, so some alerts come before sepsis by chance. This counts ALERTs in the same hours in patients of the same hospital who never got sepsis.

| Method | Sepsis patients caught | ALERT in the same hours without sepsis | Difference | ALERTs followed by sepsis within 12 h |
|---|---|---|---|---|
| Prodrome | 80% (75 to 85) | 55% (53 to 57) | +25.1 points (+19.9 to +30.0) | 373 of 15,094 (2.5%) |
| NEWS2 | 74% (69 to 80) | 55% (54 to 57) | +19.3 points (+13.4 to +25.1) | 378 of 16,270 (2.3%) |

Prodrome's difference minus NEWS2's: +5.8 points (-0.6 to +12.2).

## Did the personal baseline help?

**No. No version was clearly better than having none, so it is dropped from the real-data model.**

Gradient boosting, 5 seeds. "Clearly better" needs +0.010 AUROC, 4 of 5 seeds and an interval above 0.

| Comparison | Average AUROC | Gain | Seeds better | Difference, A and B | A | B |
|---|---|---|---|---|---|---|
| wide vs current | 0.721 and 0.718 | +0.003 | 4 of 5 | +0.004 (-0.011 to +0.017) | not measured | not measured |
| open6 vs current | 0.725 and 0.718 | +0.007 | 5 of 5 | +0.007 (-0.004 to +0.019) | not measured | not measured |
| current vs off | 0.718 and 0.732 | -0.014 | 0 of 5 | -0.013 (-0.031 to +0.004) | +0.003 (-0.020 to +0.024) | -0.038 (-0.069 to -0.008) |
| wide vs off | 0.721 and 0.732 | -0.011 | 0 of 5 | -0.009 (-0.026 to +0.008) | +0.000 (-0.024 to +0.021) | -0.022 (-0.048 to +0.002) |
| open6 vs off | 0.725 and 0.732 | -0.007 | 0 of 5 | -0.005 (-0.022 to +0.011) | +0.004 (-0.018 to +0.025) | -0.019 (-0.049 to +0.009) |

## All models

Same validation patients, settings scored on patients they weren't chosen on.

**A and B**

| Method | Baseline | Trained on | Caught | Workload | AUROC | AUPRC | Calibration slope, observed over expected |
|---|---|---|---|---|---|---|---|
| NEWS2 |  |  | 74% (69 to 80) | 1.76 (1.72 to 1.81) | 0.685 (0.655 to 0.714) | 0.013 (0.011 to 0.016) |  |
| qSOFA |  |  | 21% (16 to 26) | 0.42 (0.40 to 0.45) | 0.571 (0.546 to 0.596) | 0.008 (0.007 to 0.009) |  |
| SIRS |  |  | 81% (77 to 86) | 2.29 (2.24 to 2.35) | 0.639 (0.610 to 0.668) | 0.011 (0.009 to 0.013) |  |
| Gradient boosting | off | A and B | 80% (75 to 85) | 1.64 (1.60 to 1.69) | 0.734 (0.706 to 0.761) | 0.018 (0.014 to 0.022) | 0.97, 1.00 |
| Logistic regression | off | A and B | 73% (67 to 79) | 1.65 (1.61 to 1.70) | 0.692 (0.664 to 0.721) | 0.017 (0.014 to 0.023) | 0.96, 1.00 |
| Gradient boosting | off | A only | 84% (79 to 89) | 1.94 (1.89 to 1.98) | 0.717 (0.691 to 0.743) | 0.016 (0.013 to 0.022) | 1.00, 0.84 |
| Gradient boosting | off | A and B, as many patients as A alone | 80% (74 to 85) | 1.68 (1.64 to 1.73) | 0.725 (0.700 to 0.752) | 0.017 (0.014 to 0.022) | 0.97, 1.00 |
| Logistic regression | off | A only | 80% (74 to 84) | 1.99 (1.95 to 2.04) | 0.680 (0.649 to 0.708) | 0.016 (0.013 to 0.021) | 1.00, 0.83 |
| Logistic regression | off | A and B, as many patients as A alone | 71% (65 to 76) | 1.71 (1.67 to 1.76) | 0.684 (0.654 to 0.713) | 0.016 (0.013 to 0.023) | 0.96, 1.00 |

**A**

| Method | Baseline | Trained on | Caught | Workload | AUROC | AUPRC | Calibration slope, observed over expected |
|---|---|---|---|---|---|---|---|
| NEWS2 |  |  | 79% (73 to 85) | 2.20 (2.14 to 2.27) | 0.650 (0.612 to 0.688) | 0.014 (0.011 to 0.018) |  |
| qSOFA |  |  | 22% (16 to 28) | 0.50 (0.46 to 0.54) | 0.561 (0.530 to 0.593) | 0.009 (0.008 to 0.011) |  |
| SIRS |  |  | 81% (75 to 87) | 2.57 (2.49 to 2.65) | 0.603 (0.568 to 0.639) | 0.011 (0.009 to 0.013) |  |
| Gradient boosting | off | A and B | 83% (76 to 89) | 1.86 (1.80 to 1.91) | 0.705 (0.671 to 0.738) | 0.020 (0.015 to 0.027) | 0.93, 1.15 |
| Logistic regression | off | A and B | 71% (64 to 79) | 1.75 (1.69 to 1.81) | 0.677 (0.637 to 0.714) | 0.018 (0.014 to 0.024) | 0.92, 1.21 |
| Gradient boosting | off | A only | 86% (80 to 91) | 2.07 (2.01 to 2.13) | 0.705 (0.673 to 0.737) | 0.019 (0.015 to 0.029) | 0.96, 0.99 |
| Gradient boosting | off | A and B, as many patients as A alone | 82% (76 to 88) | 1.92 (1.87 to 1.98) | 0.697 (0.665 to 0.733) | 0.019 (0.014 to 0.026) | 0.93, 1.15 |
| Logistic regression | off | A only | 83% (76 to 88) | 2.12 (2.05 to 2.19) | 0.677 (0.637 to 0.712) | 0.017 (0.013 to 0.023) | 0.96, 1.00 |
| Logistic regression | off | A and B, as many patients as A alone | 69% (61 to 76) | 1.72 (1.66 to 1.79) | 0.669 (0.628 to 0.707) | 0.018 (0.014 to 0.025) | 0.92, 1.22 |

**B**

| Method | Baseline | Trained on | Caught | Workload | AUROC | AUPRC | Calibration slope, observed over expected |
|---|---|---|---|---|---|---|---|
| NEWS2 |  |  | 66% (56 to 76) | 1.30 (1.24 to 1.36) | 0.715 (0.669 to 0.761) | 0.012 (0.009 to 0.018) |  |
| qSOFA |  |  | 20% (12 to 29) | 0.34 (0.31 to 0.37) | 0.577 (0.532 to 0.620) | 0.006 (0.005 to 0.008) |  |
| SIRS |  |  | 81% (73 to 89) | 2.00 (1.92 to 2.08) | 0.685 (0.634 to 0.735) | 0.012 (0.007 to 0.018) |  |
| Gradient boosting | off | A and B | 75% (64 to 84) | 1.42 (1.36 to 1.47) | 0.771 (0.726 to 0.815) | 0.015 (0.010 to 0.021) | 1.01, 0.80 |
| Logistic regression | off | A and B | 76% (66 to 85) | 1.55 (1.49 to 1.61) | 0.712 (0.667 to 0.759) | 0.017 (0.010 to 0.031) | 1.02, 0.76 |
| Gradient boosting | off | A only | 81% (72 to 90) | 1.79 (1.74 to 1.85) | 0.731 (0.690 to 0.772) | 0.011 (0.008 to 0.015) | 1.05, 0.66 |
| Gradient boosting | off | A and B, as many patients as A alone | 76% (67 to 85) | 1.43 (1.37 to 1.48) | 0.758 (0.713 to 0.800) | 0.014 (0.010 to 0.026) | 1.01, 0.80 |
| Logistic regression | off | A only | 74% (64 to 83) | 1.86 (1.80 to 1.92) | 0.674 (0.628 to 0.721) | 0.015 (0.009 to 0.029) | 1.05, 0.64 |
| Logistic regression | off | A and B, as many patients as A alone | 75% (65 to 84) | 1.69 (1.63 to 1.75) | 0.706 (0.664 to 0.748) | 0.015 (0.009 to 0.030) | 1.03, 0.74 |

## The blood pressure question (exploratory)

When Prodrome says REVIEW, does that hour's blood pressure lead to the right answer more often? 50% is no better than a fixed answer.

The chosen settings never say "I don't know", so this uses the best settings that do, as the plan says.

| Hospital | REVIEWs with a blood pressure | Followed by sepsis within 12 h | Balanced accuracy with it | Prodrome's own risk alone | Difference |
|---|---|---|---|---|---|
| A and B | 13 of 482 (3%) | 1 | too few to say |  |  |
| A | 3 of 219 (1%) | 0 | too few to say |  |  |
| B | 10 of 263 (4%) | 1 | too few to say |  |  |


**Every one of these REVIEWs came from missing vital signs** (fewer than 2 of 4 recorded). None came from the model being unsure of the answer. That is also why so few had a blood pressure: little was recorded in those hours.

Low blood pressure is part of the sepsis definition itself, which favours this rule.

## Checks for mistakes

- Shuffled sepsis labels: validation AUROC 0.464, 0.539, 0.481. Passed (0.45 to 0.55).
- Real records cut short: 1,042 patient-hours, no input or score changed, so nothing used a later hour.
- Looked too good (AUROC above 0.80, or more than 20 points above NEWS2): no.

## Fixed for the final test

- Gradient boosting, trained on A and B, baseline version `off`.
- ALERT at a risk of 0.8% or more for 1 hour in a row, "I don't know" off.
