# Prodrome: Product Requirements Document

**Product:** Prodrome, early warning for sepsis from low-cost bedside sensors
**Team:** FutureMinds SI
**Status:** Research prototype. Software complete and tested; hardware build and volunteer study next.
**Last updated:** 22 December 2026
**Repository:** https://github.com/haricharanparna/Prodrome

> Prodrome is a student research project. It is **not a medical device** and must not be used for
> clinical decisions. Every claim in this document is limited to what the tests and datasets below show.

---

## 1. Summary

Sepsis is the body's extreme response to an infection. It can turn into organ failure within hours, and
every hour of delay to treatment raises the risk of death. On general wards, vital signs are usually
checked only every 4 to 12 hours, and early-warning scores such as NEWS2 use fixed thresholds that
ignore what is normal for each person.

Prodrome is a low-cost bedside system that:

1. **Watches continuously.** A pulse board, a skin-temperature sensor, a motion sensor and a camera
   are wired to a Raspberry Pi 3.
2. **Reads the vital signs together.** A model trained on past ICU records looks at heart rate, breathing, oxygen
   and temperature, and how they have changed over the last 12 hours.
3. **Estimates the risk** that sepsis starts in the next 6 hours.
4. **Says what it can't see.** A missing reading is shown as "Not measured" and never counts as normal.
5. **Supports the response.** The dashboard has an hour-1 bundle timer, a medication log, an SBAR
   handover note, and NEWS2, qSOFA and SIRS for comparison.

The name comes from *prodrome*: the early signs that come before an illness.

## 2. Problem

| Problem today | Consequence | How Prodrome responds |
|---|---|---|
| Vital signs are checked only every 4–12 h on wards | Deterioration between checks goes unnoticed | Continuous readings every 5 minutes |
| Scores use fixed population thresholds | Beta blockers, fever-lowering drugs, old age and fitness hide or mimic sepsis | Several readings judged together. A personal baseline was tested and didn't help (see 2.1) |
| Alarm fatigue: too many false alarms | Staff learn to ignore alerts | An alert limit of about 0.5 calls per patient per day, chosen on training patients. REVIEW was tested and didn't help (see 2.1) |
| Optical sensors are less accurate on darker skin | Unequal care | A fairness audit by skin tone; quality checks that reject bad readings |
| Continuous monitors are expensive | Not available where most needed | About $120 of parts on top of a Raspberry Pi 3 and a camera |

### 2.1 What we tested on real records, and what didn't help

These are validation results on past ICU records ([report](../results/v2_validation/report.md)), not final results.

- **Personal baseline:** all three versions scored slightly lower than having none, so it was dropped. It is untested on 5-minute readings.
- **REVIEW ("I'm not sure, please check"):** within 0.5 calls per patient per day it caught 23% of sepsis patients, against 47% without it.
  It is off for real patients.
- **At the usual NEWS2 workload** the simpler model caught more sepsis patients than NEWS2 at 5 or more (92% and 74%), but it also raised an alarm in 92% of
  all patients against 70%. Beyond luck, it was no better there.
- **Version 4** (26 December 2026, [report](../results/v4_validation/report.md)) also reads blood pressure and blood tests. At about one call a day it caught 82%, against 74% for NEWS2 at
  about 1.8 calls. In the [final test](../results/final/report.md) it caught 78% and 74%. It replaced [version 3](../results/v3_validation/report.md). It needs a hospital record, so it isn't for the sensor kit. The next line is about the older model.
- **At about 0.5 calls** it did best: half the sepsis patients caught, with an alarm in 38% of all patients.
- Only the simulated practice patients still use the personal baseline and REVIEW.

## 3. Goals and non-goals

### Goals
- **G1.** Warn hours before sepsis onset, with fewer false alarms than NEWS2.
- **G2.** Test whether a personal baseline helps. *Tested on hourly records: it didn't.*
- **G3.** Test whether asking for a second look helps. *Tested: it didn't, so REVIEW is off for real patients.*
- **G4.** Run entirely on a low-cost edge device, with no cloud and no patient data leaving the bed.
- **G5.** Be fair: measure and report performance by skin tone, age and sex.
- **G6.** Help the clinician act, not just alarm: next steps, bundle timer, handover.
- **G7.** Be honest: report weaknesses (for example, the transfer to a new hospital) as clearly as strengths.

