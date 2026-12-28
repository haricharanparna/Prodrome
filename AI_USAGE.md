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
- Updated `DEMO_VIDEO.md` so the script no longer uses those numbers and says which results are simulated. The script has since been removed from the repository.
- Wrote `tests/test_data_rules.py` and a draft `PHASE3_PLAN.md`.

Claude downloaded the open Challenge 2019, eICU demo and MIMIC-IV demo files to count affected patients, using the old
and new code. No model was trained for a result, and no saved result was changed.

## Phase 3, Part A: plan and preparation (22 December 2026)

**Tool:** Claude Code (Claude Opus 5.6). The team set the questions, the comparisons, the locked final test and the rule that
REVIEWs count as workload. Claude proposed the details below, for the team to check before training.

- Dropped the old multi-hospital model. Its patient list is unknown. It wasn't loaded, tuned from or reported, and nothing from
  it was used.
- Split the patients (`prodrome/phase3/split.py`), chose the final test sizes from the precision needed, and locked the final
  test. Making the split opened every patient's file, but used only length of stay, first vital sign time and onset.
- Wrote `PHASE3_PLAN.md`. Claude chose the two alternatives to the 18 bpm limit, NEWS2 at 5 or more as the comparison, counting
  only ALERTs as detection, the 0.01 AUROC margin and the extra same-size training set.
- Wrote the training code (pieces, checkpoints, resuming), the measures, the decision rules, the Colab notebook and
  `tests/test_phase3.py`. Small changes to `model.py`, `baseline.py` and the dataset loaders support this.
- Found while preparing: Challenge 2019 doesn't record consciousness, so NEWS2 can't use it; and `prodrome-train` would call
  every hour of hourly ICU data "poor signal". Phase 3 uses its own signal check. `prodrome-train` is unchanged.

**Not done:** no network was trained for a result, no validation result was looked at, and the final test wasn't opened. The
timing run used throwaway networks on 1,200 training patients. The notebook hasn't been run on a real GPU.

## Dashboard upgrade (23 December 2026)

**Tool:** Claude Code (Claude Opus 5.6). The team chose the features, the five tabs, the qSOFA cutoff and the rule that a check never
lowers an ALERT. Claude wrote the code, the wording and the tests.

- Cut the 12 tabs to 5 and moved the simulated-patient form behind a **Demo patient** button.
- **What changed**, **Check one thing** and the ward priority list (`prodrome/bedside.py`, `prodrome/server.py`, `prodrome/ui/index.html`).
- Claude chose these details, for the team to check: half-hour averages, 1.5 standard deviations as "changed", 15 minutes as a missing
  sensor, the ward order, the sensor instructions, and still asking for a clinician if there was an ALERT in the last 4 hours.
- Missing or rejected vital signs say "no reading". Recordings save outside the project folder.
- Fixed older faults found while testing: charts grew taller on screens with display scaling, clicks could be lost during a replay,
  and some pages were too wide on a phone.
- Short README, guides moved to `docs/`, and new tests: `tests/test_bedside.py`, `tests/test_docs.py` and more in `tests/test_ui_logic.py`.

**Not done:** no model was trained, no result changed and the final test wasn't opened. "Check one thing" is a prototype rule: no
clinician has reviewed it, and it was only tried on simulated patients. Nothing was run on real sensors or a Jetson.

## Redesign and real records (23 December 2026)

**Tool:** Claude Code (Claude Opus 5.6). The team asked for a finished backend, as much real data as possible, a new colour scheme and
page transitions. Claude chose the design and wrote the code, the wording and the tests.

- **Real ICU records** in the Ward tab (`prodrome/records.py`): Challenge 2019 training patients and the eICU demo. No Prodrome risk is
  shown for them. Final test patients are refused, and nothing opens unless the patient lists match the committed checksums.
- MIMIC-IV demo patients are left out, because they may overlap with Challenge hospital A and so with the final test.
- Claude chose: no score when fewer than 3 of 5 vital signs are known, and other missing values count as normal, as in the Phase 3 plan.
- A system status card in Settings, and new tests in `tests/test_records.py`.
- New look: neutral page, with red, amber and green used only for status. The page is now three files: `index.html`, `app.css` and `app.js`.
- Short transitions between pages, which follow the "reduce motion" setting. No 21st.dev components were used.

**Not done:** no model was trained, no accuracy was measured on the real records and the final test wasn't opened.

