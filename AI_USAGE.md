# How AI tools were used

We used AI tools on this project and credit them here. This file is updated after each phase of work.
The team decides what to do, approves each phase, and is responsible for the result.

## Earlier work

The git history doesn't say which AI tools, if any, were used before 22 December 2026.
**Team to complete:** tool, what it was used for, and who checked it.

## Phase 1: solid base (22 December 2026)

**Tool:** Claude (Anthropic). Claude wrote the patch; Claude Code (Claude Opus 5.6) reviewed, tested and extended it.

### Claude in chat
Also reviewed our results, researched existing tools, drafted the submission and made the demo page.

### Written by Claude: `prodrome-backend.patch`
- Live clock: 30-second windows were counted as 5 minutes each.
- Temperature was ignored when only one TMP117 was fitted.
- `prodrome-app --live` stopped with an error unless a file name was given.
- A bed whose recorder had stopped still showed OK.
- Web server: access key for other devices, protection against other websites, clearer errors, caching.
- `tests/test_backend.py`.

The patch had only been tested with a NumPy stand-in for PyTorch.

### Reviewed and changed by Claude Code
- Reproduced each bug on the old code, then checked the patch with real PyTorch and in a browser.
- Dashboard: a status it doesn't recognise is now a warning, never OK.
- New **NO SIGNAL** status when no sensor gives a usable reading. It also reaches the handover note and the Care tab.
- The gateway keeps only the history the model uses, so memory stays flat on long runs.
- Charts and tabs work when a live bed has only one record.
- "Simulated data" labels: removed from real live beds, kept on simulated beds and on the simulated patch.
- Fixed two faults in the patch: access keys with unusual characters locked everyone out, and a malformed
  `Host` header crashed the request.
- Removed an unused import that was failing the lint check.
- Wrote `tests/test_lost_signal.py`, `tests/test_ui_logic.py`, extra tests in `tests/test_backend.py`, and this file.

### What this testing does not show
Everything used simulated sensor readings. Nothing was run on a Jetson, a real sensor, a volunteer or a patient.
No model was trained and no accuracy result changed.

## Phase 2: data audit (22 December 2026)

**Tool:** Claude Code (Claude Opus 5.6). The team chose the problems to fix; Claude found two more while testing.

- Wrote `DATA_RULES.md` before counting affected patients, then changed the code to follow it.
- Repeated hourly values now count once in the personal baseline and drift score. Claude's first version of this fix made
  both about 12 times too slow on hourly data; the team's review caught it, and both now run on time.
- Hourly summaries, Challenge 2019 rows and lab results can't be used before they could have been known.
- One rule for onsets after the observed record, applied to every method.
- Challenge 2019 time windows for the eICU and MIMIC-IV labels.
- Splits by person, a check that a saved model is tested on the right split, and equal pretraining in comparisons.
- Found and fixed: labels written on hours after the record had ended, and a merge tool that failed on Windows paths.
- **NO SIGNAL** within about 90 seconds in continuous recording.
- Removed plans to use credentialed data.
- Marked the early real-data accuracy numbers as no longer valid in the README.
- Updated `DEMO_VIDEO.md` so the script no longer uses those numbers and says which results are simulated.
- Wrote `tests/test_data_rules.py` and a draft `PHASE3_PLAN.md`.

Claude downloaded the open Challenge 2019, eICU demo and MIMIC-IV demo files to count affected patients, using the old
and new code. No model was trained for a result, and no saved result was changed.