### Non-goals
- Diagnosing sepsis, or replacing clinical judgement or a local sepsis protocol.
- Regulatory clearance, or use on patients.
- Antibiotic or drug dosing advice (doses depend on local policy; a wrong dose could cause harm).
- Team-messaging or EHR integration.
- The wireless wearable patch (future work; its gateway software already exists).

## 4. Users

| User | Needs | Where they use Prodrome |
|---|---|---|
| **Ward nurse** | One glance: who is getting worse, how sure the system is, what to do next | Ward, Monitor, Alerts, Care |
| **Doctor or rapid-response team** | Why the risk rose, how it compares with the usual scores, when onset is likely | Patient, Care |
| **Student researcher (the team)** | Train, evaluate, audit, record and analyse experiments | Command-line tools, Evidence tab, reports |
| **Judge or reviewer** | Understand the idea, its evidence and its limits quickly | Home page, Evidence tab, reports |

## 5. System overview

```
 Sensors (3.3 V, I2C)           Raspberry Pi 3 (bedside)                    Laptop
 ───────────────────            ─────────────────────────────────            ─────────────────────────────
 SEN-15219 pulse board ─┐       drivers → 30 s windows                       picks the model that fits
 TMP117 temperature ────┼──►    → signal quality             encrypted  ──►  the sensors → risk → ALERT
 LIS3DH motion ─────────┤       → heart rate, breathing,     Wi-Fi link      Ward, Patient, Care,
 USB webcam ────────────┘         oxygen, skin temperature                   Evidence, Settings
```

| Layer | Modules |
|---|---|
| Sensors and drivers | `drivers.py`, `pi_sensors.py`, `camera.py`, `rppg.py` |
| Signal processing | `signals.py` (quality, motion cancelling, heart rate, breathing, HRV) |
| Real-record models | `icu.py`, `inputs.py`, `past_ward.py`, `live_bed.py`, `link.py` |
| Personalisation (simulated patients only) | `baseline.py` (EWMA personal baseline, CUSUM drift detector) |
| Model | `model.py` (transformer ensemble with modality dropout, survival-based progression head) |
| Decision | `gateway.py`, `alerting.py` (calibration, Mondrian conformal abstention, alert policy) |
| Interface | `server.py`, `ui/` (home page and dashboard, works offline) |
| Research tools | `train.py`, `audit.py`, `study.py`, `replay.py`, `validate_bidmc.py`, `datasets/` |

## 6. Hardware

### Bill of materials

| Function | Part | Bus and address | Price |
|---|---|---|---|
| Edge computer | Raspberry Pi 3 Model B (Raspberry Pi OS 12, Python 3.11) | n/a | owned |
| Camera heart rate and breathing | USB webcam | USB | owned |
| Pulse, HRV, SpO₂, perfusion | SparkFun SEN-15219 (MAX32664 hub + MAX30101) | I2C 0x55, RST pin 31, MFIO pin 29 | $48.95 |
| Skin temperature (±0.1 °C) | SparkFun or Adafruit TMP117 | I2C 0x48 | $16.99 |
| Motion, breathing backup | Adafruit LIS3DH accelerometer (MPU-6050 and LSM6DSO also supported) | I2C 0x18 | $4.95 |
| Wiring | 40-pin female-to-female jumpers, break-away headers, solder | n/a | ~$25 |
| SpO₂ reference (experiment only) | FDA-cleared fingertip oximeter | n/a | ~$14 |
| Power | USB power bank, 5 V / 2.5 A | n/a | owned |
| **Total new spend** | | | **~$120** |

The drivers detect boards automatically and fall back to supported alternatives. `prodrome-record --check`
reports each sensor as OK or NOT FOUND, and `i2cdetect` should list 18, 48 and 55.

### Safety rules (hard requirements)
- **HW-S1.** While any sensor touches a person, the Raspberry Pi runs from the battery bank only. It must not be
  connected to anything mains-powered (no HDMI monitor, no wired Ethernet).
- **HW-S2.** Sensors are powered from 3.3 V only, never 5 V.
- **HW-S3.** No volunteer testing without school or ethics approval and adult supervision.