## Simpler pages and a new user guide (23 December 2026)

**Tool:** Claude Code (Claude Opus 5.6). The team said the site was confusing and asked for clearer pages, better cards, a more detailed user
guide and less clutter. Claude chose the layout and wrote the code and the wording.

- Each page now starts with one question or one next step. Technical detail is in sections that open when needed.
- Bed cards are grouped by what to do. Vital signs say "higher than usual" instead of standard deviations: under 1.5 is "usual", 1.5 to 2.5
  "a little", 2.5 to 4 plain, and 4 or more "much". Claude chose these limits, for the team to check.
- OK is described as "no warning right now", because a bed can be OK while one vital sign is far from normal.
- Added a welcome box, in-app help with a word list, and a rewritten `docs/MANUAL.md`.
- Removed from the pages: the chance-of-onset figures and time bands (the handover note keeps the 6-hour chance), the onset timeline picture, the second fairness chart, the hospital filter for real
  records, and the About feature cards. The model still calculates everything it did before.

**Not done:** no model was trained, no result changed and the final test wasn't opened. No first-time user or clinician has tried the new pages.

## New colours and menu (23 December 2026)

**Tool:** Claude Code (Claude Opus 5.6) with Figma. The team asked for a better colour scheme made in Figma, an evenly filled menu and a quieter
simulated-data label.

- Claude drew three schemes in Figma and chose "Harbor blue": a navy frame with blue controls, in light and dark.
- The simulated-data notice moved from the top of each page to small print at the bottom. Accuracy results still say that they come from
  simulated patients. A bed with real sensors and the real records still have a label in the header.

## Ward board and bedside monitor (23 December 2026)

**Tool:** Claude Code (Claude Opus 5.6) with Figma. The team rejected the navy design because it looked AI-made, and wrote the new direction: a ward
whiteboard, a black bedside monitor, no cards, and set colours and font. Claude drew it and one alternative in Figma, the team chose the ward board,
and Claude wrote the code, the wording and the tests. This replaces the look described in the sections above.

- The font is Atkinson Hyperlegible, with its Mono version for numbers (SIL Open Font License, copies in `prodrome/ui/fonts`). It works offline.
- **The demo no longer uses a finger temperature**, because that sensor isn't in the parts list. The model and alert level weren't changed. Bed 4
  still alerts at 14.3 h. Bed 5 moved from 14.2 to 14.5 h, Bed 6 from 3.6 to 11.3 h, and Bed 2, which never gets sepsis, from 11.7 to 18.8 h. The
  results on the Evidence page come from the earlier simulated test and weren't measured again.
- Claude chose these rules, for the team to check: "outside normal" is more than 2 standard deviations from this patient's own mean. An OK bed says
  to check the oxygen when it is below that range, or 91% or less (83% or less with COPD), the levels that score 3 in NEWS2.
- The server now also sends each patient's normal range and the font files. The compact sidebar setting is gone because there is no sidebar.

**Not done:** no model was trained, no result changed and the final test wasn't opened. No clinician or first-time user has tried the new pages.

## Monitor-style pages and one rule for "normal" (23 December 2026)

**Tool:** Claude Code (Claude Opus 5.6). The team rejected parts of the ward board (tall rows, green bar, long sentences, the font) and wrote the new
direction: build every page around the black monitor. Claude wrote the code, the wording and the tests. This replaces the look described above.

- Ward and Patient are black with monitor colours. Care, Evidence and Settings are plain white, or black in dark mode.
- The font is IBM Plex Sans (SIL Open Font License, copy in `prodrome/ui/fonts`), taken from IBM's own GitHub repository. Atkinson was removed.
- **Fixed a contradiction:** the sentence could call a value high while the box and the shaded range said it was normal. All three now use one
  range from `prodrome/bedside.py`: this patient's mean plus or minus 2 standard deviations. Distances are measured from the edge of that range.
  This replaces the 1.5 standard deviations used before for "changed". The sentence covers only the four vital signs on the monitor.
- The server also sends a short line for each bed and 12 hours of heart rate and breathing, and can show the ward at a chosen hour.
- The demo opens at 25.8 h, chosen because ALERT, REVIEW and OK all appear then. In the demo the checklist clock starts when it is opened.
- Evidence now shows where NEWS2 did better: fewer false alarms and no REVIEWs. The numbers are from the same earlier simulated test.

**Not done:** no model was trained, no result changed and the final test wasn't opened. No clinician or first-time user has tried the new pages.

