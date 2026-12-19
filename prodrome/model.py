"""Stages 3, 5, 6, 8: multimodal temporal transformer, deep ensemble, calibration,
conformal abstention ("I don't know"), per-sensor attribution, and a distilled student for the edge."""
import numpy as np
import torch
from torch import nn

from .config import GROUPS, GROUP_NAMES, FEATURES, SEQ_LEN, POP_PRIOR
from .baseline import PersonalBaseline

PRIOR_MU = np.array([POP_PRIOR[f][0] for f in FEATURES])
PRIOR_SD = np.array([POP_PRIOR[f][1] for f in FEATURES])
GIDX = {g: [FEATURES.index(f) for f in fs] for g, fs in GROUPS.items()}


# ------------------------------------------------------------------ inputs
def build_inputs(cohort, use_personal=True):
    """Per epoch and group: [population-standardised value, personal z, observed mask] + drift/cusum.
    Returns feats (P,T,G,Dg_max) packed as dict of arrays and the label/eligibility arrays."""
    pb = PersonalBaseline(cohort.n_patients)
    Z, D, C, _ = pb.run(cohort.X)                 # adds the derived features
    X = pb.X_full
    obs = ~np.isnan(X)
    # carry forward last good value for the population channel
    Xf = X.copy()
    for t in range(1, Xf.shape[1]):
        Xf[:, t] = np.where(np.isnan(Xf[:, t]), Xf[:, t - 1], Xf[:, t])
    Xf = np.where(np.isnan(Xf), PRIOR_MU, Xf)
    pop = (Xf - PRIOR_MU) / PRIOR_SD
    if not use_personal:
        Z = np.zeros_like(Z)
        D, C = np.zeros_like(D), np.zeros_like(C)
    per_group = {}
    for g, idx in GIDX.items():
        per_group[g] = np.concatenate([pop[..., idx], Z[..., idx], obs[..., idx].astype(float)], -1)
    glob = np.stack([D, np.log1p(C)], -1)
    return per_group, glob


def make_sequences(per_group, glob, y, stride=1, min_t=SEQ_LEN):
    """Slice causal windows ending at each eligible epoch. Returns tensors + (patient, t) index."""
    P, T = y.shape
    idx = [(p, t) for p in range(P) for t in range(min_t - 1, T, stride) if y[p, t] >= 0]
    idx = np.array(idx)
    pp, tt = idx[:, 0], idx[:, 1]
    win = tt[:, None] + np.arange(-SEQ_LEN + 1, 1)[None]
    xs = {g: torch.tensor(a[pp[:, None], win], dtype=torch.float32) for g, a in per_group.items()}
    xs["glob"] = torch.tensor(glob[pp[:, None], win], dtype=torch.float32)
    return xs, torch.tensor(y[pp, tt], dtype=torch.float32), idx


# ------------------------------------------------------------------ network
class ProdromeTransformer(nn.Module):
    """Tokens = (time step, sensor group). Self-attention over all tokens gives both temporal and
    cross-modal attention. Whole groups can be masked out (sensor missing / ablation / attribution)."""

    def __init__(self, d=32, heads=4, layers=2, ff=64, dropout=0.1, modality_dropout=0.15):
        super().__init__()
        self.groups = GROUP_NAMES + ["glob"]
        dims = dict({g: 3 * len(GROUPS[g]) for g in GROUP_NAMES}, glob=2)
        self.embed = nn.ModuleDict({g: nn.Linear(dims[g], d) for g in self.groups})
        self.mod_emb = nn.Parameter(torch.randn(len(self.groups), d) * 0.02)
        self.time_emb = nn.Parameter(torch.randn(SEQ_LEN, d) * 0.02)
        self.cls = nn.Parameter(torch.zeros(1, 1, d))
        layer = nn.TransformerEncoderLayer(d, heads, ff, dropout, batch_first=True)
        try:
            self.encoder = nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
        except TypeError:                                  # older PyTorch (e.g. 1.10 on Jetson Nano)
            self.encoder = nn.TransformerEncoder(layer, layers)
        self.head = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, 1))
        self.p_drop = modality_dropout

    def forward(self, xs, drop=None):
        """drop: (B, G) bool, True = remove that group's tokens."""
        B = xs["glob"].shape[0]
        G = len(self.groups)
        toks = [self.embed[g](xs[g]) + self.mod_emb[i] + self.time_emb for i, g in enumerate(self.groups)]
        tok = torch.stack(toks, 2).reshape(B, SEQ_LEN * G, -1)        # (B, T*G, d), time-major
        if drop is None:
            drop = torch.zeros(B, G, dtype=torch.bool)
        if self.training and self.p_drop > 0:
            drop = drop | (torch.rand(B, G) < self.p_drop)
            drop[:, -1] = drop[:, -1] & False                          # keep glob tokens
        pad = drop[:, None, :].expand(B, SEQ_LEN, G).reshape(B, -1)
        h = self.encoder(torch.cat([self.cls.expand(B, -1, -1), tok], 1),
                         src_key_padding_mask=torch.cat([torch.zeros(B, 1, dtype=torch.bool), pad], 1))
        return self.head(h[:, 0]).squeeze(-1)


