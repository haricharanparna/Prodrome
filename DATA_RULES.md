# Data rules

Written on 22 December 2026, before counting how many patients each rule affects and before any retraining.
The same rules apply to Prodrome, NEWS2, qSOFA, SIRS and every model we compare. If a rule changes, record why here.

**Data we use:** PhysioNet/CinC Challenge 2019, the eICU demo, the MIMIC-IV demo and BIDMC. All are open. We are not
applying for the full, credentialed databases.

## 1. One reading counts once
A charted value stays on screen for up to an hour, but it is one piece of evidence.
- The personal baseline and the drift score (CUSUM) change only when a new reading arrives. Copies add nothing.
- **They run on time, not on the number of readings.** Each reading is weighted by the time since the last reading of
  the same vital sign. So a patient's normal is learned at the same speed from hourly and 5-minute data: about half in
  2 hours, then a 24-hour half-life.
- **One reading counts for 1 hour at most**, however long the gap before it. A first reading counts for 5 minutes.
  The cost: after a gap, one odd reading weighs more than it would in steady 5-minute data.
- Temperature trend and breathing variability need at least 6 and 3 separate readings. If there aren't enough in
  their time window, they are *missing*, not zero.
- The same number measured again is a new reading.

**Hourly-trained models stay off the live app.** Even with equal timing, temperature trend and breathing variability
can't be worked out from hourly data. The live app keeps the model trained on simulated 5-minute data, unless an
hourly-trained model passes a separate test on 5-minute data.

## 2. No value before it could have been known
| Value | Usable from |
|---|---|
| Bedside vital sign | the time it was measured |
| Hourly summary (Challenge 2019, or our `--hourly`) | the **end** of its hour |
| Lab result (MIMIC, eICU) | when the result was filed, not when blood was drawn; no filing time = not used |

Challenge 2019: its paper says features were "condensed into hourly bins", for example the *median* heart rate of the
hour. Neither the paper nor PhysioNet says whether a row is stamped at the start or end of its hour, so we take the
safe reading: a row is usable from `ICULOS`, hours since ICU admission, which is 1 for the first hour.
Sepsis onset is placed at the **start** of its hour. Together these can understate warning time by up to an hour,
never overstate it.

Labels may look back over the whole stay, because they are the answer, not an input.

## 3. Onset must fall inside the observed record
We observe from the first vital sign to hour 72, or to the end of the stay if sooner. For patient-level results (detection, warning
time, false alarms):
- **Septic:** onset inside the observed record.
- **Never septic:** no onset at any time in the stay.
- **Late onset:** onset after the observed record ends. Left out of both groups, and counted in every report.
  An alarm can't be judged fairly there: it is neither a clear miss nor a clear false alarm.

Hour-by-hour labels don't change: "onset within 6 hours" is still true at hour 70 if onset is at hour 74.

## 4. One definition of sepsis
The Challenge 2019 time windows, for every dataset:
- Suspected infection: culture then antibiotic within 72 h, or antibiotic then culture within 24 h; the earlier time.
- SOFA rises by 2 or more within 24 h, between **24 h before and 12 h after** suspicion.
- Onset is the earlier of the two. It is searched for over the whole stay, on the original data, not hourly averages.

Known differences we can't remove:
- **eICU uses antibiotics only** where no culture is recorded: the first antibiotic counts as suspected infection. This
  is a weaker label and includes some preventive antibiotics.
- The Challenge also requires 72 hours of antibiotics in a row. We don't apply that to eICU or MIMIC.
- Our SOFA score leaves out drug doses for blood pressure and ventilator status, and treats a missing part as normal.

## 5. No leakage
- Split by **person**, not by stay: one person's stays are all in the same part.
- Scaling uses fixed constants, never statistics from the data.
- Calibration, "I don't know" limits and every alert threshold, including NEWS2's, use validation patients only.
- A saved model may only be re-evaluated on the split it was trained with. The code checks this.
- **Phase 3 final test:** 14,933 patients are locked, and the loaders skip or refuse them (`PHASE3_PLAN.md`, 2). Challenge
  2019 has one file per patient and no person ID, so we can't check whether someone appears twice.
- Hospital A of Challenge 2019 is Beth Israel Deaconess, which is also the source of MIMIC-IV. The MIMIC-IV demo is
  therefore **not** an independent hospital, and patients may overlap. The IDs are scrambled, so we can't check.
- BIDMC recordings come from the same hospital. We use them only to check pulse and breathing extraction.
- Independent of hospital A: Challenge 2019 hospital B, and the eICU demo (many US hospitals).

## 6. Fair comparisons
- Models being compared get the same pretraining, training length, data and seeds. Only the named ingredient differs.
- "No personal baseline" means none anywhere, including inside relative tachycardia.

## Changes to these rules
- **22 December 2026, found while testing, before counting:** no label is written after a record ends. The old code marked
  up to 6 hours *with no data* as "onset soon" when onset came after the end of the record. This follows from rule 3.
- **22 December 2026, after counting:** the observed record starts at the first vital sign. Counting showed that many
  Challenge records start later than hour 1, one of them at hour 303. Stays with no vital sign before onset, or none in the
  first 72 hours, are left out. No model result was looked at before making this change.
- **22 December 2026, after the team's review:** rule 1 first counted *readings*, so hourly data taught the baseline and
  built the drift score 12 times too slowly. Both now run on time. This was decided from learning speed alone, without
  looking at any accuracy result.

Every result in the `results*/` folders was made **before** these rules.
