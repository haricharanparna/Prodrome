# Prodrome user guide

This guide explains what Prodrome shows and what to do with it. You don't need any medical or computer background.

> **Research prototype.** The patients in the ward are real people from past hospital records, with names and dates removed. They are not
> being treated now. Prodrome is not a medical device, it hasn't been tested on real sensors, and it must never be used to make decisions about a real person.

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
16. [How the SI works](#16-how-the-si-works)
17. [About us](#17-about-us)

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

The Ward doesn't use them. Only a live bed still does, with the neural networks, which have no valid result on real patients.

## 2. Your first five minutes

1. **Start the app.** Follow [Run it](../README.md#run-it) in the README, then open **http://localhost:8765** in your browser.
   The home page opens. Press the play button on the red cell to play the whole page as a film, or scroll through it yourself. The film runs by itself in about two minutes; any key, or scrolling, stops it. **Open the ward** opens the app. Sound is off until you turn it on.
2. **Look at the Ward page.** Each card is one bed. Red means ALERT, amber means a check. If it says there are no patient records on this
   computer, follow [Add the real patients](#add-the-real-patients) first.
3. **Press the play button** at the bottom. Time moves an hour at a time, and the cards change as each patient gets better or worse.
4. **Click any card** to see every reading for that patient on one chart.
5. **Press Care** at the top to see the steps that follow an alert.

To go back at any time, click **Ward**. For a short reminder, press **Help** at the top right.

## 3. What the statuses mean

| Status | What it means | What to do |
|---|---|---|
| **ALERT** (red) | Sepsis may be developing. | Get a clinician to see the patient now. Then open the checklist. |
| **CHECK PATIENT** (amber) | NEWS2, a score hospitals already use, says this patient needs a check. Prodrome has no ALERT. | Ask a clinician to look at the patient. |
| **SEPSIS BEGAN** (black) | The record says sepsis has started. | Look at whether Prodrome warned first. |
| **REVIEW** (amber) | Live beds only. The models disagree, or a signal is poor. We tested this on past records and it didn't help. | Look at the patient and do the one check it asks for. |
| **NO SIGNAL** (black) | The sensors aren't giving usable readings. | Check the sensors and the patient. |
| **CHECK STATUS** (black) | The page received a status it doesn't recognise. | Don't treat it as OK. Check the patient. |
| **CHECK SENSOR** (outlined) | No warning, but a sensor has no reading right now. | Fix the sensor the bed names. |
| **NO RECENT READING** (outlined) | Past patients only: a vital sign wasn't recorded for hours. | Don't treat it as OK. There is no sensor to check in an old record. |
| **LEARNING** (plain text) | Prodrome is still learning this patient's normal. This takes about an hour. | Carry on with routine checks. |
| **OK** (plain text) | No warning from Prodrome right now. | Carry on with routine checks. |

**OK doesn't mean healthy.** It means only that Prodrome has nothing to warn about. If you are worried about a patient, get help
whatever the screen says.

## 4. Ward: who needs help first

**Research is in the menu on every page** (or press 6). The foot of each page links to the research behind it. **Help** has common questions you
can search, and the same list is in Research under Questions and answers.

**One list, one row per bed, in bed order.** Click **Prodrome sepsis risk** at the top of the list to put the highest first, or **Bed** to go back. The line at the top says how many patients need help. Each row shows the status, the
main reason, the latest vital signs and the SI's sepsis risk, with how it compares with the alert line. An arrow marks a reading that is too high or too low for a usual adult, and
a small "2 h" means it is 2 hours old. Status is shown by a shape and a word as well as a colour. On a phone, the vital signs are in the chart below.

Under the reason, "Raised at hour 10" says when the warning began. On a laptop, the small line in the navy column is the SI's risk over the
last 12 hours, and the dashed line is its alert line.

**Click a row** to see that patient's chart under the list. Point at the chart to read every
vital sign at the same hour. Until you choose, it shows the most urgent patient. On the keyboard, use Tab or the
up and down arrows, then Enter.

**Click a bed's SI number** (or the "SI risk" button on the chart) to see the SI's risk hour by hour, with NEWS2, a hospital score, below it to compare. Each has its alert line.
Beside each one is what is behind it now: the points that make up NEWS2, and how many times each reading raises the SI's risk. Click a vital sign
there to see its line.

**Blood tests**, on the same chart, puts the results most linked to sepsis first. An arrow means outside the typical adult range, and "not taken" means no result in the last 24 hours. Each hospital's lab has its own ranges.

**Mark as seen** shows that somebody has looked at a warning, and when. It doesn't switch the warning off, and a new warning has to be seen again. Press it again to undo. It is forgotten when the page closes.

**How far back:** under the chart, choose 6, 12 or 24 hours, or All. A red line across the chart marks when an ALERT was raised. "+8 in 4 h" beside a number means it rose by 8 in 4 hours.

**ALERTs so far**, in the navy panel on taller screens, lists the hours. Click one to go there. **Next unseen**, at the top, opens the next patient whose warning nobody has marked as seen.

| In the chart | Meaning |
|---|---|
| Large sentence | What to do. The line under it is the main reason |
| One row per vital sign | The line over the last 12 hours, or as far back as you choose, with the usual range shaded, and the latest number. **High** or **Low** is written beside it. "2 h ago" means that reading is 2 hours old, and **no reading** means there is none |
| Navy panel marked SI | The SI's sepsis risk, whether it is rising, the level where it alerts (the dashed line), what raises it most, and how many of its five models are at that level. The navy column in the list is the same risk (white in the black theme) |
| Prodrome | When it first raised an ALERT, and how many so far. If a check comes from NEWS2, a hospital score, it says so |

The risk numbers look small because sepsis is rare in any one hour. What matters is whether the risk passes the alert line. **How the SI works**
explains it in four steps.

**Full chart** shows everything about the patient. **Checklist** opens the steps to work through.

**Move through time.** Press play, choose a speed, or drag the slider. Red triangles on it are ALERTs so far, and a black bar is when sepsis
began. Click one to go there. On the keyboard, use the left and right arrows and the space bar. When fewer than 3 patients are left, **Skip 6
hours** moves ahead faster.

**First visit.** One line at the top offers the tour and the user guide. Press **Got it** to hide it for good.

**Coming back.** Open Research or any other page and return: the Ward is at the same hour, with the same bed open. This lasts until you close the
tab. Press **Prodrome** at the top left to see the opening again.

**Find or compare** opens a panel with totals, a search, two patients side by side, and everything that has happened so far.

**Who the patients are.** Six past ICU patients from an open research dataset, one reading an hour. Prodrome's status comes from a simpler
model trained on other real patients. It misses some patients and raises false alarms, and all of them stay visible.
[How the six were picked and scored](REAL_WARD.md).

**At the top right:** **All records** shows more hospital records: see [section 10](#10-real-past-patients). **Live beds** appears only when a
sensor kit is sending readings: see [Live bed](#live-bed).

### Add the real patients

**The quick way: a demo pack.** It holds the six patients' records and the SI's file, without patient numbers.

1. On a computer where the Ward works: `python -m prodrome.demo_pack make <file.zip>`. Save it outside the project folder.
2. Carry it on a USB stick. **Never put it on GitHub.** Only open a pack your own team made.
3. On the other computer: `python -m prodrome.demo_pack open <file.zip>`, then start Prodrome as usual.

**All records** stays empty with a pack. For everything, add the full dataset:

The records can't be shared in this project, so each computer needs its own copy.

1. Download the open [Challenge 2019](https://physionet.org/content/challenge-2019/) training data into `data/challenge2019`.
2. Make the patient lists: `python -m prodrome.phase3.split --root data/challenge2019 --used <list of used patients>`. It stops if they
   don't match the project's checksums.
3. Make Prodrome's risk model: `python -m prodrome.icu --remake <an empty folder outside the project>`. This takes about 7 minutes. It saves
   the model only if it matches the published result. This is version 1, which reads four vital signs. Version 4, which also reads blood
   pressure and blood tests, comes with the demo pack. With neither, the Ward uses NEWS2 and says so.

## 5. Patient: how are they, and what should I do

### What to do

This page shows the patient chosen in the Ward, or the most urgent one. At the top:

- **The big sentence:** what to do.
- **The line under it:** the reason. A thin line points from it to the exact reading it is about.

All the vital signs share one time scale, with one "now" line through them.

**Real past patients** show heart rate, oxygen, breathing, temperature and blood pressure, one reading an hour, with the NEWS2 score underneath.
The vital sign that matters most is on top and larger. The grey bands are the usual adult range. The page shows when sepsis began only once the
replay gets there.

**Beside the chart** are the SI's answer and the **NEWS2 score**, with the points for each reading and what the published chart asks staff to do.
**Timeline**, under the chart, lists every ALERT and check so far. Press an hour to go there. **Sepsis checklist** opens Care.

**The SI's answer** is the dark blue box. Press **See how it decided** to see:

- **What moved the SI's risk:** what each reading does to it. The SI works out the risk again as if that reading had been usual.
- **Five models vote:** the SI is five models. Their average is the risk.
- **Try it yourself:** move a slider, and the same SI answers for that reading. It is only a test. The patient's record doesn't change.
  A worse blood test, such as a higher lactate, can never lower the risk.

**Blood tests on file**, under the timeline, lists the results from the last 24 hours. An arrow marks a result outside the typical adult range.

The rest of this section is about live beds.

For a live bed, the sepsis risk is at the bottom of the monitor. A high risk doesn't always mean ALERT. If the models disagree or a signal is poor,
Prodrome says REVIEW instead.

### Check one thing

> **Prototype rule, not yet tested.** It doesn't replace clinical judgement. If you are worried about the patient, get help.

This part appears only during a REVIEW, so only for live beds. It says why Prodrome is unsure and asks for one check:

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

The panel shows the whole stay: heart rate, oxygen, breathing, temperature and, at the bottom, sepsis risk. They share one time line.

| What you see | Meaning |
|---|---|
| Shaded band | This patient's normal range |
| Thick part of a line | The reading was outside that range |
| Gap | No usable reading. A gap of 15 minutes or more says "signal lost" (or "lost" on a phone) |
| Red or amber upright line | The first ALERT or the first REVIEW. The strip above the lines shows every one |
| Dotted line | The level where Prodrome can alert |
| Faint part of the lines | Readings after the moment you have chosen |

The numbers beside the lines are for the moment under the upright line. "No reading" means the signal was too poor to use. It never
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

The bed buttons at the top change patient, as on the Patient page.

> Always follow your hospital's own protocol. Prodrome never chooses a medicine or a dose. The only amount it works out is the published
> fluid guide of 30 mL per kg.

This page always shows the patient chosen in the Ward. For past patients it is **for practice only**, and the page says so.

**First-hour sepsis checklist.** It shows one step at a time. Press **Done** or **Skip** to see the next one. The other steps are in the quiet
list beside it, with the hour each was done, and **Undo** brings a step back. Fluids and blood pressure medicines appear as a step only when the
readings call for them. If the patient has no urgent warning, you can still press **Practice the checklist**.

For past patients, the clock starts when you open the checklist. For a live bed, it starts at the first ALERT.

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

**What we know so far** compares Prodrome with **NEWS2**, a score that hospitals already use, on 14,933 real past ICU patients. This is our
one final test.

| Result | Meaning |
|---|---|
| Sepsis patients caught | The share who had an ALERT in the 12 hours before sepsis |
| False alarms | The share of patients without sepsis who had one in the same hours. Lower is better |
| Caught minus false alarms | The first number minus the second |
| Calls per patient per day | How often staff are called. Lower is better |

At about the same number of calls, Prodrome caught 87% and NEWS2 74%. With false alarms taken away that was 25% against 22%, which is not a clear gap. At the Ward's quieter
setting Prodrome was clearly ahead: 33% against 18% with false alarms taken away. The full numbers are in the [final test report](../results_final/report.md).

**Fairness by age and sex** shows the same numbers for each group. These records don't hold skin tone, so fairness for it is unknown.

**The final test**, at the bottom, sorts each patient into caught, missed, false alarm or left alone at the Ward's setting. Each mark is one patient. Prodrome caught 310 of 530 sepsis patients.

**What it can't do yet** lists the limits. It comes after the results and the fairness table.

## 8. Settings and accessibility

| Setting | What it does |
|---|---|
| Theme | Light, black, or the same as your computer, for every page. It starts light: white with red headings |
| Text size | Makes the whole app bigger |
| High contrast | Stronger text and borders, and underlined links |
| Color-blind-safe colors | A darker ALERT and a lighter REVIEW. The word is always there too |
| Wider text spacing | More room between letters and lines, which can help with dyslexia |
| Reduce motion | Turns off all animations |
| Alert sound | A short tone for ALERT, REVIEW and an overdue checklist |
| Spoken alerts | Reads status changes out loud |
| Test alert | Plays the tone and the voice once |

**System** (press to open) shows whether the server, the SI model, the sensors and the datasets are ready. **Reset all settings** puts everything back. You can also save your
settings to a file and load them on another computer.

**Backup** saves your experiments and research notebook in one file. **Restore a backup** puts them back. It checks the whole file first, never replaces
anything already saved, and marks restored results so you know to repeat them. If you turned on encryption, the backup file itself is **not** encrypted.

Status changes are announced to screen readers, and every page works without a mouse.

## 9. Keyboard shortcuts

| Key | Action |
|---|---|
| `1` to `5` | Open Ward, Patient, Care, Evidence or Settings |
| `6` | Open Research |
| `7` | Open How the SI works |
| `8` | Meet the team |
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
- **Some patients are locked.** They were used once, for the final test, and are never shown.
- **The data isn't included with the app.** Without it this page says so, and the rest of the app still works.

**To add the data:** download each dataset from PhysioNet into `~/prodrome-local/data/raw`, or set `PRODROME_DATA` to another folder. It should
hold `challenge2019/` and `eicu_demo/`. Challenge 2019 also needs the team's private patient lists (`phase3_split/`). The eICU demo needs pandas
(`pip install pandas`) and takes about 10 seconds to open the first time.

## 11. Connecting real sensors

> This part has not been tested with real sensors yet. **Safety:** while sensors touch a person, power the Raspberry Pi from a battery and
> connect nothing mains-powered to it.

1. Wire the sensors ([hardware plan](HARDWARE_PLAN.md), [Raspberry Pi setup](PI_SETUP.md)) and check them:
   `python3 -m prodrome.pi_sensors --check`
2. Start the app on the laptop: `prodrome-app --receive`. The first time, it makes the laptop's certificate and prints a pairing code. Save that
   code on the Raspberry Pi in `~/.prodrome-pair`, and keep it private.
3. Start sending on the Raspberry Pi: `python3 -m prodrome.pi_sensors --continuous --sink send --laptop 192.168.1.20` (use your laptop's address).

### Live bed

The Raspberry Pi only reads the sensors and sends vital signs, never pictures. The link is encrypted, and the Raspberry Pi checks that it is talking to the
right laptop. The laptop runs the SI. In **Ward**, press **Live beds** to find it.

- **The model fits the sensors.** There are four, one for each set of readings: heart rate and breathing, with or without oxygen and temperature.
  The page names the one in use and says *Trained on ICU records. Not tested with our sensors.*
- **Missing never means normal.** The bed says **Oxygen not measured** or **Temperature not measured** beside any OK. Without a recent heart rate or
  breathing rate there is no risk at all.
- **Type in a reading you took.** Oxygen counts for 2 hours and temperature for 8, from the time it was taken. Then the bed goes back to the
  model without it. Impossible values and times in the future are refused.
- **Chest skin isn't body temperature.** The chest sensor counts only after you type in a thermometer reading, which shows how far apart they are.
- **The first hour** gives no risk. After that the risk uses the middle reading of each hour, so a sudden change takes about half an hour to count.
- **Lost Wi-Fi.** The Raspberry Pi keeps up to a day of readings and sends them later with their own times. After 15 minutes without any, the bed asks you to
  check the sensors.

**No sensors yet?** A pretend Raspberry Pi sends a demo patient, marked as a demo, and can break things on purpose:
`python -m prodrome.pi_sensors --simulate --sink send --laptop 127.0.0.1 --fault no-temp:3-5 --fault no-wifi:7-9 --fault restart:10`

### The older way: the model on the Raspberry Pi

`prodrome-record --camera usb0 --continuous --sink model` runs the model trained on practice patients on the Raspberry Pi itself, and
`prodrome-app --host 0.0.0.0 --live` shows it there. That page isn't encrypted, so use a network you trust. This model has no valid result on real
patients. If readings stop, the bed changes to **NO SIGNAL** within about 90 seconds, or longer without `--continuous`.

**Missing a sensor?** That's fine. A vital sign with no sensor shows **not fitted**, and Prodrome never asks you to check a board you don't
have. The list is made when recording starts, so read its "can measure" line and restart if a board is missing from it. A sensor that fails
later still shows **CHECK SENSOR**. With fewer sensors, Prodrome also misses more.

With the older way, a bed with a camera and one chest temperature sensor, but no pulse board, ECG or finger sensor, uses its own alert settings. In simulated
patients they catch more sepsis than the normal settings, with more false alarms ([results](../results/kit_policy.json)). They haven't been
tested on real patients. After retraining the model, run `python -m prodrome.kit_policy` again; until then the normal settings are used.

**No sensors at all?** `python -m prodrome.pi_sensors --simulate --sink model` plays a demo patient as a live bed, as if only the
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
| A vital sign says "no reading" | In a past record, nobody wrote one down. On a live bed, check that sensor |
| Lots of REVIEW at the start | Live beds only: Prodrome is still getting to know the patient |
| No sound | Turn on **Alert sound**, then press **Test alert** once. Browsers need one click before they play sound |
| A real dataset "isn't on this computer" | Add the data ([section 10](#10-real-past-patients)) |
| A sensor shows NOT FOUND | Check its 3.3 V, GND, SDA and SCL wires, then run `sudo i2cdetect -y -r 1` |
| No heart rate from the camera | Add light and keep the face in view |

## 14. Word list

| Word | Meaning |
|---|---|
| Baseline, or "this patient's normal" | The range worked out from this patient's own earlier readings. Live beds only |
| Blood cultures | A blood test that looks for bacteria |
| Clinician | A doctor, nurse or other trained health worker |
| Drift | Several vital signs slowly moving the way sepsis pushes them |
| Lactate | A blood test. A high value can mean organs aren't getting enough oxygen |
| NEWS2, qSOFA, SIRS | Scores hospitals use to spot very ill patients. For NEWS2, 5 or more means an urgent review |
| Onset | The moment sepsis starts |
| Oxygen (SpO₂) | How much oxygen the blood carries |
| Shock index | Heart rate divided by systolic blood pressure. 1 or more is worrying |
| Practice or demo patient | Made by a computer, not a real person |
| Systolic | The top number of a blood pressure |
| Vasopressors | Medicines that raise blood pressure |
| Vital signs | Heart rate, breathing rate, oxygen, temperature and blood pressure |

## 15. Research pages

Press **Research** at the top of the app. The Ward shows what the SI says. Research shows how well it works.

**User guide**, near the top of the sidebar, is a short version of this manual that you can click through. It works without the internet. **Help** opens it too.

**Why it matters** explains sepsis, shows the strongest results, and compares the SI with NEWS2.
**Results** also has a page on how it does for each age group and sex.

- **Sidebar:** press a group, such as **Lab bench** (made-up patients only), to see its pages. On a phone, press **Menu** first. **Back to the Ward** is at the bottom.
- **What to do:** most pages start with the question they answer and one thing to try. **Take me there** goes to the right button.

- **Search:** press **Search** or Ctrl+K on any page, on a computer, to jump to a page, a bed or a common action.
- **Tables:** press a heading to sort by it.
- **Charts:** press a line's name under a chart to hide it or bring it back.
- **Command Center:** the Ward's six real past patients in one table. Press **Play** to move through time. Press a total, such as "on ALERT", to show only those beds.

| To do this | Open |
|---|---|
| Ask a question about Prodrome or a bed | The red blood cell in the bottom right corner of every page after the intro |
| Learn how to use the app | User guide |
| Learn about sepsis | What sepsis is |
| See the strongest results | What it does well |
| Learn what NEWS2 is, try it, and compare it with the SI | NEWS2 and the SI |
| Compare Prodrome with NEWS2, qSOFA and SIRS | Prodrome and other scores |
| See the final test against NEWS2 | SI against the hospital score |
| See how the SI does at hospitals it never learned from | At a new hospital |
| See each claim, its range and what could prove it wrong | How sure are we? |
| See how it did on real past patients | Real-patient results |
| See the whole ward and what stands out | Command Center |
| Compare Prodrome with other methods on new practice patients | Research Laboratory |
| Check whether it works equally well for different people | Fairness and Equity |
| Make a patient, or break a sensor | Practice Studio |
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

## 16. How the SI works

Press **SI** at the top of the app. Everything about how the SI works is here, in eleven steps. Press **Next** at the bottom of each page, or pick a step at the top.
Steps 1 to 9 use real past patients. Steps 10 and 11 are about the bedside SI, which learned from practice patients.

| Step | What you can do |
|---|---|
| 1. What it reads | Press a reading to see what it means and what it does to the risk |
| 2. The 143 clues | See all 143 clues the SI makes from the readings |
| 3. The decision trees | Turn the 4,000 decision trees, watch them add up, and open any tree |
| 4. The vote | Run the five models on one patient, then take a reading away |
| 5. The alert line | Draw a risk and see when the real rule calls an ALERT |
| 6. The reasons | Change a reading and run the real model again |
| 7. Its jobs in the app | Switch the SI off to see what it adds, and read what it never does |
| 8. How it got better | Compare the versions and the ideas that were dropped |
| 9. Beat the SI | Guess which of six patients got sepsis |
| 10. The bedside SI | Follow a reading from sensor to answer |
| 11. Question the bedside SI | See why it gave one answer |

The patient and hour you pick stay with you from page to page. Changing a reading here never changes the Ward.

## 17. About us

Press **About** at the top of the app. It is a small gallery with one framed picture for each of us. Press a frame to walk up to it, or switch the lights off to look around with a torch.

To add your words and photo:

1. Open `prodrome/ui/team/team.json` in Notepad and type between the quotes. An empty line shows "Coming soon".
2. Save your photo in the same folder, named after your id: `hari.jpg`, `aajay.jpg` or `arnav.jpg`. PNG and WebP work too. iPhone HEIC photos need to be saved as JPG first.
3. Refresh the page.

The project is public on GitHub, so only add a photo and facts you're happy for anyone to see.