## Home page and app finish (23 December 2026)

**Tool:** Claude Code (Claude Opus 5.6), from the team's written direction. Claude wrote the code, the wording and the tests.

- An earlier version showed a whole patient in a bed. The team turned it down, and it was removed.
- The hand is a drawing, not a scan of anyone. Its shape comes from Blender's Human Base Meshes (CC0, blender.org/download/demo-files).
  `web/hand_shape.py` lays it palm down, bends the fingers and adds skin creases. `web/make_hand.py` adds the sheet and sensors, works out light and shadow with Blender, and saves points.
- The sensor boards use the makers' outer sizes. The small parts on them were placed by Claude to look right, and were not checked against the makers' drawings.
- Bed 4's saved output gives the readings and the pace of the pulse. The path of the green light through the hand is a drawing.
- Made with React, Motion, Tailwind, Vite and Three.js (all MIT licence). Headlines use Archivo (SIL Open Font License).

- The page was rebuilt on 24 December 2026. It opens in a bloodstream (`web/src/blood.ts`), then has short sections: signals, the kit, why, how it works, one night, results and limits.
  The clean layout, floating menu and big numbers were inspired by the CryoCore Lunar Systems site. The code, story and drawings are Prodrome's own.
- The cells, bacteria and vessel are drawings. "1 in 5 deaths worldwide" is the World Health Organization's figure from 2017 data, and the page links to it.
- "One night" draws Bed 4's saved output. `web/save_beds.py` writes it, and no reading is changed.
- AI also wrote the 3D kit (`web/src/kit.ts`) and the moving pictures behind the sections (`web/src/scenes.tsx`). The kit is a drawing of the planned hardware, not a wiring guide. The team still needs to check it against the real parts.
- The opening can be played with: hold the first cell to start, push the cells with the pointer and tap the germs. It is an illustration, not a model of how infection or immune cells behave. The heart valve, the vessel and the camera effects (`web/src/lens.ts`) are drawn in code and are not to scale.
- The home page's sounds (`web/src/sound.tsx`) are made in code, with no recordings. The heartbeat is a drawing in sound, not a recording of a patient. AI checked timing and loudness by measurement; the team still needs to listen to it.
- The results on the home page are the real-patient validation results, each beside its luck number. A test checks that they match `results_v2_validation/luck_all.json`.
- No model was trained, the alert threshold is unchanged, and the final test wasn't opened.
- The team approved the hand. The new opening and the new sections still need the team's review.

**Rules Claude chose, for the team to check**
- A bed with no pulse, breathing or temperature reading says CHECK SENSOR instead of OK, and comes after beds with no signal.
- A bed's message names the reading with the most NEWS2 points, then the one furthest outside the patient's normal.
- Once an ALERT has lasted an hour, the handover note says how long it has lasted instead of the 6-hour chance. It never uses the known onset time to decide this.
- Alert history uses only readings up to the chosen time.
- Care, Evidence and Settings now start light. Dark is still a choice.

**Problem found on the way:** when a request was too big, the server could close the connection before its error message arrived. It now reads the rest first. That test passed
200 times in a row with the computer busy.

## Real-data validation run (24 December 2026)

**Tool:** Claude Code (Claude Opus 5.6), from the team's written instructions. Claude wrote the plan change, code, tests and report. The plan change was pushed before any training.

- Logistic regression and gradient boosting were trained on this laptop on real past ICU records. No network was trained, and the final test wasn't opened.
- The results are in [results_real_validation/report.md](results_real_validation/report.md). They are validation results, not final results. "Prodrome" there is gradient boosting, not our network.
- **What didn't work:** no version of the personal baseline was clearly better than none, the lead over NEWS2 is not clear, and the best settings never say REVIEW. The blood pressure question had too few cases to answer.
- **Added after seeing the results:** the luck check (`prodrome/phase3/luck.py`). It changes no choice.
- Checked by Claude: shuffled labels, records cut short, onsets against the raw files, and the main numbers recomputed with separate code. No person has checked them yet.
- The number of leaves in gradient boosting, the model type and the baseline version were chosen on the same validation patients, so the scores may still be slightly flattering.
- The team accepted these validation results on 24 December 2026 and dropped the personal baseline.
- **Also added after seeing the results:** three more looks with the saved predictions ([extra.md](results_real_validation/extra.md), `prodrome/phase3/extra.py`). Nothing was trained.

