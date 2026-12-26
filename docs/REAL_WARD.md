# The six real patients in the Ward

Written on 24 December 2026, before anyone looked at which patients the rule picks or how any score does on them.

## How they are picked

1. Start from the Challenge 2019 **validation** list in `PHASE3_PLAN.md`. Never the training patients, never the locked final test.
2. Two groups: patients whose sepsis began at hour 12 or later and inside the first 72 hours, and patients who never got sepsis and have
   at least 24 hours of records. The hour limits only make sure there is something to replay.
3. Sort each group by patient number, shuffle it with the fixed seed 20261224, and take the first 3 of each.
4. Shuffle the six with the same seed and call them Bed 1 to Bed 6, so a bed's number says nothing about who got sepsis.

Nobody is swapped out, whatever the result. Missed patients, false alarms and gaps in the readings stay.

The replay starts paused at hour 12. When a record ends, that patient stays on screen, marked with the hour they left. With
fewer than 3 patients left, a button skips 6 hours ahead. The replay doesn't stop early, because sepsis can begin after that point
and a miss must stay visible.

## What the Ward shows

- **Only the past.** The server sends readings up to the replay hour and nothing later. When sepsis began is sent only once the replay has reached it.
- **Hourly readings.** One dot is one recorded value. Lines only join readings from hours next to each other. A missed hour is a gap.
- **Only what was recorded:** heart rate, breathing, oxygen, temperature and blood pressure. No camera, movement or finger temperature.
- **Prodrome's status, from version 1.** A simpler model (gradient boosting), trained on other real patients. Its alert setting, for about 0.5
  calls per patient per day, was chosen on training patients only. The model trained on simulated patients is never used here.
- **Misses and false alarms stay.** Patients are never swapped because Prodrome did badly on them.

## Where the status comes from

Connected on 24 December 2026, after the team approved the [validation results](../results_v2_validation/report.md).

| Status | When |
|---|---|
| ALERT (red) | Version 1's risk is at or above its alert level |
| NO RECENT READING | No ALERT, and heart rate, breathing or oxygen is more than 2 hours old, or a reading is impossible or frozen |
| No warning | None of these. If there was an ALERT earlier, the row says so |

- There is no REVIEW. It was tested on past records and caught fewer sepsis patients.
- An ALERT names the 2 or 3 readings that raised the risk most. On training patients the named readings mattered more than the others in 99% of
  4,000 ALERT hours. If those readings are old, the ALERT says so. The model still counts them for longer than the page shows them as current.
- NEWS2 is beside Prodrome's risk in the full chart, with a line at 5, its usual urgent level, so the two can be compared hour by hour.
- An ALERT here stays while the risk is high. In the results, a new call is counted at most every 8 hours unless the risk clearly rises.

**Without the model file.** The model is made from patient records, so it isn't on GitHub. A computer that has the dataset but not the model shows
NEWS2's status instead ([Royal College of Physicians, 2017](https://www.rcp.ac.uk/resources/national-early-warning-score-news-2/)): URGENT from 7,
CHECK SOON at 5 or 6 or when one reading scores 3. The page says so.

The first status in this table that anyone has decides who fills the screen: up to two URGENT patients, or else one patient. The others wait at
the edge in bed order. Two patients with the same red or amber status change places in the centre only when the other's risk is clearly higher (odds
1.5 times, or 2 NEWS2 points), so nearly equal patients don't jump around every hour.

"Up from 24 an hour ago" is said only when a reading is further outside its usual range than at any time in the last 6 hours.

A missing reading adds nothing to the score, and this dataset doesn't record whether patients were awake and alert, so the score can read low.
A reading's "usual range" is the range that scores 0 in NEWS2. It is the same for the sentence, the box and the shaded band.

## What the page shows of the AI

Added on 25 December 2026. It changes no status, setting or model. Everything is worked out by version 1 itself.

- **Dark blue means the AI.** Its risk is in a dark blue strip on every card and across the top of the Patient page. Readings are coloured and statuses are red or amber.
- **What moved the risk.** The risk is worked out again as if one reading had been usual all along, for each of the four readings. This is shown at every hour.
  The check above (99%) was done on ALERT hours only, so at other hours it says what the model does, not that the reasons were checked.
- **Five models vote.** The five are the same recipe trained with different random starts. Their average is the risk.
- **Try it.** Changes this hour's readings and asks the same model again. Nothing is saved, and the patient's record and status don't change.
- After sepsis begins, none of this is shown.

## Privacy

The readings stay on the computer that has the dataset. Patient numbers never leave the server. Never commit them, or a screenshot of a patient.
