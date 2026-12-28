<img src="docs/logos/prodrome-icon.svg" alt="Prodrome logo" width="88">

# Prodrome

[![tests](https://github.com/haricharanparna/Prodrome/actions/workflows/tests.yml/badge.svg)](https://github.com/haricharanparna/Prodrome/actions/workflows/tests.yml)

Prodrome is an early warning system for sepsis, built by FutureMinds SI, a US high school team, for the Presidential SI Challenge. Its SI (Super
Intelligence) watches heart rate, breathing, oxygen, temperature and blood tests, and raises an ALERT with the readings that caused it.

**What we found:** on 14,933 past ICU patients kept back for one final test, it warned for 58% of sepsis patients. NEWS2, a score hospitals
use today, warned for 40% at the same number of calls. [See the full results](#what-we-found-so-far).

> **Research prototype, shown on real past ICU patients. Not a medical device, and not for clinical decisions.** The SI in the Ward is five
> models that vote. The bedside sensors aren't validated. The webcam, movement and temperature sensors run on our Raspberry Pi 3, and the webcam has had one early check (64 beats a minute, 60 counted by hand).

## Run it

You need [Python](https://www.python.org/downloads/) 3.10 or newer and [Git](https://git-scm.com/downloads). The install downloads
PyTorch, so it can take a few minutes. Both models are included: the live bed's, and the Ward's (`results/ward_model.joblib`), our best one. The Ward's
needs scikit-learn 1.9. It holds learned rules, not patient records. To see it run, add the [open patient data](docs/MANUAL.md#add-the-real-patients).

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

The home page opens first. Scroll to see what sepsis is, how Prodrome works and one example patient's night. To go straight to the app, press **Open the ward** or open **http://localhost:8765/app**.

## What we found so far

**One final test, on 14,933 past ICU patients, 530 of them with sepsis.** They were locked away until every choice was made. The numbers in brackets are 95% ranges.

| | Calls a day for each patient | Sepsis patients caught | Caught minus false alarms |
|---|---|---|---|
| **Prodrome, the Ward's setting** | 0.44 | 58% (54 to 63) | 33% (28 to 36) |
| NEWS2, tuned to the same number of calls | 0.44 | 40% (36 to 44) | 18% (13 to 22) |
| **Prodrome, about one call a day** | 0.89 | 78% (75 to 82) | 32% (29 to 36) |
| **Prodrome, about as many calls as NEWS2** | 1.60 | 87% (85 to 90) | 25% (23 to 28) |
| NEWS2 at 5 or more, the usual rule | 1.65 | 74% (70 to 78) | 22% (18 to 26) |

"Caught" means an ALERT in the 12 hours before sepsis. "Minus false alarms" takes away the share of patients without sepsis who had an ALERT in the same hours.

**The answer:** version 4 catches more sepsis patients than NEWS2 at about the same number of calls, but once false alarms are taken away that gap is not clear. At the Ward's quieter setting it is clearly ahead both ways.

**Read these with care.** At the Ward's setting it missed 42% of the sepsis patients. The model reads blood tests, which our sensor kit can't take, and at a new hospital it does less well.

**At a hospital it didn't learn from,** it still ranked patients better than NEWS2 in both directions of a swap between two hospitals, but not on a small set from other US hospitals. Its alert level must be set
again at each hospital.

Reports: [the final test](results/final/report.md), [earlier validation](results/v4_validation/report.md) and [new hospitals](results/outside_hospitals/report.md).

**Two ideas we tested that didn't help.** Asking for a second look when the model is unsure (REVIEW) caught 23% of sepsis patients in past ICU
records, against 47% without it, so it is off for real patients. Comparing patients with their own normal didn't improve detection on real
hourly records, and it is untested on 5-minute readings. Only live beds still use both.

Live beds use a separate network, trained on simulated patients. It has no valid real-patient result.

## What you'll see

**The Ward needs real records, which can't be shared in this repository.** Without them it says so, and the other pages still work.
[How to add them, or carry a demo pack on a USB stick](docs/MANUAL.md#add-the-real-patients).

| Tab | What it's for |
|---|---|
| **Ward** | Who needs help first, and why, in one list, with the chosen patient's chart below. It replays real past ICU patients, once you have added the open dataset |
| **Patient** | One patient's full chart, with the SI's risk and reasons, the NEWS2 breakdown and a timeline |
| **Care** | What to do after an alert: checklist, medicines given, handover note and score calculator |
| **Evidence** | How well it works on real past patients, fairness, limits and how it works |
| **Settings** | Theme, text size, accessibility and sound |
| **Research** | Experiments, fairness, simulation, explanations, monitoring, data checks, safety, reports and a guided demonstration |

New here? Read [Your first five minutes](docs/MANUAL.md#2-your-first-five-minutes), or press **Help** in the app.

## What's in this repository

| Folder | What's inside |
|---|---|
| [prodrome](prodrome) | The app, the SI and the sensor code. The web pages are in `prodrome/ui` |
| [web](web) | The code for the opening page |
| [docs](docs) | Guides, and the [plans](docs/plans) we wrote before each test |
| [results](results) | The two trained models, and a report for every test |
| [tests](tests) | Automatic tests |
| [tools](tools) and [notebooks](notebooks) | Extra scripts |

## Guides

- **Use it:** [user guide](docs/MANUAL.md)
- **Build the kit:** [hardware plan](docs/HARDWARE_PLAN.md) and [Raspberry Pi setup](docs/PI_SETUP.md)
- **Go deeper:** [technical details](docs/DETAILS.md), [what is built and what isn't](docs/FEATURES.md) and [how each feature was tested](docs/FEATURE_CHECKLIST.md)
- **Check our work:** [data rules](docs/plans/DATA_RULES.md), [final test plan](docs/plans/FINAL_TEST_PLAN.md), [real-data plan](docs/plans/PHASE3_PLAN.md) and [volunteer experiment](docs/EXPERIMENT.md)

## For developers

The home page is built with React, and the finished files are already in `prodrome/ui/home`, so the app never needs Node. To change it, install
[Node.js](https://nodejs.org) 22 or later, edit `web/src`, then run `npm install` and `npm run build` in `web`.

```bash
python -m pip install -e ".[model,dev]"
python -m pytest -q
```

Never commit patient data or recordings. Recordings save to `prodrome-recordings` in your home folder, outside this project.

Apache 2.0: see [LICENSE](LICENSE). Data credits are in the [technical details](docs/DETAILS.md#real-data-results-and-credit).