## Version 2 of the simple model (24 December 2026)

**Tool:** Claude Code (Claude Opus 5.6), from the team's written instructions. Claude wrote the plan's wording, the code, tests and report. The plan was pushed before training,
and its later additions (sections 9b and 9c) before any comparison was calculated.

- Trained on this laptop on real past ICU records, with 5-fold cross-validation and one validation run. The final test wasn't opened.
- The results are in [results_v2_validation/report.md](results_v2_validation/report.md). They are not final results.
- **What didn't work:** version 2 wasn't clearly better, so version 1 stays. REVIEW caught far fewer sepsis patients, so it stays off.
- **A planned check failed:** one of three shuffled-label runs was outside its limits. Claude looked for the cause after seeing the results and found a harmless one. The report explains it.
- The team approved these results on 24 December 2026: version 1 is used for past patients and the final test. No clinician has reviewed them.
- **Added afterwards** ([after.md](results_v2_validation/after.md)): a luck check at three workloads, version 1's explanation check, the sensor check, and three models for the live bed. None changed a choice.
- **What they showed:** at NEWS2's workload, better alarm timing mostly spreads alarms over more patients. No small live bed model is clearly better than NEWS2.

## Ward: one patient at a time (24 December 2026)

Claude Code built version B of three pictures the team chose from. It replaces the rows. The team chose the version, the rule that two urgent
patients share the screen, and that a new urgent patient is always announced.

Chosen by the AI, for the team to check:

- Who fills the screen: up to two URGENT patients, or else the first CHECK SOON, or else the first with no recent reading, or else an OK bed whose
  oxygen is low. With none of these, all six are shown together.
- The other patients stay in bed order at the edge, so they are easy to find.
- "Up from 24 an hour ago" appears only for a rise or fall of at least 10 (heart rate, blood pressure), 4 (breathing), 2 (oxygen) or 0.5
  (temperature) that is further outside the range than any reading in the last 6 hours.
- "No one needs help right now" became "No warnings right now", because NEWS2 can miss a patient who is getting sepsis.

No clinician has reviewed it.

## Patient, Care, Evidence and Settings matched to the Ward (24 December 2026)

Claude Code rebuilt these four pages to the team's written instructions: one large name and one instruction, a pointer to the exact reading, one
checklist step at a time, one mark per tested patient, and the patient's line carried from page to page.

Chosen by the AI, for the team to check:

- Care can skip a step as well as finish it, and lets people practise when there is no warning.
- Evidence shows the 14,933 locked final test patients as hollow squares until a result is approved. A fourth group, "left alone", holds
  patients with no sepsis and no flag, so that every patient has a mark.
- The simulated results moved into a section that opens on click, still labelled simulated.

No clinician has reviewed these pages.

Later the same day, on the team's instructions, Evidence and Settings also start black, with Light as a choice. Everyone is moved to black once,
because the earlier light setting was saved without being chosen. The bed in the centre of the Ward now always has the biggest name.

## Prodrome's real-record model in the Ward, and the live bed (24 December 2026)

Claude Code did this to the team's written instructions, after the team approved the version 2 results.

- **Checks first:** a luck check at all three settings, one more comparison in the final test plan, version 2's inputs for live beds, and an
  explanation check for version 1. No live bed result had been seen when the live bed inputs were changed.
- **Ward:** version 1 decides the status of the six past patients. Its setting was chosen on training patients. NEWS2 is beside it in the full chart.
- **REVIEW and the personal baseline** are no longer described as strengths, because neither helped on real records.
- **Live bed:** the Jetson sends vital signs over an encrypted link and the laptop runs the AI (`link.py`, `live_bed.py`).

Chosen by the AI, for the team to check:

- An ALERT in the Ward stays while the risk is at the alert level. A bed moves ahead of another only when its odds are 1.5 times higher.
- An ALERT that rests on readings more than 2 hours old says so.
- A live sensor counts as silent after 15 minutes. The chest sensor must have a reading within 30 minutes of the thermometer reading to be corrected.
- When the readings behind a live ALERT run out, the ALERT stays for 8 hours.
- Simulated and real readings never share the live bed: a change from one to the other starts it again.

Tested with a pretend Jetson only. The models are trained on hourly ICU records, and nothing here has been tried with real sensors, on a real Jetson
or on a person. No clinician has reviewed it.
## Research pages (24 December 2026)

