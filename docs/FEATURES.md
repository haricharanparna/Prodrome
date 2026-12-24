# Feature specification: what is built

This lists every part of the team's feature specification and says plainly what works, what works partly and what isn't built.
Open the research pages with **Research** in the app, or go to `/lab`. Everything there uses simulated patients unless it says otherwise.

| Module | Built | Partly built or not built |
|---|---|---|
| Command Center | Census, statuses, urgency order, search, filter, sort, compare, rising risk, disagreement, missing readings, events, charts | Six simulated beds and one live bed, not many live beds |
| Patient Intelligence | The Patient page, personal and usual ranges, distance from normal, history | No button to reset or recalibrate a baseline |
| SI Intelligence Engine | Step diagram, each network alone, disagreement, conformal limits, unfamiliar inputs, horizon, quiet time, ablations | Ablations hide an input without training again. Saved ones from training are shown too |
| Research Laboratory | Experiments, 10 methods, intervals, curves, comparison, copy, reproduce, export, versions | It tests the saved networks. Training new ones is still `prodrome-train` |
| Fairness and Equity | 10 measures by skin tone, age, sex, conditions, medicines, signal quality and combinations; warnings; attempts to close gaps | Simulated patients only. Sensor type isn't compared |
| Simulation Studio | Presets, custom patients, 8 courses, 9 sensor problems, play and pause, speed, comparison, 60 bodies, stress tests | |
| Dataset Explorer | Catalogue, CSV and JSON checks, column matching, quality report, past patients. Parquet from the command line | A checked table can't be used for training or testing |
| Hardware and Edge SI | This computer's processor, memory, storage and temperature; sensor states; speed of full, single, small and 8-bit models | **Power use isn't measured. Nothing here has been run on the Jetson yet** |
| Explainability | Exact Shapley values, pairs, agreement, missing sensors, memory length, noise, any past moment | The tests are on the model, not on real causes |
| Clinical Evidence | The Care page: notes, checklist, handover, scores | No spreadsheet export of alert history |
| Safety and Governance | Measures with their state, model fingerprint, failure list, generated safety report, delete everything | **No encryption, accounts, roles, access record or automatic deletion** |
| Model Monitoring | Input, missing-data and risk shifts, before and after, advice. It never retrains | Compares simulated groups. Doesn't watch a live bed yet |
| SI Innovation Center | Checked references, comparison, question, gap, method cards | A first look, not a full literature review |
| Publication Center | Reports, notebook, guided demonstration, full screen, Markdown, CSV, JSON, charts as SVG, PDF through Print | |
| Settings | Saving and loading settings, system state, log | No separate notification choices beyond sound and speech |
| Developer Tools | `prodrome-lab`: run, reproduce, export, check data, check settings, doctor, tests | |

## Rules it follows

- Patient groups used for training or tuning can't be chosen as test groups.
- The true sepsis time is never given to the model. A test checks this.
- Readings that can't be real, such as a heart rate of 900, are dropped before the model sees them.
- No Prodrome risk is worked out for real patient records or for an uploaded table.
- Saved results can't be edited in the app. Only names and notes can.

Experiments, the notebook and the log are saved in `prodrome-lab` in your home folder. Set `PRODROME_LAB` to use another folder.
