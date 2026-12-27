# Feature checklist

Every feature we know of in the team's specification: where it is, whether it works, how it was tested, and what data it uses.
Last checked 24 December 2026.

**This was made from [FEATURES.md](FEATURES.md), not from the full outline.** That outline isn't in the project. FEATURES.md lists 16 modules, so
compare this page with the outline before calling it complete.

**How to read it**

- **B** means its page was opened and its buttons were pressed in a browser. Names like `test_lab` are automatic tests in the `tests` folder.
- **R** means real past ICU patients. **S** means practice patients.
- "Works" means it does what it says on a laptop. It doesn't mean it helps patients. No clinician has reviewed any of it, and nothing has run on
  real sensors, a real Raspberry Pi or a real phone.


## Command Center

**Where:** Research › Command Center, and Ward › Tools

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| Census: beds, ALERTs, REVIEWs, sensor trouble | Works | B, `test_lab` | S |
| Order by urgency, risk, rising risk or name | Works | B, `test_page_logic` | S |
| Search and filters | Works | B | S, and R in Ward › Tools |
| Compare beds side by side | Works | B | S, and R in Ward › Tools |
| Rising risk and the networks disagreeing | Works | `test_lab` | S |
| Missing readings never hide a bed | Works | `test_missing_sensor_never_hides_a_bed` | S |
| Latest events | Works | B | S, and R in Ward › Tools |
| Ward averages and risk across the ward | Works | B | S |
| Play all six beds through time, and press a total to show those beds | Works | B | S |
| Search every page and bed (Ctrl+K), on a computer | Works | B, `test_shared_script_only_finds_and_sorts` | S |
| Sort tables, and hide lines in charts | Works | B | S and R |
| More than one live bed | Works with practice beds only | `test_two_live_beds_linked_records_and_restart` | S |

## Patient Intelligence

**Where:** Patient page

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| Status, next step and reason | Works | B, `test_past_ward`, `test_bedside` | R and S |
| Four readings and the risk on one time scale | Works | B, `test_ui_logic` | R and S |
| NEWS2 beside the risk | Works | B, `test_past_ward` | R |
| What changed, in one sentence | Works | `test_bedside` | S |
| Usual range (real) or this patient's own normal (simulated) | Works. The own normal didn't help on real records | `test_bedside` | R and S |
| Alert history that stops at the chosen time | Works | `test_alert_history_uses_nothing_after_the_chosen_time` | S |
| Restart the baseline on a live bed | Works | `test_restarted_baseline_equals_a_fresh_one` | S |
| Play, pause, speed and time slider | Works | B | R and S |

## The bedside SI

**Where:** SI › The bedside SI (step 10)

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| Path from sensor to answer, step by step | Works | B, `test_pages_and_requests` | S |
| Each network alone | Works | B, `test_other_runs` | S |
| How sure the networks are, and "I don't know" limits | Works. REVIEW didn't help on real records | `test_model` | S |
| Unfamiliar inputs | Works | `test_lab` | S |
| Look-ahead time and quiet time after an alert | Works | `test_lab` | S |
| Take one input away | Works | B | S |

## Research Laboratory

**Where:** Research › Research Laboratory

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| New experiment with a question and an expected answer | Works | B, `test_experiment_saves_and_reproduces` | S |
| Compare 10 methods, with 95% intervals | Works | B, `test_lab` | S |
| ROC, precision-recall and calibration charts | Works | B | S. Real ones are under Real-patient results |
| Training and tuning patients can't be test patients | Works | `test_seeds_used_for_training_are_refused` | S |
| Train again without one ingredient | Works | `test_removed_ingredients_are_really_gone` | S |
| Train a whole new model | Works. The app never switches by itself | `test_model_versions_and_going_back` | S |
| Reproduce, copy settings, notes, delete | Works | B | S |
| Save as JSON, CSV or charts | Works | B | S |
| Stop a run | Works | `test_a_run_can_be_stopped` | S |
| The app can't open the locked patients, and the chosen model can't be changed | Works | `test_final_app` | None |

## Fairness and Equity

**Where:** Research › Fairness and Equity, and Real-patient results

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| 10 measures by skin tone, age, sex, illness, medicines and signal quality | Works | B, `test_fairness` | S |
| Warnings when a gap is clear | Works | `test_audit_flags_a_real_gap_and_nothing_else` | S |
| Trying to close skin-tone gaps | Works | B | S |
| Four sets of sensors | Works | `test_fairness` | S |
| By age and sex on real patients | Works. Groups are small | B, `test_real_results_are_totals_that_match_the_saved_ones` | R |
| By skin tone or race on real patients | **Not built.** The records don't hold it | None | None |

## Practice Studio

**Where:** Research › Practice Studio

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| Presets, custom patients and 8 courses | Works | B, `test_lab` | S |
| 9 sensor problems | Works | B | S |
| Play, pause, speed and compare | Works | B | S |
| 60 bodies, and the sensor stress test | Works | B, `test_other_runs` | S |

## Dataset Explorer