**Tool:** Claude Code (Claude Opus 5.6), from the team's written feature specification. Claude wrote the code, pages, tests and guides.

- Built the pages under **Research** and the `prodrome-lab` command. [docs/FEATURES.md](docs/FEATURES.md) lists what is built and what isn't.
- The app's networks weren't trained again, no alert setting was changed, and the final test wasn't opened. Everything uses simulated patients.
- **Safety gap found and fixed:** the live gateway accepted impossible readings, such as a heart rate of 900. It now drops them.
- **What the pages show against us:** on simulated patients, simpler models score about as well as the transformers, and the networks lean heavily on the slow drift score.
- **Added later the same day:** accounts, roles, access record, encryption, automatic deletion, several live beds, baseline restart, live drift check, model versions, linked live records, spreadsheets, notification choices, a test of simple models on your own table, encrypted raw recordings, accounts managed in the app, and training a new model from the Research Laboratory.
- **Ingredients removed and trained again:** without the personal baseline, small networks scored AUROC 0.873 against 0.895 with it on 80 simulated patients. The difference (0.022, 95% interval -0.020 to 0.066) is not clear. These networks are only for the comparison. The app's model is unchanged.
- The sign-in and encryption were written and tested by Claude. **Nobody with security training has reviewed them.**
- The papers were found and their details checked by Claude against Crossref or PubMed. The comparison with other work is a short search. **The team should read the papers before using any claim.**
- Choices Claude made, for the team to check: the group sizes needed before a fairness gap is flagged, the drift cutoffs (0.1 and 0.25), and the simulated courses (fast, slow, recovery, not sepsis).

## One final app (24 December 2026)

Claude Code did this on the branch `final-app`, to the team's written instructions. The AI model, its settings and the final test weren't touched.

- **Ward:** a patient with no Prodrome ALERT but a NEWS2 of 5 or more, or one reading that scores 3, now says CHECK PATIENT. It never counts as a
  Prodrome catch. After sepsis begins, the bed says when, and whether an ALERT came first. Search, filters, comparing two patients, events and
  totals are behind one Tools button.
- **Hari's research pages** were merged by hand and restyled to match the app. [The checklist](docs/FEATURE_CHECKLIST.md) lists every feature.
- **Real-patient results:** ROC, precision-recall and calibration charts and fairness by age and sex, from the saved validation scores.
- **Added:** guided tour, research backup, roadmap, a model card for version 1, and tests that the research pages can't open the final test or
  change the chosen model.
- **Home page:** shorter, with Listen, Score and Warn, real validation results beside their luck numbers, "3.3 hours" for one simulated patient, no
  red backgrounds, and sound off until someone turns it on.
- **Hari's newest home page** (heart valve, blood vessel, cells you can push, new kit and scenes) was merged in by hand. Claude made its dark red
  backgrounds and vessel walls black and grey, kept the four vital-sign colours, cut its opening from 9 screens to 4, and kept the corrected claims.
- **Ward, second pass (25 December 2026):** ALERT and REVIEW are solid labels, all six patients fit on a phone, the time slider shows hours, an ALERT
  that rests on old readings shows when the last one was, and the patients are read when the server starts, so the Ward opens at once.
- **Hari's newest pages (25 December 2026)** were merged in by hand. Kept: search, sortable tables, charts whose lines can be hidden, a Command Center
  that plays, and a home page that plays as a film with title cards, new lighting and new sounds. Changed: Hari's red theme is black, grey and
  white here, because red only means ALERT, and the title cards show only in the film, so the page stays about 22 screens long.
- **Bug found and fixed:** two scripts used the same function name, so a live bed's change to ALERT wasn't announced by sound, voice or screen
  reader. A test now stops any name from being used twice.

Chosen by the AI, for the team to check:

- An ALERT counts as "before sepsis" in the Ward only if it came in the 12 hours before, the same rule as the results.
- Fairness age groups are under 50, 50 to 64, 65 to 79, and 80 or older.
- The home page shows results at two settings: about 0.5 calls a day, and NEWS2's usual workload.

## Version 3: blood pressure and blood tests (25 December 2026)

**Tool:** Claude Code (Claude Opus 5.6). The team asked for a better AI. Claude wrote [the plan](VERSION3_PLAN.md) before training, then the code, the tests and [the report](results_v3_validation/report.md).

