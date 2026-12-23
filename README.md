# Prodrome

[![tests](https://github.com/haricharanparna/Prodrome/actions/workflows/tests.yml/badge.svg)](https://github.com/haricharanparna/Prodrome/actions/workflows/tests.yml)

Early warning for sepsis from low-cost bedside sensors. Prodrome learns each patient's normal, watches for lasting change,
and says **"please review"** instead of raising an alarm when it isn't sure.

> **Research prototype with simulated patients. Not a medical device, and not for clinical decisions.** It hasn't been tested
> on real sensors, and there is no valid accuracy figure for real patients yet ([why](docs/DETAILS.md#real-data-results-and-credit)).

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

## What you'll see

| Tab | What it's for |
|---|---|
| **Ward** | Every bed, most urgent first, with the reason and the time since the last good reading. Also real, past ICU records, if you have the open datasets |
| **Patient** | Status, what changed, one quick check when Prodrome is unsure, risk, vitals and why |
| **Care** | Sepsis checklist, medication log, handover note and score calculator |
| **Evidence** | Results on simulated patients, fairness, limits and About |
| **Settings** | Theme, text size, contrast, sound and keyboard |

Click a bed to open it, or press **Demo patient** to make your own.

## Guides

- [User manual](docs/MANUAL.md)
- [Hardware plan](docs/HARDWARE_PLAN.md) and [Jetson setup](docs/JETSON_SETUP.md)
- [Volunteer experiment](docs/EXPERIMENT.md)
- [Technical details](docs/DETAILS.md): commands, model, code map and data credits
- [Data rules](DATA_RULES.md) and [Phase 3 plan](PHASE3_PLAN.md): the real-data test, planned but not run
- [How AI tools were used](AI_USAGE.md)

## For developers

```bash
python -m pip install -e ".[model,dev]"
python -m pytest -q
```

Never commit patient data or recordings. Recordings save to `prodrome-recordings` in your home folder, outside this project.

Apache 2.0: see [LICENSE](LICENSE). Data credits are in the [technical details](docs/DETAILS.md#real-data-results-and-credit).
