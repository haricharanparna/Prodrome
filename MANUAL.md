# Prodrome user manual

Prodrome watches a patient's pulse, temperature and breathing, learns what is normal for *that*
person, and warns early when the pattern looks like developing sepsis. When it is not confident it
says **"I don't know, please review"** instead of raising an alarm.

> **Research prototype.** Everything shown comes from simulated patients unless a live Jetson bed is
> connected. It is not a medical device and must not be used for clinical decisions.

---

## 1. Starting the app

```bash
pip install -e .
prodrome-app            # or: python -m prodrome.server
```

Open **http://localhost:8765** in a browser. On the Jetson, use the Jetson's address from a laptop on the
same Wi-Fi: start the server with `--host 0.0.0.0` and open the link it prints, for example
`http://192.168.1.50:8765/?key=...`. The key keeps other people on the network out.

## 2. The screen at a glance

- **Top bar:** the patient you have open, and their status pill:
  - **OK** (green): nothing unusual.
  - **REVIEW** (amber): the model is unsure. Please look at the patient.
  - **ALERT** (red): a sustained rise in sepsis risk.
  - **learning baseline** (grey): the first hours, while Prodrome learns the person's normal.
- **Tabs:** described below. Tabs that need a patient stay greyed out until you open one.
- **? button:** help and keyboard shortcuts.

## 3. Tabs

| Tab | What it is for |
|---|---|
| **Ward** | Six beds at once, sorted with the most worrying first. Click a bed to open it. A **live bed** card appears when the Jetson is streaming. |
| **Patient** | Make your own simulated patient: age, sex, skin type, weight, conditions, medicines, and whether they develop sepsis. Press **Start monitoring**. |
| **Monitor** | The main view: risk over time with its uncertainty, the alert threshold, the current vital signs, and the progression estimate ("40% chance of onset within 6 h…"). Use the slider or **Replay** to move through time. |
| **Vitals** | Each vital sign over time, either raw or as drift from the person's own baseline. Click the chips to choose signals. |
| **Why** | Which sensor groups (pulse, temperature, breathing) pushed the risk up, and by how much. |
| **Clinical** | The nurse's ward observations and blood tests with NEWS2, qSOFA and SIRS, for comparison. You can add your own reading; the scores are calculated instantly. |
| **Alerts** | Every ALERT and REVIEW with its time. Add a note to each, and export to CSV. |
| **Care** | The sepsis hour-1 bundle, current triggers, medicine effects, a medication log and a handover summary (see section 4). |
| **Model** | How well the model performs on held-out simulated patients, and the **Fairness** audit by skin type, age and sex. |
| **About** | What Prodrome is and its limits. |
| **Settings** | Display, accessibility and alert options (see section 5). |

## 4. The Care tab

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
| `1`–`9`, `0` | Open a tab, in order |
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
4. A **Live bed** card appears on the Ward tab and updates every 15 seconds. The first hour shows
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

- Patient details you type stay in the browser tab and the local server. Nothing goes to the internet.
- The camera keeps no images: only the breathing and pulse signals derived from them.
- Never put real patient data (ICU datasets or volunteer recordings) in the repository.

## 10. Troubleshooting

| Problem | Fix |
|---|---|
| "Can't reach the Prodrome server" | Start it with `prodrome-app` and reload the page. |
| A sensor shows NOT FOUND | Check its 3.3 V, GND, SDA and SCL wires, then run `sudo i2cdetect -y -r 1`. |
| Lots of REVIEW at the start | Normal: the baseline needs a few hours. |
| Camera heart rate missing | Improve the lighting and keep the face in view; low light lowers its quality score and it is dropped. |
| No sound for alerts | Turn on **Alert sound** in Settings and click **Test alert** once (browsers need one click before playing sound). |
