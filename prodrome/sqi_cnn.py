"""Optional learned signal-quality model (needs PyTorch). Kept apart from signals.py so the
receiver and feature extraction run on a Raspberry Pi without PyTorch installed."""
import numpy as np
import torch
from torch import nn


# ------------------------------------------------------------ learned quality (small CNN)
class SignalQualityCNN(nn.Module):
    """Tiny 1-D CNN: 30 s PPG window (resampled to 1000 samples) -> P(usable)."""

    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv1d(1, 8, 9, stride=2), nn.ReLU(), nn.MaxPool1d(4),
            nn.Conv1d(8, 16, 9, stride=2), nn.ReLU(), nn.AdaptiveAvgPool1d(1),
            nn.Flatten(), nn.Linear(16, 1))

    def forward(self, x):
        return self.net(x).squeeze(-1)

    @staticmethod
    def prep(ppg):
        x = np.interp(np.linspace(0, len(ppg) - 1, 1000), np.arange(len(ppg)), ppg)
        x = (x - x.mean()) / (x.std() + 1e-8)
        return torch.tensor(x, dtype=torch.float32)[None]


def train_sqi_cnn(n=400, epochs=15, seed=0):
    """Train on simulated windows; 'unusable' = heavy motion. Replace with annotated real data."""
    from .simulate import simulate_window
    rng = np.random.default_rng(seed)
    xs, ys = [], []
    for i in range(n):
        bad = rng.random() < 0.5
        w = simulate_window(hr=rng.uniform(55, 120), motion=rng.uniform(0.6, 1.0) if bad else rng.uniform(0, 0.1),
                            skin_tone=int(rng.integers(1, 7)), perf_index=rng.uniform(0.5, 5), seed=int(rng.integers(1e9)))
        xs.append(SignalQualityCNN.prep(w["ppg_ir"]))
        ys.append(0.0 if bad else 1.0)
    X, Y = torch.stack(xs), torch.tensor(ys)
    torch.manual_seed(seed)
    m = SignalQualityCNN()
    opt = torch.optim.Adam(m.parameters(), 3e-3)
    for _ in range(epochs):
        for b in torch.randperm(n).split(32):
            opt.zero_grad()
            nn.functional.binary_cross_entropy_with_logits(m(X[b]), Y[b]).backward()
            opt.step()
    m.eval()
    return m