**Where:** Research › Dataset Explorer, and Ward › All past records

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| Catalogue of open datasets | Works | B | R |
| Check a CSV or JSON table and match its columns | Works | `test_table_check` | Your table |
| Check a Parquet table | Works only with an extra package | `test_parquet_from_the_page`, skipped on our laptop | Your table |
| Quality report: gaps and impossible values | Works | `test_table_check` | Your table |
| Simple models on your own table | Works. Challenge 2019 files are refused | `test_table_gets_simple_models_only_and_challenge_files_are_refused` | Your table |
| Browse past ICU records | Works, if the data is on the computer | B, `test_records` | R |

## Hardware and Edge SI

**Where:** Research › Hardware

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| This computer: processor, memory, storage, temperature | Works | B | This computer |
| Speed of full, single, small and 8-bit models | Works on a laptop. **Not run on a Raspberry Pi** | B | S |
| Sensor states and signal quality | Works with pretend sensors only | `test_pi_sensors`, `test_new_drivers`, `test_rppg` | S |
| Raspberry Pi sends readings to the laptop | Works with a pretend Raspberry Pi only | `test_live_bed` | S |
| Unplugged sensor, lost Wi-Fi, restart | Works with a pretend Raspberry Pi only | `test_pretend_pi_with_everything_going_wrong` | S |
| Power use | Built. **Never measured.** It needs a power chip or a USB meter | `test_power_reading` | None |

## Question the bedside SI

**Where:** SI › Question the bedside SI (step 11)

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| What pushed the risk up or down | Works, for the networks. It explains the model, not the cause | `test_explanation_adds_up` | S |
| Pairs of signals, earlier hours, noise and missing sensors | Works | B | S |
| Any past moment | Works | B | S |

## Clinical Evidence and Workflow

**Where:** Care page

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| One step at a time, with Skip | Works. For practice only | B, `test_care_shows_the_first_step_still_to_do` | R and S |
| Medicines, notes and times | Works | B | R and S |
| Handover note | Works. The Copy button was tried with a stand-in clipboard | B | R and S |
| Score calculator | Works | B, `test_blood_pressure_uses_the_qsofa_cutoff` | Typed in |
| Spreadsheets of alerts and readings | Works | B | S |

## Safety and Governance

**Where:** Research › Safety and Governance, linked from Settings

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| What protects people, and known ways it can fail | Works | B | None |
| Accounts with four roles | Works, off by default. **Not reviewed by a security expert** | `test_access` | None |
| Encrypted connection (HTTPS) | Built, off by default. **Not reviewed by a security expert** | `test_https_works_and_marks_cookies_secure`, skipped on our laptop | None |
| Encrypted files | Built, off by default. **Not reviewed by a security expert** | 3 tests in `test_access`, skipped on our laptop | None |
| Access record that shows a change | Works | `test_access_record_shows_a_change` | None |
| Automatic deletion | Works, off by default | `test_nothing_is_deleted_until_someone_chooses` | None |
| Model versions and going back | Works. It never changes the real-patient model | `test_switching_networks_leaves_the_real_patient_model_alone` | S |
| Safety report | Works | `test_every_report_opens` | S |

## Model Monitoring

**Where:** Research › Model Monitoring

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| Changes in inputs, missing readings and risk | Works | B, `test_psi_sees_a_shift_and_ignores_none` | S |
| Check a live bed every 10 minutes | Works with practice beds only | `test_live_beds_are_checked_by_themselves` | S |

## SI Innovation Center

**Where:** Research › Innovation Center

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| Papers, comparison, question and method cards | Works. A short search, not a full review | `test_no_first_or_only_claims` | Papers |

## Publication Center

**Where:** Research › Publication Center

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| 10 reports, two model cards, Markdown and PDF by Print | Works | B, `test_every_report_opens` | R and S, labelled |
| Notebook | Works | B, `test_notebook_and_delete_all` | None |
| Demonstration on the full screen (presentation mode) | Works | B | S, with the real results stated |
| Guided tour | Works | B, `test_tour_points_at_things_that_exist` | R |

## Settings

**Where:** Settings page

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| Theme, text size, contrast, colours and motion | Works | B, `test_ui_logic` | None |
| Sound, voice and computer notifications | The triggers work. **Nobody has listened to them yet** | B | None |
| Save, load and reset settings | Works | B | None |
| System status | Works | B, `test_status_and_page_files` | None |
| Backup and restore | Works. Nothing already saved is replaced, and restored results are marked | B, `test_final_app` | S |
| Help and word list | Works | B | None |

## Developer Tools

**Where:** Research › Hardware › Developer Tools, and `prodrome-lab`

| Feature | Does it work? | How it was tested | Data |
|---|---|---|---|
| Run, reproduce, export, check data, doctor | Works | `test_lab` | S |
| Versions and log | Works | B | None |

## Not built yet

These are on the **Roadmap** page in the app, with no buttons: networks trained on real patients, fairness by skin tone on real
patients, running on the Raspberry Pi, real sensors, power on the Raspberry Pi, tests on people, a link to hospital records,
alerts on a closed phone, other languages, and reviews by a security expert and a clinician.
