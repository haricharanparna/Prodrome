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
fewer than 3 patients left, a button skips 6 hours ahead. The replay doesn't stop early, because one patient's sepsis begins after that point
and must stay visible.

## What the Ward shows

- **Only the past.** The server sends readings up to the replay hour and nothing later. When sepsis began is sent only once the replay has reached it.
- **Hourly readings.** One dot is one recorded value. Lines only join readings from hours next to each other. A missed hour is a gap.
- **Only what was recorded:** heart rate, breathing, oxygen, temperature and blood pressure. No camera, movement or finger temperature.
- **Risk not ready yet.** Prodrome's risk is not shown until a model trained on real patients is connected, with settings that were not chosen on
  these patients. The model trained on simulated patients is never used here.

## Where the status comes from until then

From NEWS2, the hospital warning score ([Royal College of Physicians, 2017](https://www.rcp.ac.uk/resources/national-early-warning-score-news-2/)),
worked out from the same readings. It is not a Prodrome ALERT, and the page says so.

| Status | When |
|---|---|
| URGENT (red) | NEWS2 is 7 or more |
| CHECK SOON (amber) | NEWS2 is 5 or 6, or one reading alone scores 3 |
| NO RECENT READING | No heart rate, breathing or oxygen for more than 2 hours, no blood pressure for more than 4, or no temperature for more than 8 |
| No warning | None of these |

The first status in this table that anyone has decides who fills the screen: up to two URGENT patients, or else one patient. The others wait at
the edge in bed order. Two patients with the same red or amber status change places in the centre only when the other scores at least 2 points
more, so nearly equal patients don't jump around every hour.

"Up from 24 an hour ago" is said only when a reading is further outside its usual range than at any time in the last 6 hours.

A missing reading adds nothing to the score, and this dataset doesn't record whether patients were awake and alert, so the score can read low.
A reading's "usual range" is the range that scores 0 in NEWS2. It is the same for the sentence, the box and the shaded band.

## Privacy

The readings stay on the computer that has the dataset. Patient numbers never leave the server. Never commit them, or a screenshot of a patient.
