# Phase 3 plan (draft, not started)

The full evaluation plan is written and agreed **before** any training. Everything is chosen on validation patients
only. The final test set isn't picked until we know which patients the multi-hospital model used. It must leave out
every patient from the `results_c2019` run, and it is opened once.

## Main questions
1. Does the personal baseline help? The early answer (0.607 with it, 0.693 without) is no longer valid.
2. **Does the baseline's cut-off stop it learning for patients whose normal is unusual?** Today a reading more than
   2.5 baseline standard deviations away is never learned. For a new patient's heart rate that means more than 18 bpm
   from 78. In 142 of 500 eICU demo stays (real data), the first-day average heart rate was that far out.
   - Compare the current rule with a small set of alternatives fixed in advance, using the same seeds.
   - Use **validation patients only**. Don't change the rule before then.
   - The risk to watch: a looser cut-off could teach the baseline that a worsening patient is "normal".
3. Does Prodrome beat NEWS2 at the same false-alarm rate?
4. Does training on two hospitals fix the transfer to eICU? Exploratory only: all usable eICU demo stays were already
   tested on.
5. Does it beat logistic regression and gradient boosting on the same inputs?

## Before an hourly-trained model can go on the live app
It must pass a separate test on 5-minute data. Until then the live app keeps the model trained on simulated 5-minute
data (`results/`).

`DATA_RULES.md` applies throughout.
