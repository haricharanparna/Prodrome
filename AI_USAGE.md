# How AI tools were used

We used AI tools on this project and credit them here. This file is updated after each phase of work.
The team decides what to do, approves each phase, and is responsible for the result.

## Earlier work

The git history doesn't say which AI tools, if any, were used before 22 December 2026.
**Team to complete:** tool, what it was used for, and who checked it.

## Phase 1: solid base (22 December 2026)

**Tool:** Claude (Anthropic). Claude wrote the patch; Claude Code (Claude Opus 5.6) reviewed, tested and extended it.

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
