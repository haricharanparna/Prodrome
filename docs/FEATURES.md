# Feature specification: what is built

This lists every part of the team's feature specification and says plainly what works, what works partly and what isn't built.
Open the research pages with **Research** in the app, or go to `/lab`. Every page says whether its numbers come from simulated or real past patients.
The [feature checklist](FEATURE_CHECKLIST.md) goes through them one by one, with how each was tested.

| Module | Built | Partly built or not built |
|---|---|---|
| Real-patient results | ROC, precision-recall and calibration charts, patients caught beside the luck check, fairness by age and sex, model card | From the one [final test](../results_final/report.md). The records hold no skin tone or race |
| Command Center | Census, statuses, urgency order, search, filter, sort, compare, rising risk, disagreement, missing readings, events, charts | Live beds beyond the first need `--bed NAME` on their recorder. Tested with simulated beds only |
| Patient Intelligence | The Patient page, personal and usual ranges, distance from normal, history, baseline restart on a live bed | A restart is refused during ALERT or REVIEW |
| The bedside SI (SI museum) | Step diagram, each network alone, disagreement, conformal limits, unfamiliar inputs, horizon, quiet time, ablations | These ablations hide an input. The Research Laboratory can train again without it |
| Research Laboratory | Experiments, 10 methods, intervals, curves, comparison, copy, reproduce, export, versions, training again without an ingredient, training a whole new model | A new model is saved as a version. The app never switches by itself |
| Fairness and Equity | 10 measures by skin tone, age, sex, conditions, medicines, signal quality and combinations; warnings; attempts to close gaps; four sets of sensors | Simulated patients only |
| Simulation Studio | Presets, custom patients, 8 courses, 9 sensor problems, play and pause, speed, comparison, 60 bodies, stress tests | |
| Dataset Explorer | Catalogue, CSV, JSON and Parquet checks, column matching, quality report, past patients, simple models tested on your own labelled table | Prodrome's networks are never run on it. Challenge 2019 files are refused, because final-test patients are locked |
| Hardware and Edge SI | This computer's processor, memory, storage and temperature; sensor states; speed of full, single, small and 8-bit models | Power is read only where the computer has a power chip. The Nano 2GB is thought to have none, so use a USB power meter. **Nothing here has been run on the Jetson yet** |
| Question the bedside SI (SI museum) | Exact Shapley values, pairs, agreement, missing sensors, memory length, noise, any past moment | The tests are on the model, not on real causes |
| Clinical Evidence | The Care page: notes, checklist, handover, scores, spreadsheets of alert history and readings | |
| Safety and Governance | Measures with their state, model fingerprint, failure list, generated safety report, delete everything, accounts with four roles, managed in the app, access record, encrypted connection and files, automatic deletion, model versions, linked live records | **All the protections are off until you turn them on. No security expert has reviewed them** |
| Model Monitoring | Input, missing-data and risk shifts, before and after, advice, a check on each live bed. It never retrains | The live check runs by itself every 10 minutes, once a bed has 6 hours of readings |
| SI Innovation Center | Checked references, comparison, question, gap, method cards | A first look, not a full literature review |
| Publication Center | Reports, model cards, notebook, guided demonstration, guided tour, full screen, Markdown, CSV, JSON, charts as SVG, PDF through Print | |
| Settings | Saving and loading settings, research backup and restore, system state, log, separate choices for ALERT, REVIEW, lost sensors, late checklist and computer notifications | |
| Developer Tools | `prodrome-lab`: run, reproduce, export, check data, check settings, doctor, tests | |

## Rules it follows

- Patient groups used for training or tuning can't be chosen as test groups.
- The true sepsis time is never given to the model. A test checks this.
- Readings that can't be real, such as a heart rate of 900, are dropped before the model sees them.
- No Prodrome risk is worked out for real patient records or for an uploaded table.
- Saved results can't be edited in the app. Only names and notes can.

Experiments, the notebook and the log are saved in `prodrome-lab` in your home folder. Set `PRODROME_LAB` to use another folder.

## What only the team can do

Run it on the real Jetson with the real sensors, measure its power, test it on people with approval, and have someone who knows security check the sign-in.
