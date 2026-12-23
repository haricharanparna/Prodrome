# Prodrome demo video plan

**Length:** 3 minutes (a 60-second cut is at the end). **Goal:** in one viewing, a judge understands
the problem, sees the device working on a real person, sees the AI warn early and say "I don't know"
honestly, and hears what is real and what is simulated.

**The one line to remember:** *"Sepsis gives a warning hours before it becomes obvious. Prodrome learns
your normal, so it notices."*

---

## Before filming

- **Rehearse the live part twice.** Run `python3 -m prodrome.jetson_sensors --check` until every sensor
  says OK, then `prodrome-record --camera csi --continuous --sink model` and `prodrome-app --host 0.0.0.0 --live`.
- **Safety on camera:** Jetson on the power bank, nothing mains-powered plugged into it. Say so in the
  video: judges notice.
- **Screen:** dashboard in light mode, text size Large (Settings), browser full screen, notifications off.
  Pick a Ward bed that alerts (Bed 4 with the default seed) and know its alert time.
- **Light:** steady lamp in front of the volunteer, no window behind them.
- **Audio:** record the voice-over separately in a quiet room; it sounds far better than a live mic.
- **Volunteer:** an adult who has agreed in writing to appear. Use a code, not their name, on screen.

## Shot list and script

| # | Time | Picture | Voice-over (say it in your own words) |
|---|---|---|---|
| 1 | 0:00–0:15 | Black screen, then a slow push-in on a hospital-style bed (or the volunteer lying down). Text: *"Every 2.8 seconds, someone dies of sepsis."* | "Sepsis is the body's extreme reaction to an infection. Caught in the first hours it is very treatable. Every hour of delay makes it more deadly." |
| 2 | 0:15–0:30 | A nurse-style spot check: oximeter on a finger, a clipboard, a clock jumping 4 hours | "On most wards, vital signs are checked by hand every four hours. Sepsis can build in between, and early warning scores often notice it late." |
| 3 | 0:30–0:45 | Prodrome logo on the About tab hero. Title: *Prodrome: personalised early warning for sepsis* | "I built Prodrome: a low-cost bedside system that watches continuously, learns each person's normal, and warns early, while being honest when it isn't sure." |
| 4 | 0:45–1:10 | **Hardware close-ups**: Jetson on the battery, the HQ camera, the temperature sensor taped to the chest, pulse sensor on the fingertip, the motion sensor. Then the volunteer sitting under the lamp | "It runs on a Jetson Nano that costs less than a phone, with a camera that reads breathing and heart rate from the face, a medical-grade temperature sensor and a pulse sensor. Under 150 dollars of parts. No cloud: nothing leaves the bedside." |
| 5 | 1:10–1:30 | **Live**: split screen, volunteer on the left, Ward tab on the right with the **Live bed** card updating. Then the volunteer does 30 s of steps; the heart-rate tile climbs | "This is live. The camera and sensors stream into the AI every 30 seconds. Watch the heart rate when my volunteer exercises: Prodrome sees it, because it compares against *their* baseline, not a textbook number." |
| 6 | 1:30–2:00 | **Replay of a simulated sepsis patient**: Monitor tab, press play. The risk ring climbs from green to amber to red, the ALERT appears; pause on "3.3 h before onset" | "Real sepsis patients can't be filmed, so here is a simulated patient. Hours before sepsis starts, the risk climbs, and Prodrome alerts more than three hours early. For this patient the ward score, NEWS2, never triggered." Cut to the Clinical tab's "Who raised the alarm first?" timeline. |
| 7 | 2:00–2:15 | Why tab: the plain-English summary and the drift bars | "It explains itself: which signals moved, and how far from this person's normal." |
| 8 | 2:15–2:30 | A REVIEW moment (amber). Then the Care tab: tick the hour-1 bundle, log an antibiotic, show the SBAR handover | "When the models disagree, it says *I don't know, please review* instead of a false alarm. And it helps the nurse act: the hour-1 sepsis bundle, a medication log and a handover note." |
| 9 | 2:30–2:45 | Model tab KPI cards, then the Fairness view. Text on screen throughout: *"Simulated patients"* | "These results are from simulated patients the model had not seen. I also checked it by skin tone, age and sex, again on simulated patients, because optical sensors can be less accurate on darker skin. An early test on real hospital records had mistakes in how I handled the data. I found them and fixed them, and testing it again properly is the next step." |
| 10 | 2:45–3:00 | Back to the volunteer and the bed. End card: logo, name, GitHub link, *"Research prototype. Not a medical device."* | "Prodrome is a research prototype, not a medical device. After that comes a supervised volunteer study. The goal is simple: no one should be caught by sepsis that was already visible." |

**Check the opening statistic** against its source before using it: about 11 million sepsis deaths a year worldwide (Rudd et al., *The Lancet*, 2020) works out to roughly one every 3 seconds.

**Don't quote any real-data accuracy number.** The ones in `results_c2019/` and the eICU folders come from an early
run that is no longer valid ([why](README.md#real-data-results-and-credit)), and there is no valid replacement until the
model is retrained and tested again. If that happens before filming, update shot 9 from the new report, even if the
real-data result is lower than the simulated one: honesty scores better with judges than a perfect number.

The numbers on the Model tab and in the Fairness view are from **simulated patients**. Say so whenever they are on screen.

## Filming tips

- Shoot the screen with screen recording (Windows: Win+Alt+R, or OBS), never a phone pointed at a monitor.
- Phone on a tripod for the hardware shots; tap to lock focus and exposure.
- Hold each screen for 2 seconds longer than feels natural; viewers need time to read.
- Zoom in during editing on the number you are talking about (the risk ring, the "3.3 h before onset").
- Calm background music at low volume; cut it under the live section so the moment feels real.
- Captions on: many judges watch muted.

## 60-second cut

Shots 1 (5 s), 3 (5 s), 4 (10 s), 5 (10 s), 6 (15 s), 8 (5 s), 10 (10 s).

## Checklist on the day

- [ ] Power bank charged; Jetson boots on battery
- [ ] `--check` shows every sensor OK
- [ ] Live bed card appears on the Ward tab
- [ ] Simulated alerting bed chosen and its alert time noted
- [ ] Volunteer consent signed; no names on screen
- [ ] No old real-data accuracy numbers in the script, captions or end card
- [ ] "Simulated patients" label on every shot that shows results