- Trained on this laptop on the same training patients. Validation was run once. The final test wasn't opened.
- **What didn't work:** the first check on the AI's reasons failed (86%, limit 90%), and a second rule passed on other patients (96%). Two corrections that make the AI react sensibly to blood tests
  (sets S and T) lost too much accuracy, so the fault stays and the app says so.
- **For the team to decide:** the final test plan still names version 1. No clinician has reviewed versions 3 and 4.
- Claude also added the demo pack, the blood test panel, the tablet layout and [the tryout sheet](docs/TRYOUT.md), and fixed a list in Find or compare that was always blank.

## Version 4: the blood test fault corrected (26 December 2026)

**Tool:** Claude Code (Claude Opus 5.6). The team asked for a higher score. Claude wrote [the plan](VERSION4_PLAN.md) before training, then the code, the tests and [the report](results_v4_validation/report.md).

- Eight models and seven averages were tried on the training patients, and all are listed. Validation was run once. The final test wasn't opened.
- The first run of the comparison on the training folds stopped with a naming error before showing any result. It was fixed and run again. The model didn't change.
- Claude also installed the project from scratch in an empty folder, and rewrote the Ward page shown when there are no patient records.

## The intro's timeline, and a new Research section (26 December 2026)

**Tool:** Claude Code (Claude Opus 5.6). The team chose the ideas: a blood-stream timeline, a film that stops at the end, a sidebar with groups, and more to click. Claude wrote the code and tests.

- New pages: Watch the AI think, and Spot the sepsis. Both use the Ward's real past patients and the Ward's own model. No model was trained or changed.
- Claude's first text said each of the five models learned from different patients. That was wrong, and was corrected before use: each used a different random sample of hours from the same patients.

## A tidier Ward, a user guide and more Research pages (26 December 2026)

**Tool:** Claude Code (Claude Opus 5.6). The team asked for each change. Claude wrote the code and the text.

- The team asked for "SI" in place of "AI" in the app, as the Presidential SI Challenge does. This file keeps "AI" because it is about the tools we used.
- New pages: User guide, What sepsis is, What it does well, NEWS2 and the SI, SI against the hospital score, What it reads, How it got better, and Works for different people.
- The team asked for the strengths first. The limits are still in Evidence, in Safety and Governance, and linked under the new results. Every result on these pages is worked out from the saved
  validation totals. No model was trained or changed, and the final test wasn't opened.
- The Patient tab now opens a patient from All records too, and the second dataset loads about three times faster with the same output.

## Checking our own claims (26 December 2026)

**Tool:** Claude Code (Claude Opus 5.6). The team asked for the honesty and the software to be as good as they can be. Claude looked for mistakes, including its own.

- **Corrected:** Claude had written that none of the patients from the two hospitals were used to train the model. The model learned from other patients at the same two hospitals, and the page now says so.
- **Corrected:** "beats NEWS2 in 6 of 6 groups" left out that the ranges overlap in most of them. It now says the gaps could be luck.
- New page: How sure are we? It decides "clear" or "not clear" from each saved range. New tests compare the numbers in the README and the demonstration with the result files.
- The server refuses deeply nested data cleanly, and pages tell the browser not to load or send anything outside this computer.

The team also asked for a more dramatic opening and better sound. Claude rewrote the sounds (drums, strings, a soft choir and piano-like notes, still made in the browser with no files) and added the dark start, the film bars and the blackout before the name. Claude can't hear, so it checked loudness by measurement; the team should listen.

The team asked for a stronger SI. Claude tested version 4 at hospitals it never learned from, wrote each plan before its test, found and corrected a loading mistake of its own (missing temperatures), and kept the results that went against us. A logistic regression was tried as an extra model and dropped. The app's model did not change.

The team agreed to open the locked patients. Claude wrote the plan and the code first, rehearsed on the validation patients, and ran the final test once. The result is published in full, with the parts that aren't clear. Nothing about the model changed afterwards.

The team said the Ward still looked bad. Claude replaced it with six bed tiles and one large panel, and removed the old cards, list and styles.

A teammate wanted the SI to stand out more. Claude gave it a navy band with its risk, reason and five votes, and a navy strip on every bed. It also found that the page could say "raising an ALERT" an hour too early, and corrected it.

The team asked for the look of a real nurse or doctor app. Claude changed the tiles to a patient list with every vital sign in columns, and the chosen patient's chart under it.

The team asked for Research to be reachable everywhere, with common questions in Help and Research. Claude added the menu tab, the page links and the questions, using the numbers in results_final/report.md.