def train_model(xs, y, epochs=4, lr=2e-3, bs=256, seed=0, d=32, layers=2, soft_targets=None, verbose=False):
    torch.manual_seed(seed)
    m = ProdromeTransformer(d=d, layers=layers)
    opt = torch.optim.AdamW(m.parameters(), lr, weight_decay=1e-3)
    pos_w = ((1 - y.mean()) / y.mean().clamp(min=1e-3)).clamp(max=10).detach()
    target = y if soft_targets is None else soft_targets
    n = len(y)
    for ep in range(epochs):
        m.train()
        tot = 0
        for b in torch.randperm(n).split(bs):
            opt.zero_grad()
            loss = nn.functional.binary_cross_entropy_with_logits(
                m({k: v[b] for k, v in xs.items()}), target[b], pos_weight=pos_w)
            loss.backward()
            opt.step()
            tot += loss.item() * len(b)
        if verbose:
            print(f"  seed {seed} epoch {ep + 1}: loss {tot / n:.4f}")
    m.eval()
    return m


@torch.no_grad()
def predict_logits(m, xs, drop=None, bs=4096):
    n = xs["glob"].shape[0]
    out = []
    for s in range(0, n, bs):
        b = slice(s, s + bs)
        out.append(m({k: v[b] for k, v in xs.items()}, None if drop is None else drop[b]))
    return torch.cat(out).numpy()


# ------------------------------------------------------------------ ensemble + calibration + conformal
class ProdromeEnsemble:
    def __init__(self, members):
        self.members = members
        self.a, self.b = 1.0, 0.0          # Platt scaling on mean logit
        self.q = None                      # Mondrian conformal thresholds per class

    def raw(self, xs, drop=None):
        L = np.stack([predict_logits(m, xs, drop) for m in self.members])
        return L.mean(0), (1 / (1 + np.exp(-L))).std(0)

    def calibrate(self, xs, y, alpha=0.1):
        from sklearn.linear_model import LogisticRegression
        logit, _ = self.raw(xs)
        lr = LogisticRegression(C=1e4).fit(logit[:, None], y)
        self.a, self.b = float(lr.coef_[0, 0]), float(lr.intercept_[0])
        p = self.prob_from_logit(logit)
        # Mondrian (class-conditional) split conformal: nonconformity = 1 - p(true class)
        self.q = {}
        for c in (0, 1):
            s = np.sort(1 - (p[y == c] if c == 1 else 1 - p[y == c]))
            k = int(np.ceil((len(s) + 1) * (1 - alpha))) - 1
            self.q[c] = s[min(k, len(s) - 1)]
        self.alpha = alpha
        return self

    def prob_from_logit(self, logit):
        return 1 / (1 + np.exp(-(self.a * logit + self.b)))

    def predict(self, xs, drop=None, quality=None, min_quality=0.5):
        """Returns dict: risk (calibrated prob), spread (ensemble sd), pred_set ('neg','pos','unsure'),
        abstain (bool) and reason. Abstains when the conformal set is not a single class, or when
        too little of the input was observed (signal-quality gate)."""
        logit, spread = self.raw(xs, drop)
        p = self.prob_from_logit(logit)
        inc1 = (1 - p) <= self.q[1]
        inc0 = p <= self.q[0]
        pred = np.where(inc1 & ~inc0, "pos", np.where(inc0 & ~inc1, "neg", "unsure"))
        reason = np.where(pred == "unsure", "model uncertain", "")
        if quality is not None:
            low = quality < min_quality
            pred = np.where(low, "unsure", pred)
            reason = np.where(low, "poor signal quality", reason)
        return {"risk": p, "spread": spread, "pred_set": pred, "abstain": pred == "unsure", "reason": reason}


def observed_fraction(xs):
    """Fraction of feature values actually observed over the window (from the mask channels)."""
    fr = [xs[g][..., -len(GROUPS[g]):].mean((1, 2)) for g in GROUP_NAMES]
    return torch.stack(fr, 1).mean(1).numpy()


def train_ensemble(xs, y, n_members=3, verbose=False, **kw):
    return ProdromeEnsemble([train_model(xs, y, seed=s, verbose=verbose, **kw) for s in range(n_members)])


# ------------------------------------------------------------------ explainability
def group_attribution(ens, xs):
    """Occlusion: risk drop when each sensor group's tokens are removed. The model is trained with
    modality dropout, so removing a group stays in-distribution."""
    base = ens.prob_from_logit(ens.raw(xs)[0])
    n, G = len(base), len(GROUP_NAMES) + 1
    out = {}
    for i, g in enumerate(GROUP_NAMES):
        drop = torch.zeros(n, G, dtype=torch.bool)
        drop[:, i] = True
        out[g] = base - ens.prob_from_logit(ens.raw(xs, drop)[0])
    return out


# ------------------------------------------------------------------ edge student
def distill_student(ens, xs, epochs=4, d=16, layers=1):
    """Train a small transformer on the ensemble's soft labels (knowledge distillation)."""
    soft = torch.tensor(ens.prob_from_logit(ens.raw(xs)[0]), dtype=torch.float32)
    y_hard = (soft > 0.5).float()
    return train_model(xs, y_hard, epochs=epochs, d=d, layers=layers, soft_targets=soft)


def n_params(m):
    return sum(p.numel() for p in m.parameters())
