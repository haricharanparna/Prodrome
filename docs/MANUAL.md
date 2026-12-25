# Prodrome user guide

This guide explains what Prodrome shows and what to do with it. You don't need any medical or computer background.

> **Research prototype.** The patients in the ward are simulated, which means a computer made them up. Prodrome is not a medical
> device, it hasn't been tested on real sensors, and it must never be used to make decisions about a real person.

**In this guide**

1. [What Prodrome does](#1-what-prodrome-does)
2. [Your first five minutes](#2-your-first-five-minutes)
3. [What the statuses mean](#3-what-the-statuses-mean)
4. [Ward: who needs help first](#4-ward-who-needs-help-first)
5. [Patient: how are they, and what should I do](#5-patient-how-are-they-and-what-should-i-do)
6. [Care: what to do after an alert](#6-care-what-to-do-after-an-alert)
7. [Evidence: how well does it work](#7-evidence-how-well-does-it-work)
8. [Settings and accessibility](#8-settings-and-accessibility)
9. [Keyboard shortcuts](#9-keyboard-shortcuts)
10. [Real past patients](#10-real-past-patients)
11. [Connecting real sensors](#11-connecting-real-sensors)
12. [Privacy](#12-privacy)
13. [If something goes wrong](#13-if-something-goes-wrong)
14. [Word list](#14-word-list)
15. [Research pages](#15-research-pages)

## 1. What Prodrome does

**Sepsis** is when the body's reaction to an infection starts to damage its own organs. It can be deadly, and it is easier to treat
when it is found early.

Prodrome looks for early signs in three steps:

1. **Listen.** It reads heart rate, oxygen, breathing and temperature. Poor signals are thrown away.
2. **Score.** A small model turns the last few hours into one number: the risk of sepsis.
3. **Warn.** When the risk is high, it shows ALERT. A clinician decides what to do.

**Two ideas we tested that didn't help on real records:**

- **Learning each patient's own normal** didn't improve detection on hourly records. It is untested on 5-minute readings.
- **REVIEW**, a request for a second look, caught 23% of sepsis patients, against 47% without it at the same limit on calls.

Only the simulated practice patients still use them, with the neural networks. The networks have no valid result on real patients.

## 2. Your first five minutes

1. **Start the app.** Follow [Run it](../README.md#run-it) in the README, then open **http://localhost:8765** in your browser.
   The home page opens. Hold the red cell, or scroll, to start the story. **Play the film** at the top plays the whole page by itself in about two minutes; any key, or scrolling, stops it. **Open the ward** opens the app. Sound is off until you turn it on.
2. **Look at the Ward page.** From the home page it opens on the practice patients at hour 25.8, when some beds are on ALERT and one is on REVIEW.
   If it shows real past patients instead, click **Practice patients** at the top right.
3. **Click Bed 4.** The top left says what to do and why.
4. **Drag the slider** under the monitor back to the start and press the play button. You will see the risk stay low, then climb.
   Prodrome alerts at about 14.3 hours, and sepsis starts at about 17.6 hours.
5. **Press Open the checklist** to see the steps that follow an alert.

To go back at any time, click **Ward**. For a short reminder, press **Help** at the top right.

## 3. What the statuses mean

| Status | What it means | What to do |
|---|---|---|
| **ALERT** (red) | Sepsis may be developing. | Get a clinician to see the patient now. Then open the checklist. |
| **REVIEW** (amber) | Practice patients only. Its models disagree, or a signal is poor. We tested this on past records and it didn't help. | Look at the patient and do the one check it asks for. |
| **NO SIGNAL** (black) | The sensors aren't giving usable readings. | Check the sensors and the patient. |
| **CHECK STATUS** (black) | The page received a status it doesn't recognise. | Don't treat it as OK. Check the patient. |
| **CHECK SENSOR** (outlined) | No warning, but a sensor has no reading right now. | Fix the sensor the bed names. |
| **NO RECENT READING** (outlined) | Past patients only: a vital sign wasn't recorded for hours. | Don't treat it as OK. There is no sensor to check in an old record. |
| **LEARNING** (plain text) | Prodrome is still learning this patient's normal. This takes about an hour. | Carry on with routine checks. |
| **OK** (plain text) | No warning from Prodrome right now. | Carry on with routine checks. |

**OK doesn't mean healthy.** It means only that Prodrome has nothing to warn about. If you are worried about a patient, get help
whatever the screen says.

## 4. Ward: who needs help first

**The patient who needs help most fills the screen:** bed, status, what to do, why, and one large number. The other five wait along the bottom
edge as live lines with their bed number and status, always in bed order.

- **Someone else gets worse:** they glide to the centre and the first patient goes back to the edge.
- **Two urgent patients** share the centre, half each. If there are more, a red line at the top names them.
- **Nobody has a warning:** all six are shown together under "No warnings right now". That doesn't mean everyone is healthy.
- **Records that have ended** stay on screen, marked "Left at hour 37".

Status is shown by a shape and a word as well as a colour: red triangle for urgent, amber diamond for a check, white square for no recent reading,
and an open ring for no warning.

The Ward shows one of two groups. The line at the top always says which:

- **Real past ICU patients, replayed.** Six patients from an open research dataset, one reading an hour. They need the dataset on your computer.
  Prodrome's status comes from a simpler model trained on other real patients. NEWS2, a published hospital score, is beside it in the full chart.
  It misses some patients and raises false alarms, and all of them stay visible. [How the six were picked and scored](REAL_WARD.md).
- **Live bed.** If a Jetson is sending readings, its bed joins the practice patients. See [Live bed](#live-bed).
- **Practice patients.** Six simulated patients with Prodrome's status. If the dataset isn't on your computer, the Ward opens here and says why.

| In the centre | Meaning |
|---|---|
| Large sentence | What to do |
| Line under it | The main reason. A thin white line points to the part of the chart it is about |
| Chart | The reading that matters most, over up to 12 hours. The grey band is the usual adult range for past patients, and each patient's own normal for practice patients |
| Large number | The latest value of that reading. If it isn't from this hour, it says how old it is |

**Look at someone else.** Click or tap any patient to bring them to the centre. They stay there until you press **Back to most urgent** or Escape.
If another patient becomes urgent meanwhile, a red line across the top says who and why, with a button to show them. It is also announced to screen
readers, and by sound or voice if you turned those on in Settings.

**See more.** **Other readings and why** shows the other vital signs and the reason. A box means the number is outside the grey band's range.
**Full chart**, or a click in the centre, opens the Patient page. On the keyboard, use Tab or the up and down arrows to choose a patient, then Enter.

**Move through time.** Press play, choose a speed, or drag the slider. Red triangles on it are ALERTs so far, and a white bar is when sepsis began. Click one to go there. On the keyboard, use the left and right arrows and the space bar.

**Skipping ahead.** When fewer than 3 past patients are left, **Skip 6 hours** moves ahead faster.

**What "normal" means.** Prodrome uses one range for each vital sign: this patient's own average, plus or minus 2 standard deviations. For
practice patients, the sentence, the boxes and the grey bands all use it. "Breathing 3 above normal" means 3 above the top of that range.

**Low oxygen on an OK bed.** For practice patients, the Ward says to check the oxygen reading when it is below this patient's normal range, or 91% or less (83% or
less with COPD, a long-term lung disease). Prodrome looks only for sepsis, so an OK bed can still need help.

If a sensor has been silent for 15 minutes longer than the others, the Ward says to check it.

**Links:**

- **New patients**, under the practice patients, replaces the six beds with new simulated patients.
- **Make your own patient** lets you pick a ready-made example and press **Start**. Open **Change the details** to set the age, conditions,
  medicines, how bad the sepsis is, and when it starts.
- **All past records** shows hospital records from research datasets. See [section 10](#10-real-past-patients).

## 5. Patient: how are they, and what should I do

### What to do

This page shows the patient chosen in the Ward, or the most urgent one. At the top:

- **The big sentence:** what to do.
- **The line under it:** the reason. A thin white line points from it to the exact reading it is about.

All the vital signs share one time scale, with one white "now" line through them.

**Real past patients** show heart rate, oxygen, breathing, temperature and blood pressure, one reading an hour, with the NEWS2 score underneath.
The vital sign that matters most is on top and larger. The grey bands are the usual adult range. The page shows when sepsis began only once the
replay gets there. Prodrome's own risk isn't connected yet, so the rest of this section is about practice patients and live beds.

For those, the sepsis risk is at the bottom of the monitor. A high risk doesn't always mean ALERT. If the models disagree or a signal is poor,
Prodrome says REVIEW instead.

### Check one thing

> **Prototype rule, not yet tested.** It doesn't replace clinical judgement. If you are worried about the patient, get help.

This part appears only during a REVIEW, so only for simulated practice patients. It says why Prodrome is unsure and asks for one check:

- **A poor or missing signal:** fix the sensor it names. If you can't, choose to check blood pressure instead.
- **Anything else:** measure the blood pressure and type in the top number (systolic).

| Top number | What Prodrome says |
|---|---|
| 100 or below (the published qSOFA cutoff) | Get a clinician now. This stays until a newer reading is above 100 |
| Above 100 | Keep watching and recheck in 30 minutes. It asks again when the time is up |
| Above 100, with an ALERT in the last 4 hours | Get a clinician. A normal blood pressure doesn't cancel a recent alert |

This check never lowers an ALERT and never changes the risk. The reading is added to the handover note.

### Sepsis checklist

After an alert, **Open the checklist** takes you to Care.

### The monitor

The black panel shows the whole stay: heart rate, oxygen, breathing, temperature and, at the bottom, sepsis risk. They share one time line.

| What you see | Meaning |
|---|---|
| Shaded band | This patient's normal range |
| Thick part of a line | The reading was outside that range |
| Gap | No usable reading. A gap of 15 minutes or more says "signal lost" (or "lost" on a phone) |
| Red or amber upright line | The first ALERT or the first REVIEW. The strip above the lines shows every one |
| Dashed upright line | When sepsis really starts, known only because the patient is simulated. Real monitoring would never show it |
| Dotted line | The level where Prodrome can alert |
| Faint part of the lines | Readings after the moment you have chosen |

The numbers beside the lines are for the moment under the white upright line. "No reading" means the signal was too poor to use. It never
means zero.

- **Point** at any moment to read it. **Click or tap** to move the whole page to that time.
- **Slider:** drag it to any hour.
- **Play button:** watch the stay from that point, drawn like a real monitor. Choose **slow**, **normal** or **fast**.
- **Latest:** jump back to the newest reading.

### Lower on the page

| Section | What is inside |
|---|---|
| **Why Prodrome thinks this** | Which sensors raised the risk and which readings are furthest from normal. Open the link for a rough guess at when sepsis might start, and slow drift |
| **Compare with hospital scores** | When NEWS2, qSOFA and SIRS would have warned |
| **Alert history** | Every ALERT and REVIEW up to the time you are looking at. Press a time to go there, or add a note |
| **Readings and records** | Every other reading, how good each signal was, the nurse's checks and blood tests, and a CSV file for a spreadsheet |

## 6. Care: what to do after an alert

> Always follow your hospital's own protocol. Prodrome never chooses a medicine or a dose. The only amount it works out is the published
> fluid guide of 30 mL per kg.

This page always shows the patient chosen in the Ward. For past and simulated patients it is **for practice only**, and the page says so.

**First-hour sepsis checklist.** It shows one step at a time. Press **Done** or **Skip** to see the next one. The other steps are in the quiet
list beside it, with the hour each was done, and **Undo** brings a step back. Fluids and blood pressure medicines appear as a step only when the
readings call for them. If the patient has no urgent warning, you can still press **Practise the checklist**.

For past and simulated patients, the clock starts when you open the checklist. For a live bed, it starts at the first ALERT.

**Numbers to watch** (press to open). The latest blood pressure, lactate, shock index and hospital scores. A box means a worrying value.

**Medicines that can hide sepsis.** Some medicines and conditions cover up the usual signs:

- **Beta blockers** can stop the heart rate from rising.
- **Paracetamol** can hide a fever for hours.
- **Steroids** can reduce fever and change blood tests.
- **Weak immunity** can mean there is no fever at all.

**Medicines given.** Type the medicine, dose and route, then press **Add**. The time comes from the moment you are looking at.
Antibiotics, fluids and blood pressure medicines tick their checklist step for you.

**Handover note.** A ready-made summary for the next clinician, set out as SBAR: situation, background, assessment, recommendation.
During a long alert it says how long the alert has lasted, instead of guessing when sepsis might start.
**Copy** or **Print** it, and read it through before you use it.

**Score calculator.** Tap one value on each line to work out NEWS2, qSOFA and SIRS. It works without a patient open. **Fill from patient**
copies in the open patient's latest checks.

## 7. Evidence: how well does it work

**There is no approved result for real patients yet, so the page doesn't claim one.** It shows one hollow square for each of the 14,933 past
ICU patients kept for the final test. When the test has been run and the team has approved the result, each patient is sorted into caught,
missed, false alarm or left alone, with the exact numbers, ranges and source beside them.

**What it can't do yet** lists the limits.

**Earlier test on simulated patients** (press to open) compares Prodrome with **NEWS2**, a score that hospitals already use. It shows that the
software works. It doesn't show how well it would do with real patients.

| Result | Meaning |
|---|---|
| Septic patients caught | The share of patients with sepsis who got an alert |
| Typical warning before sepsis | How long before sepsis the alert usually came |
| Extra checks asked for | REVIEWs per patient per day. Lower is better |
| False alarms per patient per day | Alerts for patients who weren't developing sepsis. Lower is better |
| AUROC | How well the risk separates patients with and without sepsis. 1 is perfect, 0.5 is guessing |

In that simulated test Prodrome caught more patients and warned earlier. NEWS2 was better on false alarms and never asked for a REVIEW.

**Full simulated results** compares every method. **Fairness** checks whether it works equally well for every skin tone, age and sex. Light
sensors can be less accurate on darker skin, so this matters.

## 8. Settings and accessibility

| Setting | What it does |
|---|---|
| Theme | For Evidence and Settings: black, light, or the same as your computer. It starts black. Ward, Patient and Care are always black, like a monitor |
| Text size | Makes the whole app bigger |
| High contrast | Stronger text and borders, and underlined links |
| Colour-blind-safe colours | A darker ALERT and a lighter REVIEW. The word is always there too |
| Wider text spacing | More room between letters and lines, which can help with dyslexia |
| Reduce motion | Turns off all animations |
| Alert sound | A short tone for ALERT, REVIEW and an overdue checklist |
| Spoken alerts | Reads status changes out loud |
| Test alert | Plays the tone and the voice once |

**System** (press to open) shows whether the server, the AI model, the sensors and the datasets are ready. **Reset all settings** puts everything back. You can also save your
settings to a file and load them on another computer.

Status changes are announced to screen readers, and every page works without a mouse.

## 9. Keyboard shortcuts

| Key | Action |
|---|---|
| `1` to `5` | Open Ward, Patient, Care, Evidence or Settings |
| `Tab`, then `Enter` | Move to a bed or button and open it |
| `←` `→` | Go back or forward 1 hour. Hold `Shift` for 6 hours. With the monitor selected, one reading at a time |
| `Space` | Play or pause |
| `Home` / `End` | Go to the start or the latest reading |
| `S` | Settings |
| `?` | Help |

## 10. Real past patients

On the Ward page, choose **All past records** to see how sepsis looked in real intensive care patients. The records come from two open
research datasets, with names and dates removed. Filter by who got sepsis, then open a patient to see vital signs, blood tests, when sepsis
began, and the NEWS2 score hour by hour.

- **No Prodrome risk is shown here.** This list shows the records and NEWS2 only. Prodrome's real-record model runs on the six patients under **Real patients**.
- **Some patients are locked.** They are kept for the final test, and nobody should look at them before then.
- **The data isn't included with the app.** Without it this page says so, and the rest of the app still works.

**To add the data:** download each dataset from PhysioNet into `~/prodrome-local/data/raw`, or set `PRODROME_DATA` to another folder. It should
hold `challenge2019/` and `eicu_demo/`. Challenge 2019 also needs the team's private patient lists (`phase3_split/`). The eICU demo needs pandas
(`pip install pandas`) and takes about 10 seconds to open the first time.

## 11. Connecting real sensors

> This part has not been tested with real sensors yet. **Safety:** while sensors touch a person, power the Jetson from a battery and
> connect nothing mains-powered to it.

1. Wire the sensors ([hardware plan](HARDWARE_PLAN.md), [Jetson setup](JETSON_SETUP.md)) and check them:
   `python3 -m prodrome.jetson_sensors --check`
2. Start the app on the laptop: `prodrome-app --receive`. The first time, it makes the laptop's certificate and prints a pairing code. Save that
   code on the Jetson in `~/.prodrome-pair`, and keep it private.
3. Start sending on the Jetson: `python3 -m prodrome.jetson_sensors --continuous --sink send --laptop 192.168.1.20` (use your laptop's address).

### Live bed

The Jetson only reads the sensors and sends vital signs, never pictures. The link is encrypted, and the Jetson checks that it is talking to the
right laptop. The laptop runs the AI. In **Ward**, press **Practice patients** to find the bed.

- **The model fits the sensors.** There are four, one for each set of readings: heart rate and breathing, with or without oxygen and temperature.
  The page names the one in use and says *Trained on ICU records. Not tested with our sensors.*
- **Missing never means normal.** The bed says **Oxygen not measured** or **Temperature not measured** beside any OK. Without a recent heart rate or
  breathing rate there is no risk at all.
- **Type in a reading you took.** Oxygen counts for 2 hours and temperature for 8, from the time it was taken. Then the bed goes back to the
  model without it. Impossible values and times in the future are refused.
- **Chest skin isn't body temperature.** The chest sensor counts only after you type in a thermometer reading, which shows how far apart they are.
- **The first hour** gives no risk. After that the risk uses the middle reading of each hour, so a sudden change takes about half an hour to count.
- **Lost Wi-Fi.** The Jetson keeps up to a day of readings and sends them later with their own times. After 15 minutes without any, the bed asks you to
  check the sensors.

**No sensors yet?** A pretend Jetson sends a simulated patient, marked as simulated, and can break things on purpose:
`python -m prodrome.jetson_sensors --simulate --sink send --laptop 127.0.0.1 --fault no-temp:3-5 --fault no-wifi:7-9 --fault restart:10`

### The older way: the model on the Jetson

`prodrome-record --camera csi --continuous --sink model` runs the model trained on simulated patients on the Jetson itself, and
`prodrome-app --host 0.0.0.0 --live` shows it there. That page isn't encrypted, so use a network you trust. This model has no valid result on real
patients. If readings stop, the bed changes to **NO SIGNAL** within about 90 seconds, or longer without `--continuous`.

**Missing a sensor?** That's fine. A vital sign with no sensor shows **not fitted**, and Prodrome never asks you to check a board you don't
have. The list is made when recording starts, so read its "can measure" line and restart if a board is missing from it. A sensor that fails
later still shows **CHECK SENSOR**. With fewer sensors, Prodrome also misses more.

With the older way, a bed with a camera and one chest temperature sensor, but no pulse board, ECG or finger sensor, uses its own alert settings. In simulated
patients they catch more sepsis than the normal settings, with more false alarms ([results](../results/kit_policy.json)). They haven't been
tested on real patients. After retraining the model, run `python -m prodrome.kit_policy` again; until then the normal settings are used.

**No sensors at all?** `python -m prodrome.jetson_sensors --simulate --sink model` plays a simulated patient as a live bed, as if only the
camera, chest temperature and motion boards were connected. Add `--pulse-board` to include the pulse board.

## 12. Privacy

- Everything stays on your computer. Nothing is sent to the internet.
- Notes, ticks and medicines are kept only in the open browser tab. They are gone when you close or reload it.
- Settings are saved in your browser.
- The camera saves no pictures, only the breathing and pulse signals.
- Sensor recordings save to `prodrome-recordings` in your home folder, outside the project. Set `PRODROME_RECORDINGS` or `--outdir` to change this.
- Never put patient data or recordings in the repository.

## 13. If something goes wrong

| Problem | What to do |
|---|---|
| The page won't open | Check that the app is still running in its window, then open http://localhost:8765 again |
| "Can't reach the Prodrome server" | Start the app again and reload the page |
| My ticks and notes are gone | They are cleared when the page reloads. Copy the handover note first |
| The numbers look old | The slider may be in the past. Press **Latest** |
| A vital sign says "no reading" | On a simulated patient this is normal and passes. On a live bed, check that sensor |
| Lots of REVIEW at the start | Practice patients only: Prodrome is still getting to know the patient |
| No sound | Turn on **Alert sound**, then press **Test alert** once. Browsers need one click before they play sound |
| A real dataset "isn't on this computer" | Add the data ([section 10](#10-real-past-patients)) |
| A sensor shows NOT FOUND | Check its 3.3 V, GND, SDA and SCL wires, then run `sudo i2cdetect -y -r 1` |
| No heart rate from the camera | Add light and keep the face in view |

## 14. Word list

| Word | Meaning |
|---|---|
| Baseline, or "this patient's normal" | The range worked out from this patient's own earlier readings. Practice patients only |
| Blood cultures | A blood test that looks for bacteria |
| Clinician | A doctor, nurse or other trained health worker |
| Drift | Several vital signs slowly moving the way sepsis pushes them |
| Lactate | A blood test. A high value can mean organs aren't getting enough oxygen |
| NEWS2, qSOFA, SIRS | Scores hospitals use to spot very ill patients. For NEWS2, 5 or more means an urgent review |
| Onset | The moment sepsis starts |
| Oxygen (SpO₂) | How much oxygen the blood carries |
| Shock index | Heart rate divided by systolic blood pressure. 1 or more is worrying |
| Simulated | Made up by a computer |
| Systolic | The top number of a blood pressure |
| Vasopressors | Medicines that raise blood pressure |
| Vital signs | Heart rate, breathing rate, oxygen, temperature and blood pressure |

## 15. Research pages

Press **Research** at the top of the app. These pages test Prodrome instead of watching a patient.

- **Search:** press **Search** or Ctrl+K on any page, on a computer, to jump to a page, a bed or a common action.
- **Tables:** press a heading to sort by it.
- **Charts:** press a line's name under a chart to hide it or bring it back.
- **Command Center:** press **Play** to move all six practice beds through time. Press a total, such as "on ALERT", to show only those beds.

| To do this | Open |
|---|---|
| See how it did on real past patients | Real-patient results |
| See the whole ward and what stands out | Command Center |
| Follow a reading from sensor to answer | SI Intelligence Engine |
| Compare Prodrome with other methods on new simulated patients | Research Laboratory |
| Check whether it works equally well for different people | Fairness and Equity |
| Make a patient, or break a sensor | Simulation Studio |
| See why it gave one answer | Explainability |
| Check whether new patients differ from the old ones | Model Monitoring |
| Check your own table of vital signs, or test simple models on it | Dataset Explorer |
| Compare a live bed with the patients the model learned from | Model Monitoring |
| See who did what, save a model version, or delete old files | Safety and Governance |
| Show the project to someone | Publication Center, then **Start the demonstration**, or the guided tour in **Help** |
| See what isn't built yet | Roadmap |

Longer runs work in the background and show how much time is left. Results are saved on your computer. **Reproduce** runs an experiment
again and tells you whether the result is the same. [What is built and what isn't](FEATURES.md) lists the gaps.

### Protect it

Everything here is off until you turn it on. It is a prototype and no security expert has checked it, so don't put real patient data in it.

| To do this | Type this |
|---|---|
| Make people sign in | `prodrome-access add NAME --role admin`, or use the form in Safety and Governance |
| Encrypt the connection | `prodrome-app --host 0.0.0.0 --https`. Browsers warn once, because the certificate is home-made |
| Encrypt saved files | `prodrome-app --encrypt`. **A forgotten passphrase can't be recovered** |
| Encrypt a live bed's records too | Set `PRODROME_PASSPHRASE` to the same passphrase before starting the recorder. This covers raw recordings too |
| Open an encrypted recording | `prodrome-access unlock FILE`. It makes a readable copy, so delete that when you are done |

After 30 minutes without use a screen still shows its bed but can't change anything. After 8 hours it asks you to sign in again.

| Role | Can |
|---|---|
| `viewer` | See everything, change nothing |
| `care` | Also restart a patient's baseline |
| `researcher` | Also run and edit experiments |
| `admin` | Everything, including accounts, model versions and training |

### Several live beds

Start each extra recorder with its own name, such as `prodrome-record --sink model --bed 2`. The bed appears on the Ward by itself.
**Restart baseline**, beside the patient's name, makes Prodrome learn that patient's normal again. There is no risk for the next hour.