The team asked for a more professional Ward. Claude added when each warning was raised, a small line of the SI's recent risk, the usual ranges in numbers, and a pointer that reads every vital sign at one hour.

The team liked NEWS2 and the SI risk most and asked for a more interactive Ward. Claude added sorting by either score and a view that compares the two over time, with what is behind each one.

The team asked for everything about the SI on its own page, like a museum. Claude moved those pages out of Research and added rooms for the clues, the 4,000 trees, the alert line, the reasons and the SI's jobs. The rooms run the Ward's own model, and tests check that the trees add up to the Ward's risk.

The team asked for an About page like a museum exhibit. Claude built the gallery. The team writes its own words and adds its own photos. Claude also drew six logo ideas (docs/logos) for the team to choose from. Claude later drew the final logo (docs/logos/prodrome-icon.svg), and the team chose to use it across the app.

The team then asked for the museum theme to go. Claude renamed the page "How the SI works", gave its steps named tabs and removed the opening doors. The interactive parts didn't change.

The team reported that the compare view was broken and asked for a Ward doctors would use. Claude found two styles sharing one name, fixed it, and added blood tests and "Mark as seen" to the Ward. The typical adult ranges came from Claude's general knowledge, so a clinician should check them.

Claude then added how far back the chart goes, a line where each ALERT was raised, the change over 4 hours, and "Next unseen" to the Ward.

Claude then made the Ward lead with Prodrome and moved NEWS2 to the background, and went through every page to find and fix layout bugs.

Claude then put the final test on real past patients in the intro, and relabelled computer-made patients as example, practice or demo patients.

Claude then added a Research page comparing Prodrome with NEWS2, qSOFA and SIRS, using saved results on the same past patients.

Claude then built the Ask the SI helper: it wrote the example questions, the answers and the test questions, and trained five small neural networks on them (`prodrome/helper.py`). On 151 questions kept out of training it got 136 right, 3 wrong, and said "not sure" to 12. The team should read every answer. It was trained four times. After each round the old test questions became training examples and Claude wrote new ones, so scores from different rounds can't be compared directly. For the last round, Claude tried about 190 designs and picked one using only training questions left out in turn. On the same 151 questions, the round before it got 117 right and 4 wrong. Claude also grouped the SI pages into six steps and reworded the results without the word luck.

The team changed the bedside computer from a Jetson Nano to a Raspberry Pi 3, after the Jetson would not finish starting up. Claude rewrote the camera and pin code for the Pi and changed the guides. The Pi starts, but none of this has been tried with real sensors yet. The kit uses a USB webcam in place of the Raspberry Pi camera. Claude also changed the website for a US audience: temperatures in °F, and US sepsis numbers read from the CDC's page.

Before submission (27 December 2026), the team ran the webcam on its Raspberry Pi 3 for the first time: it read 64 beats a minute when they counted 60. Claude updated every page that said nothing had been tried on real hardware, replaced the empty photo frames with drawings, taught the helper the words Raspberry Pi and webcam without training it again, and wrote a first draft of the project document for the team to rewrite.

Later that day Claude rehearsed the demo video on the running app. It fixed a fault that could leave the Ward blank on a busy computer, and gave the helper a short list of checked answers, found by key words, for when its networks aren't sure. The helper's score of 136 right doesn't count those.

The team found that scrolling the intro skipped scenes. Claude limited the speed of the wheel and trackpad there, so one hard flick moves about one scene.

That evening the team soldered the LIS3DH movement sensor and the TMP117 temperature sensor and wired both to the Raspberry Pi 3 through a breadboard. Claude gave the steps. The Pi finds both, and the LIS3DH read 1.03 g lying still. The team asked for a Sepsis check page, and Claude built it (`prodrome/ui/check.js`): it joins NEWS2 points and the CDC list of signs with a simple rule. It uses no trained model, and the rule has not been tested on patients.

The team asked for a 3D-printed stand for the kit and gave the ideas: a tilted stand with an oximeter pocket, screw holes, a wire bridge with the logo and a carry handle. Claude designed the print files. Claude also updated the hardware parts of the project document, the video plan and the practice answers for judges.

**27 December, opening page wording.** The "Learn" and "Compare" lines said the SI learns what is normal for each patient. That did not improve detection on real records, and the final test did not use it. Claude replaced both with "Score. Five SI models turn the latest readings into one sepsis risk.", at the team's request.
