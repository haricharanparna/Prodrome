# Prodrome hardware experiment (proposed)

**Can low-cost bedside sensors measure the vital signs Prodrome needs, accurately and fairly across
skin tones, and does the system react correctly when those signs drift?**

You cannot give a volunteer sepsis, and you must not try to make anyone unwell. So the experiment
tests the three things that *can* be tested safely on healthy adults:

1. **Accuracy:** do the sensors agree with reference devices?
2. **Robustness and fairness:** how often do the signals pass their quality checks when lighting,
   movement and skin tone change?
3. **Response to drift:** a short, safe exercise step raises heart rate and breathing like early sepsis
   does (but briefly). Does Prodrome's drift detector notice it and settle afterwards? And with a
   simulated sepsis trend laid over a real recording, how early does Prodrome warn?

> **Status:** this is a plan. It needs your supervisor's (and, if your school requires it, an ethics
> board's) approval before anyone is recorded. Drivers for the MPU-6050 and the SEN-15219 pulse board
> still have to be written; the TMP117 and camera drivers exist.

---

## Hypotheses

| | Hypothesis | Pass if |
|---|---|---|
| H1 | Heart rate agrees with the reference oximeter's pulse rate | bias within ±2 bpm and 95% limits of agreement within ±10 bpm (camera and pulse board separately) |
| H2 | Breathing rate agrees with a manual count | bias within ±1 /min, limits within ±3 /min |
| H3 | Skin temperature tracks a clinical thermometer | bias within ±0.3 °C (after a 10-minute settle) |
| H4 | SpO₂ agrees with the FDA-cleared oximeter (only with the pulse board) | bias within ±2 %, reported separately per skin-tone group |
| H5 | Signal quality is fair across skin tones | camera heart rate passes its quality check at least 70% of the time in every skin-tone group under good light |
| H6 | Good lighting matters more for darker skin | the improvement in camera pass rate from lamp-off to lamp-on is larger for Fitzpatrick V–VI than I–II |
| H7 | The drift detector reacts to exercise and recovers | drift score rises during the step test and returns below its alarm level within 10 minutes of rest |
| H8 | Prodrome warns before simulated onset on real sensor noise | alert at least 2 h before onset in most injected trajectories, with under 0.5 false alarms per recording-day on the unmodified recordings |

## Participants

- **12–20 healthy adult volunteers (18+)**, recruited to cover all skin-tone groups: aim for at least
  4 people in each of Fitzpatrick I–II, III–IV and V–VI (self-reported with the standard chart).
- Exclude anyone with a heart or lung condition, anyone on heart-rate medicines, and anyone who feels
  unwell on the day.
- Written consent. Participants can stop at any time.

## Equipment

Raspberry Pi 3 on a **battery power bank**, Raspberry Pi HQ camera, TMP117, MPU-6050, SEN-15219 pulse
board (if it has arrived), a desk lamp, the FDA-cleared fingertip oximeter, a clinical thermometer,
a phone stopwatch, and a laptop on Wi-Fi to watch the dashboard.

**Safety rules (non-negotiable):**
- Battery power only while any sensor touches a person; nothing mains-powered plugged into the Raspberry Pi.
- No ECG electrodes in this study.
- Stop the step test if the person is breathless, dizzy or asks to stop.

## Session plan (about 45 minutes per person)

| Phase | Minutes | What happens | Reference readings |
|---|---|---|---|
| Setup | 5 | Seat the person, attach the TMP117 to the upper chest with medical tape, MPU-6050 on the chest, pulse board on a fingertip of one hand and the reference oximeter on the other | Skin tone, age band, sex |
| **rest** | 10 | Sit still, face the camera at about 1 m, lamp on | Every 2 min: oximeter HR and SpO₂, a 60-second manual breath count. Thermometer at 0 and 10 min |
| **dim** | 3 | Lamp off (room light only) | Oximeter HR every minute |
| **move** | 2 | Lamp on; small natural movements (turn head, talk, reach) | Oximeter HR every minute |
| **step** | 3 | Step up and down on a low step at a steady pace | Oximeter HR at the end |
| **recover** | 10 | Sit still | Oximeter HR and breath count every 2 min |
| End | 2 | Thermometer reading; remove sensors | |

Write each reference reading in the template, with the phase name and the time from the same clock as
the Raspberry Pi.

## Commands

```bash
python3 -m prodrome.pi_sensors --check                     # every sensor OK before the person sits down
prodrome-study --template reference.csv                        # empty sheet for the reference readings
prodrome-record --camera csi --skin-tone 4 --continuous \
    --sink features --sink record                              # a window every 30 s during the session
prodrome-study --features ~/prodrome-recordings/features.jsonl --reference reference.csv --out study
```

`prodrome-study` matches each reference reading to the nearest sensor window (within 60 s) and writes
`study/study_report.md`: bias, limits of agreement, mean absolute error, share within tolerance, and
quality pass rates, overall, by skin tone and by phase, plus Bland–Altman plots.

## Analysis

- **H1–H4:** Bland–Altman bias and 95% limits of agreement per measure, overall and per skin-tone group,
  with bootstrap confidence intervals (resample participants, not readings).
- **H5–H6:** quality pass rate per skin-tone group and phase; compare *dim* with *rest*.
- **H7:** plot the drift (CUSUM) score through *step* and *recover*; report peak and time back below the line.
- **H8 (simulated deterioration on real noise):** the replay tool takes each volunteer's *rest*
  recording, redraws its real 30-second windows in short blocks to make a 24-hour stay, adds a
  sepsis-like trend from the simulator (heart and breathing rate rising, temperature changing) from a
  random onset hour, and runs the full gateway on it. It also runs unmodified stays to count false alarms.
  ```bash
  prodrome-replay ~/prodrome-recordings/features.jsonl --from "2026-03-01 14:00:00" --to "2026-03-01 14:10:00" \
      --skin-tone 4 --trials 20 --controls 5 --out replay/P01
  ```
  `--from`/`--to` pick the *rest* phase (times from your session sheet). The report
  (`replay/P01/replay_report.md`) lists every injected stay, the warning time and the false-alarm rate,
  and says whether H8 passes. 20 trials take about 3 minutes on a laptop. `replay/` is git-ignored.

## What this can and cannot show

- **Can show:** the sensors work on real people, how accurate they are, where they fail (lighting,
  movement, skin tone), and that the software pipeline runs end to end on the Raspberry Pi.
- **Cannot show:** that Prodrome detects real sepsis. Healthy volunteers and a few minutes of exercise
  are not patients. Real detection accuracy comes from the retrospective test on the open
  PhysioNet/CinC Challenge 2019 ICU data, and ultimately would need a clinical study.

## Privacy

Use participant codes (P01, P02…), never names. The camera stores no images by default, only the
breathing and pulse signals derived from them. Recordings save to
`~/prodrome-recordings`, outside the project. Keep them and `study/` off GitHub.
