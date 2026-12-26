# Prodrome

[![tests](https://github.com/haricharanparna/Prodrome/actions/workflows/tests.yml/badge.svg)](https://github.com/haricharanparna/Prodrome/actions/workflows/tests.yml)

Early warning for sepsis from low-cost bedside sensors. Prodrome watches heart rate, breathing, oxygen and temperature, and raises an
ALERT with the readings that caused it.

**Two ideas we tested that didn't help.** Asking for a second look when the model is unsure (REVIEW) caught 23% of sepsis patients in past ICU
records, against 47% without it, so it is off for real patients. Comparing patients with their own normal didn't improve detection on real
hourly records, and it is untested on 5-minute readings. Only live beds still use both.

> **Research prototype, shown on real past ICU patients. Not a medical device, and not for clinical decisions.** It hasn't been tested
> on real sensors, and its network has no valid real-patient result. A simpler model was checked on past ICU records: [validation results, not final](results_v4_validation/report.md).

## Run it

You need [Python](https://www.python.org/downloads/) 3.10 or newer and [Git](https://git-scm.com/downloads). The install downloads
PyTorch, so it can take a few minutes. The trained model is included.

**Windows** (PowerShell)
```powershell
git clone https://github.com/haricharanparna/Prodrome.git
cd Prodrome
py -m venv .venv
.venv\Scripts\python -m pip install -e ".[model]"
.venv\Scripts\prodrome-app
```

**Mac** (Terminal)
```bash
git clone https://github.com/haricharanparna/Prodrome.git
cd Prodrome
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[model]"
.venv/bin/prodrome-app
```

Then open **http://localhost:8765**. Press `Ctrl+C` in the window to stop it. Next time, run only the `cd` line and the last line.

The home page opens first. Scroll to see what sepsis is, how Prodrome works and one simulated patient's night. To go straight to the app, press **Open the ward** or open **http://localhost:8765/app**.

## What we found so far

On 6,175 past ICU patients, 230 of them with sepsis. The numbers in brackets are 95% ranges.

| | Calls a day for each patient | Sepsis patients caught | Caught beyond luck |
|---|---|---|---|
| **Prodrome, the Ward's setting** | 0.48 | 63% (57 to 69) | 38% (32 to 44) |
| NEWS2, tuned to the same number of calls | 0.48 | 50% (44 to 57) | 23% (16 to 31) |
| **Prodrome, about one call a day** | 0.96 | 82% (77 to 87) | 33% (28 to 38) |
| NEWS2 at 5 or more, the usual rule | 1.76 | 74% (69 to 80) | 19% (14 to 25) |

"Caught" means an ALERT in the 12 hours before sepsis. "Beyond luck" takes away the alarms that would have landed in those hours by chance.

**Read these with care.** They aren't the final test. These patients have been used four times to check our models, so the results may look slightly too good. About one patient in three is missed at the
Ward's setting. The model reads blood tests, which our sensor kit can't take, and at a new hospital it does less well.

**At a hospital it didn't learn from,** it still ranked patients better than NEWS2 in both directions of a swap between two hospitals, but not on a small set from other US hospitals. Its alert level must be set
again at each hospital.

Reports: [our main results](results_v4_validation/report.md) and [new hospitals](results_outside_hospitals/report.md).

## What you'll see

**The Ward needs real records, which can't be shared in this repository.** Without them it says so, and the other pages still work.
[How to add them, or carry a demo pack on a USB stick](docs/MANUAL.md#add-the-real-patients).

| Tab | What it's for |
|---|---|
| **Ward** | Who needs help first, and why, as cards or a list. It replays real past ICU patients, once you have added the open dataset |
| **Patient** | One patient's full chart, with the SI's risk and reasons, the NEWS2 breakdown and a timeline |
| **Care** | What to do after an alert: checklist, medicines given, handover note and score calculator |
| **Evidence** | How well it works on real past patients, fairness, limits and how it works |
| **Settings** | Theme, text size, accessibility and sound |
| **Research** | Experiments, fairness, simulation, explanations, monitoring, data checks, safety, reports and a guided demonstration |

New here? Read [Your first five minutes](docs/MANUAL.md#2-your-first-five-minutes), or press **Help** in the app.

## Guides

- [User guide](docs/MANUAL.md)
- [Hardware plan](docs/HARDWARE_PLAN.md) and [Jetson setup](docs/JETSON_SETUP.md)
- [Volunteer experiment](docs/EXPERIMENT.md)
- [What is built and what isn't](docs/FEATURES.md)
- [Every feature, and how it was tested](docs/FEATURE_CHECKLIST.md)
- [Technical details](docs/DETAILS.md): commands, model, code map and data credits
- [Data rules](DATA_RULES.md) and [Phase 3 plan](PHASE3_PLAN.md): the real-data test. Validation is done, the final test is still locked
- [How AI tools were used](AI_USAGE.md)

## For developers

The home page is built with React, and the finished files are already in `prodrome/ui/home`, so the app never needs Node. To change it, install
[Node.js](https://nodejs.org) 22 or later, edit `web/src`, then run `npm install` and `npm run build` in `web`.

```bash
python -m pip install -e ".[model,dev]"
python -m pytest -q
```

Never commit patient data or recordings. Recordings save to `prodrome-recordings` in your home folder, outside this project.

Apache 2.0: see [LICENSE](LICENSE). Data credits are in the [technical details](docs/DETAILS.md#real-data-results-and-credit).
