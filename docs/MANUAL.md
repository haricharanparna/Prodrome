# Prodrome user manual

Prodrome watches a patient's pulse, temperature and breathing, learns what is normal for *that*
person, and warns early when the pattern looks like developing sepsis. When it is not confident it
says **"I don't know, please review"** instead of raising an alarm.

> **Research prototype.** Everything shown comes from simulated patients unless a live Jetson bed is
> connected. It is not a medical device and must not be used for clinical decisions.

---

## 1. Starting the app

```bash
pip install -e ".[model]"
prodrome-app            # or: python -m prodrome.server
```

Step-by-step instructions for Windows and Mac are in the [README](../README.md#run-it).
Open **http://localhost:8765** in a browser. On the Jetson, use the Jetson's address from a laptop on the
same Wi-Fi: start the server with `--host 0.0.0.0` and open the link it prints, for example
`http://192.168.1.50:8765/?key=...`. The key keeps other people on the network out.

## 2. The screen at a glance

- **Top bar:** the patient you have open, and their status pill:
  - **OK** (green): nothing unusual.
  - **REVIEW** (amber): the model is unsure. Please look at the patient.
  - **ALERT** (red): a sustained rise in sepsis risk.
  - **learning baseline** (grey): the first hours, while Prodrome learns the person's normal.
- **Tabs:** five, described below. Patient and Care fill in once you open a bed.
- **? button:** help and keyboard shortcuts.

## 3. Tabs

| Tab | What it is for |
|---|---|
| **Ward** | Every bed in one list, most urgent first, with the reason and the time since the last good reading. Click a bed to open it. A **live bed** joins the list when the Jetson is streaming. **New ward** makes six new simulated beds. |
| **Patient** | Everything about the open patient on one page (see below). |
| **Care** | The sepsis hour-1 checklist, medication log, handover note and score calculator (see section 4). |
| **Evidence** | Results on simulated test patients, the fairness audit, the limits, and About. |
| **Settings** | Display, accessibility and alert options (see section 5). |

**Ward order.** ALERT, then REVIEW, then a status the page doesn't recognise, then NO SIGNAL, then beds that had an alert
earlier, then OK beds, then beds still learning. Ties go to the higher risk. A sensor that has been silent for 15 minutes
longer than the others is named.

**Demo patient.** Press **Demo patient** (on Ward or Patient) to make your own simulated patient: age, sex, skin type,
weight, conditions, medicines, and whether they develop sepsis. Then press **Start monitoring**.

### Real ICU records

In **Ward**, choose **Real ICU records** to browse past patients from two open, de-identified datasets. You can filter by outcome and
hospital, and open a record to see its vital signs, blood tests, sepsis onset and hourly NEWS2.

- **No Prodrome risk is shown.** The app's model learned from simulated patients, so its score for a real patient would mean nothing yet.
- **Some patients are locked.** Only Phase 3 training patients from Challenge 2019 are shown. The final test patients can't be opened.
- **The data isn't in this repository.** Download each dataset from PhysioNet into `~/prodrome-local/data/raw`, or set `PRODROME_DATA`
  to another folder. It should hold `challenge2019/` and `eicu_demo/`. Challenge 2019 also needs the team's private patient lists
  (`phase3_split/`). The eICU demo needs pandas (`pip install pandas`) and takes about 10 seconds to open the first time.

### The Patient page, from the top

1. **Status and What changed.** One sentence about the main vital sign furthest from this patient's normal, and where it is
   heading, such as "Heart rate is 18 above this patient's normal and rising for 2 hours." It uses half-hour averages, so one
   odd reading doesn't decide it.
2. **Check one thing.** Only during a REVIEW (see below).
3. **Risk.** Risk over time with its uncertainty, the alert threshold, and the estimate of when onset is likely. Use the slider or
   **Replay** to move through time. **Export CSV** saves every record.
4. **Vitals.** The tiles show the latest values. The charts show each one over time, as values or compared with the person's
   normal. A vital with no usable reading says **no reading**.
5. **Why.** Which sensors pushed the risk up, and by how much.
6. **Score comparison.** NEWS2, qSOFA and SIRS from the nurse's observations. You can add your own reading.
7. **Alert history.** Every ALERT and REVIEW with its time. You can add a note to each.

The buttons under *What changed* jump to each part.

### Check one thing

> **Prototype rule, not yet tested.** It doesn't replace clinical judgement. If you are worried about the patient, get help.

During a REVIEW, Prodrome says why it is unsure and asks for one quick check:
- **Poor or missing signal:** it asks you to fix that sensor. If you can't, you can check blood pressure instead.
- **Otherwise:** it asks for a blood pressure. Type the top number (systolic).
  - **100 or below** (the published qSOFA cutoff): "Get a clinician now". This stays until a newer reading is above 100.
  - **Above 100:** "Keep watching, recheck in 30 minutes". When the 30 minutes are up it asks again.
  - **Above 100, but there was an ALERT in the last 4 hours:** it still says to get a clinician.

It never lowers an ALERT and never changes the risk score. The reading is added to the handover note.

## 4. The Care tab

The score calculator (NEWS2, qSOFA and SIRS) works without a patient open. The rest needs one.

**Hour-1 bundle.** The clock starts at the first ALERT. Tick each step as it is done; ticks are stamped
with the replay time, and the clock turns red if the bundle is not finished within an hour. Steps that
the current readings do not call for (fluids, vasopressors) are greyed out but can still be ticked.

**Triggers right now.** Blood pressure, lactate, shock index, qSOFA and NEWS2 from the latest ward
observations, with the fluid volume for the patient's weight (30 mL/kg). It says whether fluids are
indicated by the current readings.

**Medicines and the readings.** Some medicines hide the signs of sepsis. Prodrome explains how for the
patient's own medicines and conditions:
- **Beta blockers** stop the heart rate rising, so Prodrome looks at heart rate *relative to the person's
  baseline*.
- **Paracetamol** hides fever for hours, so the temperature *trend* and the core-to-finger gap matter more.
- **Steroids** blunt fever and raise the white cell count.
- **Weak immunity** may give no fever at all.

**Medication log.** Type a medicine (suggestions appear), the dose as prescribed and the route, then press
**Log at current time**. Antibiotics, fluid boluses and vasopressors tick their bundle step automatically,
and the time from first alert to first antibiotic is shown. **Export CSV** saves the log.
Prodrome never suggests drugs or doses: always follow the prescription and local guidelines.

**Handover (SBAR).** A ready-made Situation, Background, Assessment, Recommendation summary of the
patient, including the bundle and medicines. **Copy** it or **Print** it.

## 5. Settings and accessibility

| Setting | What it does |
|---|---|
| Theme | Automatic (follows your computer), light or dark |
| Text size | Normal, large or extra large: the whole app scales |
| High contrast | Stronger text and borders, underlined links |
| Colour-blind-safe colours | Okabe-Ito palette, so ALERT, REVIEW and OK stay distinct |
| Readable font | Wider letters and spacing, which helps with dyslexia |
| Reduce motion | Turns off animations (also follows your computer's setting) |
| Alert sound | A short tone when a patient moves to ALERT or REVIEW |
| Spoken alerts | Reads status changes aloud |

Also built in:
- **Screen readers:** status changes are announced, tabs and form fields are labelled, and a
  **Skip to content** link appears on the first Tab key press.
- **Keyboard:** everything works without a mouse (see below).
- **Printing:** printing a tab hides the menus and buttons.

Settings are saved in this browser only.

## 6. Keyboard shortcuts

| Key | Action |
|---|---|
| `1`–`5` | Open Ward, Patient, Care, Evidence or Settings |
| `Tab`, then `Enter` | Move to a bed, tile or button and open it |
| `←` `→` on the tab bar | Move between tabs |
| `Space` | Play or pause the replay |
| `←` `→` | Step 1 hour back or forward (`Shift` for 6 hours) |
| `Home` / `End` | Jump to the start or the latest reading |
| `S` | Settings |
| `?` | Help |

## 7. Using the live hardware

1. Wire the sensors and check them: `python3 -m prodrome.jetson_sensors --check`
   (see [HARDWARE_PLAN.md](HARDWARE_PLAN.md) and [JETSON_SETUP.md](JETSON_SETUP.md)).
2. Start recording: `prodrome-record --camera csi --continuous --sink model`. The pulse board (SEN-15219)
   and motion board (LIS3DH, MPU-6050 or LSM6DSO) are found automatically.
3. Start the app with `prodrome-app --host 0.0.0.0 --live` and open the link it prints, with the Jetson's address
   filled in. The link contains an access key. The connection is not encrypted, so use a trusted network.
4. A **Live bed** joins the Ward list and updates every 15 seconds. The first hour shows
   *learning baseline*; risk scores start after that. With `--continuous`, vital signs refresh every 30 seconds and
   the risk is recalculated every 5 minutes. If readings stop, or no sensor gives a usable
   reading, the bed shows **NO SIGNAL** instead of OK, within about 90 seconds with `--continuous`. Without it there is
   only one reading every 5 minutes, so it takes longer. **CHECK STATUS** means the page didn't recognise the status:
   check the patient. A bed fed by `prodrome-receive --simulate` is labelled *Simulated patch*.

**Safety:** while sensors touch a person, power the Jetson from a battery and connect nothing
mains-powered to it.

## 8. Reading the numbers

- **Risk** (0 to 1) is a calibrated probability that sepsis is developing, from an ensemble of models.
  The shaded band is how much the models disagree.
- **REVIEW** means the uncertainty is too high to say either way. It is not a failure: it is the system
  being honest.
- **Progression** gives two things: the chance of onset within 6 and 24 hours, and, *if* it develops,
  when it is most likely.
- **NEWS2 / qSOFA / SIRS** are the standard bedside scores, shown so you can compare.

## 9. Privacy

- Recordings save to `prodrome-recordings` in your home folder, outside the project, so they can't be committed by accident.
  Set `PRODROME_RECORDINGS` or `--outdir` to use another folder.
- Patient details you type stay in the browser tab and the local server. Nothing goes to the internet.
- The camera keeps no images: only the breathing and pulse signals derived from them.
- Never put patient data (ICU datasets or volunteer recordings) in the repository.

## 10. Troubleshooting

| Problem | Fix |
|---|---|
| "Can't reach the Prodrome server" | Start it with `prodrome-app` and reload the page. |
| A sensor shows NOT FOUND | Check its 3.3 V, GND, SDA and SCL wires, then run `sudo i2cdetect -y -r 1`. |
| Lots of REVIEW at the start | Normal: the baseline needs a few hours. |
| Camera heart rate missing | Improve the lighting and keep the face in view; low light lowers its quality score and it is dropped. |
| "Isn't on this computer" in Real ICU records | Download the dataset (see *Real ICU records* in section 3). The rest of the app works without it. |
| No sound for alerts | Turn on **Alert sound** in Settings and click **Test alert** once (browsers need one click before playing sound). |