## 7. Functional requirements

Priority: **P0** = must have for the demo, **P1** = should have, **P2** = nice to have.
Status: **Done** = built and tested, **Not done** = not started, **Future** = out of scope for now.

### 7.1 Sensing and signal processing
| ID | Requirement | Priority | Status |
|---|---|---|---|
| S1 | Read the pulse board (raw IR and red values plus the hub's own HR and SpO₂) at 100 Hz | P0 | Done; not yet run on the real board |
| S2 | Read skin temperature at 1 Hz | P0 | Done |
| S3 | Read motion at 50 Hz from whichever motion board is fitted (LIS3DH, MPU-6050 or LSM6DSO) | P1 | Done; the LIS3DH runs on our Raspberry Pi 3 |
| S4 | Camera heart rate (POS rPPG) and breathing (chest movement), with no images stored | P1 | Done |
| S5 | A quality score per sensor and window; reject bad readings before they reach the model | P0 | Done |
| S6 | Cancel movement noise in the pulse signal using the motion sensor | P1 | Done |
| S7 | Breathing rate from the pulse signal alone, by combining three breathing effects on it | P2 | Done (validation only, not yet in the live model) |
| S8 | ECG (MAX30003) and a second temperature sensor | P2 | Driver done; hardware deferred |

### 7.2 Model and decision
| ID | Requirement | Priority | Status |
|---|---|---|---|
| M1 | A personal baseline per vital sign, learned while the patient is well | P0 | Built, tested, didn't help. Simulated patients only |
| M2 | A CUSUM drift detector for many small changes in the sepsis direction | P0 | Done |
| M3 | An ensemble model giving the risk of onset within 6 h, robust to missing sensors | P0 | Done |
| M4 | Calibrated probabilities (a 20% risk means about 20%) | P0 | Done |
| M5 | Conformal abstention: REVIEW instead of ALERT when unsure, with optional per-skin-tone thresholds | P0 | Built, tested, didn't help. Simulated patients only |
| M6 | An alert policy (threshold, sustain time, uncertainty cap, 4 h refractory) tuned on validation patients only | P0 | Done |
| M7 | A progression estimate: chance of onset within 2/4/6/12/24 h and the likely time | P1 | Done |
| M8 | An explanation of which signals drove the risk | P1 | Done |
| M9 | A distilled small model and ONNX export for the edge | P1 | Done |
| M10 | Training on several hospitals at once to improve transfer to new ones | P1 | Final test done on two hospitals. At a new hospital it does less well |

### 7.3 Dashboard
| ID | Requirement | Priority | Status |
|---|---|---|---|
| U1 | A loading screen ("PRODROME by FutureMinds SI") on every load, with no Skip button | P2 | Done |
| U2 | A collapsible, grouped sidebar (Patients / This patient / Tools / System), with a title bar on every page | P1 | Done |
| U3 | **Ward:** the patient who needs help fills the screen, with the others always in view | P0 | Done |
| U4 | **Patient:** quick-start presets, numbered steps, a live plain-language summary | P1 | Done |
| U5 | **Monitor:** a risk ring, trend, uncertainty, onset odds, vital tiles, and next-step buttons for each state | P0 | Done |
| U6 | **Vitals, Why, Clinical, Alerts:** charts, drift bars, comparison with NEWS2/qSOFA/SIRS, alert timeline | P0 | Done |
| U7 | **Care:** hour-1 bundle checklist, medication log, SBAR handover (copy or print) | P1 | Done |
| U8 | An hour-1 bundle timer pinned to every patient page after an ALERT; amber when due, red when overdue, optional sound | P1 | Done |
| U9 | **Scores:** tap-to-score NEWS2 (Scale 1), qSOFA and SIRS with a live result bar and fill-from-patient | P1 | Done |
| U10 | **Model, About:** performance, fairness and limits, in plain language | P1 | Done |
| U11 | **Settings:** theme, text size, high contrast, colour-blind palette, readable font, reduced motion, sound and speech | P1 | Done |
| U12 | Keyboard shortcuts (1–9, 0, Space, arrows, `[`, `?`), a skip link, screen-reader announcements | P1 | Done |
| U13 | A live bed: show the Raspberry Pi's real readings, refreshing every 15 s | P0 | Done; to be tested on hardware |

### 7.4 Research tools
| ID | Tool | Purpose | Status |
|---|---|---|---|
| R1 | `prodrome-train` | Train and evaluate (simulated or real data), with ablations and a report | Done |
| R2 | `prodrome-audit` | Fairness audit with bootstrap confidence intervals | Done |
| R3 | `prodrome-mimic` | Load Challenge 2019, MIMIC-IV or eICU, with Sepsis-3 labels (`--abx-only`, `--hourly`) | Done |
| R4 | `datasets/merge.py` | Combine hospitals for multi-site training | Done |
| R5 | `prodrome-record` | Record from the Raspberry Pi's sensors (`--check`, `--sink features/record/model`) | Done |
| R6 | `prodrome-study` | Agreement with reference devices for the volunteer study (Bland-Altman, by skin tone) | Done |
| R7 | `prodrome-replay` | H8: inject a simulated deterioration into a volunteer's real recording | Done |
| R8 | `validate_bidmc.py` | Check heart-rate and breathing extraction against real ICU waveforms | Done |
| R9 | `prodrome-export` | ONNX/TensorRT export and benchmarks | Done |

## 8. Non-functional requirements

| ID | Requirement | How it is met |
|---|---|---|
| N1 | **Privacy:** no patient data leaves the bed; no images stored | Local server only; the camera keeps derived signals; names are never saved; `data/`, `recordings/`, `study/` and `replay/` are git-ignored |
| N2 | **Works offline** | Single-file dashboard with no external fonts or scripts |
| N3 | **Sensor code runs on a Raspberry Pi 3** | `tests/test_py36_compat.py` keeps it working back to Python 3.6 |
| N4 | **Latency:** one decision per 5-minute epoch, well within budget | Model inference takes milliseconds |
| N5 | **Accessibility** | Contrast, colour-blind, font, zoom and motion settings; keyboard use; ARIA roles |
| N6 | **Reliability:** a missing or failed sensor never crashes the system | Modality dropout in training; the driver reports NOT FOUND and keeps going; quality gating |
| N7 | **Reproducibility** | Fixed seeds; 108 automated tests; reports written by the tools themselves |
| N8 | **Data licences honoured** | Challenge 2019 and MIMIC-IV demo (ODbL) and BIDMC (ODC-BY) are credited; the data is not redistributed |

## 9. Data and evidence

| Dataset | What it is | Access |
|---|---|---|
| Simulated cohorts | Physiologically based patients with sepsis trajectories, medicines and skin tones | Built in |
| PhysioNet/CinC Challenge 2019 | About 40,000 ICU stays from two hospital systems, hourly | Open (ODbL) |
| BIDMC PPG and Respiration | 53 ICU patients, 8 min of pulse and breathing waveforms each | Open (ODC-BY) |
| eICU demo | 2,520 stays from many US hospitals | Open |
| MIMIC-IV demo | 100 patients, 2008–2019 | Open (ODbL) |

Full MIMIC-IV and eICU need credentialed access, which the team does not have.

### Key results (real data)

**Sepsis prediction: a simpler model took one [final test](../results/final/report.md) on past records. The network has no valid real-patient accuracy yet.** The early Challenge 2019 and eICU runs had data-handling
mistakes (readings used up to an hour early, each one counted about 12 times), so their scores must not be quoted.
[docs/DETAILS.md](DETAILS.md) explains what went wrong, [DATA_RULES.md](plans/DATA_RULES.md) has the corrected rules, and
[PHASE3_PLAN.md](plans/PHASE3_PLAN.md) describes the new test.

**Signal extraction, BIDMC** (424 one-minute windows):

| Measure | Error against the hospital monitor |
|---|---|
| Pulse rate from the pulse signal | 0.8 bpm (99% within 5 bpm) |
| Breathing rate from a chest trace | 1.2 breaths/min |
| Breathing rate from the pulse signal only (new method, fair test) | 4.5 breaths/min (old method 6.7) |

## 10. Validation plan

### Done
- Automated tests: drivers on simulated buses, loaders, model, gateway, replay, and Python 3.6 compatibility.
- Simulated evaluation and the fairness audit. The early real-data runs are no longer valid (section 9).

### Next: hardware day
1. Wire the sensors, run `i2cdetect` (expect 18, 48, 55), then `prodrome-record --check`.
2. Check the camera framing with `prodrome-camera --preview`.
3. Record the live bed and confirm the dashboard updates every 15 s.

### Next: healthy-volunteer study ([docs/EXPERIMENT.md](EXPERIMENT.md))
- 12–20 adults across skin types, in a 45-minute session: rest, dim light, movement, step test, recovery.
- Hypotheses:
  - **H1–H4:** agreement with reference devices for heart rate, breathing, temperature and SpO₂.
  - **H5–H6:** fairness of signal quality, and how much lighting matters for darker skin.
  - **H7:** the drift detector reacts to exercise and recovers.
  - **H8:** warning before a simulated onset on real sensor noise, tested with `prodrome-replay`.
- Analysis: Bland-Altman agreement by skin tone, bootstrapped over participants.

## 11. Risks and limitations

| Risk | Impact | Mitigation |
|---|---|---|
| The model may not transfer to new hospitals | Overstated performance | No real-data score is quoted until the Phase 3 test |
| Many sepsis patients are missed at a low alarm rate | Missed cases | Say so plainly: about half are caught at 0.5 calls per patient per day. REVIEW made this worse |
| The pulse board's driver is untested on the real board | Problems on hardware day | Simulated-bus tests, automatic fallbacks, `--check` diagnostics |
| Optical sensors are less accurate on darker skin | Unfair care | Quality gating, per-skin-tone uncertainty, H5–H6 testing |
| Labels are proxies (Sepsis-3 from records; antibiotic-only in eICU) | Noisy evaluation | Each label rule documented in the reports |
| The Raspberry Pi's 1 GB of memory | Crashes when training on the device | The Pi only reads sensors. The laptop trains and runs the SI |
| Electrical safety with people | Injury | Battery-only rule, 3.3 V sensors, supervision |
| Volunteer study ≠ patients | Cannot prove sepsis detection | Stated in every report; there is no valid real-data result yet |

## 12. Milestones

| Milestone | Status |
|---|---|
| Simulated pipeline, model, alert policy, fairness audit | Done |
| Dashboard (all tabs, accessibility, care tools, calculator, branding) | Done |
| Signal check on real recordings (BIDMC) | Done |
| Real-data sepsis evaluation under the corrected rules (Phase 3) | Done. The [final test](../results/final/report.md) was run once, on 26 December 2026 |
| Drivers for the purchased boards, Python 3.6 compatibility | Done |
| Experiment plan, replay tool | Done |
| Hardware day: wiring, `--check`, live dashboard | Next |
| Volunteer study (after approval) | Planned |
| New breathing method in the live model (needs retraining) | Optional |
| Wireless wearable patch | Future |

## 13. Open questions
1. How well does the retrained model predict sepsis in real patients (Phase 3)?
2. How often does the camera heart rate pass its quality checks on real faces, across skin tones and lighting?
3. Can the SEN-15219's raw values match the simulated pulse signal closely enough, or does the model need
   fine-tuning on real recordings?
4. Which alert threshold best balances missed cases against alarm fatigue for a ward rather than an ICU?

## 14. Credits and licences
- **PhysioNet/CinC Challenge 2019:** Reyna MA et al., *Crit Care Med* 2020 (ODbL).
- **BIDMC PPG and Respiration:** Pimentel et al., *IEEE TBME* 2017 (ODC-BY).
- **MIMIC-IV demo** (ODbL) and **eICU demo**, via PhysioNet (Goldberger et al., *Circulation* 2000).
- **Project code:** Apache-2.0. The data is not redistributed.

## Related documents
[README](../README.md) · [User manual](MANUAL.md) · [Hardware plan](HARDWARE_PLAN.md) ·
[Raspberry Pi setup](PI_SETUP.md) · [Experiment](EXPERIMENT.md) ·
Early runs, no longer valid except BIDMC: [Challenge 2019](../results/c2019/report.md), [BIDMC](../results/bidmc/report.md),
[eICU](../results/eicudemo/report.md), [eICU hourly](../results/eicu_hourly/report.md), [MIMIC-IV demo](../results/mimicdemo/report.md)
