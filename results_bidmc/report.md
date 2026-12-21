# Prodrome on real hospital recordings (BIDMC)

> 53 ICU patients, 424 one-minute windows. Reference = the bedside monitor's own numbers (pulse from its oximeter, breathing from chest impedance). Data: BIDMC PPG and Respiration Dataset (Pimentel et al., IEEE TBME 2017), PhysioNet, ODC-BY licence.

| What | Windows used | Kept | Mean abs. error | Bias | 95% limits of agreement | Within 5 bpm / 3 br/min |
|---|---|---|---|---|---|---|
| Pulse rate, every window | 424 | 100% | 0.8 bpm | +0.3 | -3.8 to +4.5 | - |
| Pulse rate, quality gate passed | 424 | 100% | 0.8 bpm | +0.3 | -3.8 to +4.5 | 99% |
| Breathing from PPG, every window | 424 | 100% | 6.7 breaths/min | -3.5 | -18.7 to +11.7 | - |
| Breathing from PPG, confident only | 270 | 64% | 6.0 breaths/min | -3.7 | -17.5 to +10.1 | 42% |
| Breathing from PPG, fused method (new) | 424 | 100% | 4.2 breaths/min | +0.9 | -12.3 to +14.2 | 59% |
| Breathing from PPG, fused, even-numbered patients only (fair test) | 208 | 49% | 4.5 breaths/min | +0.8 | -13.0 to +14.6 | 57% |
| Breathing from chest trace | 424 | 100% | 1.2 breaths/min | +0.1 | -6.0 to +6.2 | - |

Notes: the monitor's breathing rate is itself an estimate from chest impedance, not a hand count, so part of the disagreement is the reference's. The fused method's 12/min floor was chosen on odd-numbered patients; the even-numbered row is the fair test. Windows where the monitor reported no value are skipped.
