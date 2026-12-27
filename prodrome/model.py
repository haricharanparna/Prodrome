"""Prodrome's SI model.

  inputs      per 5-min epoch and sensor group: [population-standardised value, personal z, observed?]
              + drift score; plus a long memory of 12 hourly summaries (previous 12 hours)
  network     transformer over (time step x sensor group) tokens + hourly history tokens
  outputs     risk of sepsis onset within 6 h, and a progression estimate (when onset is likely)
  training    optional self-supervised pretraining (rebuild hidden signals), then supervised
  ensemble    several members -> mean risk + disagreement; Platt calibration
  uncertainty split-conformal "I don't know", thresholds per class and, where data allow, per
              skin-tone group (so abstention is equally reliable for every group)
  extras      per-sensor attribution (occlusion) and a small distilled student for the NVIDIA board
"""
import numpy as np
import torch
from torch import nn

from .config import GROUPS, GROUP_NAMES, FEATURES, SEQ_LEN, POP_PRIOR, EPOCHS_PER_HOUR
from .baseline import PersonalBaseline

PRIOR_MU = np.array([POP_PRIOR[f][0] for f in FEATURES])
PRIOR_SD = np.array([POP_PRIOR[f][1] for f in FEATURES])
GIDX = {g: [FEATURES.index(f) for f in fs] for g, fs in GROUPS.items()}

H_LONG = 12                                     # hourly history tokens (12 h of memory)
HIST_DIM = len(FEATURES) + 2                    # mean personal z per feature, mean drift, available flag
PROG_EDGES = [2, 4, 6, 12, 24]                  # horizons (hours) of the onset survival curve
PROG_LABELS = ["under 2 h", "2-4 h", "4-6 h", "6-12 h", "12-24 h", "later or never"]
PROG_MID = np.array([1.0, 3.0, 5.0, 9.0, 18.0, 36.0])
SKIN_BANDS = {"I-II": (1, 2), "III-IV": (3, 4), "V-VI": (5, 6)}


def skin_band(tone):
    if tone is None:
        return None
    for name, (lo, hi) in SKIN_BANDS.items():
        if lo <= int(tone) <= hi:
            return name
    return None


# ------------------------------------------------------------------ inputs
def hourly_summary(Z, D):
    """Rolling 1-hour means of personal z and drift ending at each epoch: (P, T, F+1)."""
    A = np.concatenate([Z, D[..., None]], -1)
    c = np.cumsum(A, 1)
    out = c.copy()
    n = np.minimum(np.arange(1, A.shape[1] + 1), EPOCHS_PER_HOUR)[None, :, None]
    out[:, EPOCHS_PER_HOUR:] = c[:, EPOCHS_PER_HOUR:] - c[:, :-EPOCHS_PER_HOUR]
    return out / n


def history_tokens(r1h, t_end):
    """Hourly summaries for the 12 hours before the current one: (B, H_LONG, HIST_DIM).
    r1h: (P, T, F+1) or (T, F+1) for one patient; t_end: (B,) end epochs (with patient rows if 3-D)."""
    k = np.arange(1, H_LONG + 1)[None, :]                       # hour 1 = the hour before the current one
    idx = t_end[:, None] - EPOCHS_PER_HOUR * k
    ok = idx >= 0
    return idx, ok


def build_inputs(cohort, use_personal=True, **baseline):
    """-> per_group {g: (P,T,3*n_g)}, glob (P,T,2), r1h (P,T,F+1) hourly summaries.
    baseline: PersonalBaseline settings to change, e.g. freeze_z."""
    pb = PersonalBaseline(cohort.n_patients, personal=use_personal, **baseline)
    Z, D, C, _ = pb.run(cohort.X, cohort.fresh)   # adds the derived features
    X = pb.X_full
    obs = ~np.isnan(X)
    Xf = X.copy()                                 # carry forward last good value for the population channel
    for t in range(1, Xf.shape[1]):
        Xf[:, t] = np.where(np.isnan(Xf[:, t]), Xf[:, t - 1], Xf[:, t])
    Xf = np.where(np.isnan(Xf), PRIOR_MU, Xf)
    pop = (Xf - PRIOR_MU) / PRIOR_SD
    if not use_personal:
        Z = np.zeros_like(Z)
        D, C = np.zeros_like(D), np.zeros_like(C)
    per_group = {g: np.concatenate([pop[..., idx], Z[..., idx], obs[..., idx].astype(float)], -1)
                 for g, idx in GIDX.items()}
    glob = np.stack([D, np.log1p(C)], -1)
    return per_group, glob, hourly_summary(Z, D)


def progression_targets(onset, T, ends=None):
    """Survival targets per epoch: (P, T, len(PROG_EDGES)) with 1 = onset within that horizon,
    0 = no onset within it (and the record covers it), -1 = unknown (record ends first; censored).
    ends: last recorded epoch per patient (default: T - 1)."""
    P = len(onset)
    H = np.asarray(PROG_EDGES, float)
    t = np.arange(T)[:, None]
    out = np.zeros((P, T, len(H)), dtype=np.int8)
    for p in range(P):
        end = T - 1 if ends is None else int(ends[p])
        horizon_end = t + H[None, :] * EPOCHS_PER_HOUR
        if onset[p] >= 0:
            within = (onset[p] > t) & (onset[p] <= horizon_end)
            out[p] = within.astype(np.int8)
            out[p][(onset[p] <= t).ravel()] = 1
        else:
            out[p] = np.where(horizon_end > end, -1, 0)
    return out


def cdf_to_bands(cdf):
    """P(onset within each horizon), shape (..., 5) -> probability of each band, shape (..., 6)."""
    cdf = np.asarray(cdf)
    first = cdf[..., :1]
    mid = np.diff(cdf, axis=-1)
    last = 1 - cdf[..., -1:]
    return np.clip(np.concatenate([first, mid, last], -1), 0, 1)


def progression_labels(onset, T):
    """Hours-to-onset class per epoch (P, T); never-septic and >24 h -> last class."""
    P = len(onset)
    out = np.full((P, T), len(PROG_EDGES), dtype=int)
    t = np.arange(T)
    for p in range(P):
        if onset[p] >= 0:
            hours = (onset[p] - t) / EPOCHS_PER_HOUR
            out[p] = np.searchsorted(PROG_EDGES, np.maximum(hours, 0), side="right")
            out[p, hours <= 0] = 0
    return out


def make_sequences(per_group, glob, y, stride=1, min_t=SEQ_LEN, r1h=None, prog=None):
    """Causal windows ending at each eligible epoch.
    Returns xs (dict of tensors), y (tensor), idx (N,2) [patient, epoch] and, if prog given, prog labels."""
    P, T = y.shape
    idx = np.array([(p, t) for p in range(P) for t in range(min_t - 1, T, stride) if y[p, t] >= 0])
    pp, tt = idx[:, 0], idx[:, 1]
    win = tt[:, None] + np.arange(-SEQ_LEN + 1, 1)[None]
    xs = {g: torch.tensor(a[pp[:, None], win], dtype=torch.float32) for g, a in per_group.items()}
    xs["glob"] = torch.tensor(glob[pp[:, None], win], dtype=torch.float32)
    if r1h is not None:
        hidx, ok = history_tokens(r1h, tt)
        h = r1h[pp[:, None], np.clip(hidx, 0, None)] * ok[..., None]
        xs["hist"] = torch.tensor(np.concatenate([h, ok[..., None].astype(float)], -1), dtype=torch.float32)
    out = (xs, torch.tensor(y[pp, tt], dtype=torch.float32), idx)
    if prog is not None:
        out = out + (torch.tensor(prog[pp, tt], dtype=torch.long),)
    return out


# ------------------------------------------------------------------ network
class ProdromeTransformer(nn.Module):
    """Tokens = (time step, sensor group) for the last hour + one token per previous hour.
    Self-attention over all tokens gives temporal, cross-sensor and long-range attention.
    Whole sensor groups can be masked out (sensor missing / ablation / attribution)."""

    def __init__(self, d=32, heads=4, layers=2, ff=64, dropout=0.1, modality_dropout=0.15, history=True):
        super().__init__()
        self.groups = GROUP_NAMES + ["glob"]
        self.history = history
        dims = dict({g: 3 * len(GROUPS[g]) for g in GROUP_NAMES}, glob=2)
        self.dims = dims
        self.embed = nn.ModuleDict({g: nn.Linear(dims[g], d) for g in self.groups})
        self.mod_emb = nn.Parameter(torch.randn(len(self.groups), d) * 0.02)
        self.time_emb = nn.Parameter(torch.randn(SEQ_LEN, d) * 0.02)
        if history:
            self.hist_embed = nn.Linear(HIST_DIM, d)
            self.hist_pos = nn.Parameter(torch.randn(H_LONG, d) * 0.02)
        self.cls = nn.Parameter(torch.zeros(1, 1, d))
        self.mask_tok = nn.Parameter(torch.zeros(d))
        layer = nn.TransformerEncoderLayer(d, heads, ff, dropout, batch_first=True)
        try:
            self.encoder = nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
        except TypeError:                                  # older PyTorch (e.g. 1.10 on NVIDIA board)
            self.encoder = nn.TransformerEncoder(layer, layers)
        self.head = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, 1))
        # survival head: P(onset within 2, 4, 6, 12, 24 h), forced to increase with the horizon
        self.prog_head = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, len(PROG_EDGES)))
        self.decoders = nn.ModuleDict({g: nn.Linear(d, dims[g]) for g in GROUP_NAMES})   # pretraining only
        self.p_drop = modality_dropout

    def encode(self, xs, drop=None, mask=None):
        """-> hidden states (B, 1 + T*G [+ H], d). mask: (B, T, G) bool, tokens replaced for pretraining."""
        B = xs["glob"].shape[0]
        G = len(self.groups)
        toks = torch.stack([self.embed[g](xs[g]) + self.mod_emb[i] + self.time_emb
                            for i, g in enumerate(self.groups)], 2)          # (B, T, G, d)
        if mask is not None:
            toks = torch.where(mask[..., None], self.mask_tok.expand_as(toks), toks)
        tok = toks.reshape(B, SEQ_LEN * G, -1)
        if drop is None:
            drop = torch.zeros(B, G, dtype=torch.bool, device=tok.device)
        if self.training and self.p_drop > 0:
            drop = drop | (torch.rand(B, G, device=tok.device) < self.p_drop)
            drop[:, -1] = False                                               # keep drift tokens
        pad = drop[:, None, :].expand(B, SEQ_LEN, G).reshape(B, -1)
        parts, pads = [self.cls.expand(B, -1, -1), tok], [torch.zeros(B, 1, dtype=torch.bool, device=tok.device), pad]
        if self.history and "hist" in xs:
            parts.append(self.hist_embed(xs["hist"]) + self.hist_pos)
            pads.append(xs["hist"][..., -1] < 0.5)                            # hours before admission
        return self.encoder(torch.cat(parts, 1), src_key_padding_mask=torch.cat(pads, 1))

    def forward(self, xs, drop=None):
        return self.head(self.encode(xs, drop)[:, 0]).squeeze(-1)

    def forward_all(self, xs, drop=None):
        """-> (risk logit, cumulative onset logits for each horizon; non-decreasing)."""
        h = self.encode(xs, drop)[:, 0]
        raw = self.prog_head(h)
        cum = raw[:, :1] + torch.cat([torch.zeros_like(raw[:, :1]),
                                      torch.cumsum(nn.functional.softplus(raw[:, 1:]), 1)], 1)
        return self.head(h).squeeze(-1), cum

    def pretrain_loss(self, xs, p_mask=0.2):
        """Self-supervised: hide random (time, sensor) tokens and rebuild their inputs."""
        B = xs["glob"].shape[0]
        G = len(self.groups)
        mask = torch.rand(B, SEQ_LEN, G, device=xs["glob"].device) < p_mask
        mask[..., -1] = False
        h = self.encode(xs, mask=mask)[:, 1:1 + SEQ_LEN * G].reshape(B, SEQ_LEN, G, -1)
        loss, n = 0.0, 0
        for i, g in enumerate(GROUP_NAMES):
            m = mask[..., i]
            if m.any():
                pred = self.decoders[g](h[:, :, i][m])
                loss = loss + nn.functional.mse_loss(pred, xs[g][m], reduction="sum")
                n += m.sum().item() * self.dims[g]
        return loss / max(n, 1)


def pretrain(xs, epochs=2, lr=2e-3, bs=256, seed=0, verbose=False, **kw):
    """Self-supervised pretraining on windows (labels not used). Returns the pretrained network."""
    torch.manual_seed(seed)
    m = ProdromeTransformer(**kw)
    opt = torch.optim.AdamW(m.parameters(), lr, weight_decay=1e-3)
    n = xs["glob"].shape[0]
    for ep in range(epochs):
        m.train()
        tot = 0.0
        for b in torch.randperm(n).split(bs):
            opt.zero_grad()
            loss = m.pretrain_loss({k: v[b] for k, v in xs.items()})
            loss.backward()
            opt.step()
            tot += loss.item() * len(b)
        if verbose:
            print(f"  pretrain epoch {ep + 1}: reconstruction loss {tot / n:.4f}")
    m.eval()
    return m


def train_model(xs, y, epochs=4, lr=2e-3, bs=256, seed=0, d=32, layers=2, soft_targets=None, verbose=False,
                prog=None, prog_weight=1.0, init=None, history=True):
    """Supervised training: risk (weighted BCE) + progression (cross-entropy) if labels given.
    init: a pretrained network whose weights are copied first."""
    torch.manual_seed(seed)
    m = ProdromeTransformer(d=d, layers=layers, history=history)
    if init is not None:
        m.load_state_dict(init.state_dict())
    opt = torch.optim.AdamW(m.parameters(), lr, weight_decay=1e-3)
    pos_w = ((1 - y.mean()) / y.mean().clamp(min=1e-3)).clamp(max=10).detach()
    if prog is not None:                                     # balance each horizon separately
        known = (prog >= 0).float()
        rate = ((prog == 1).float() * known).sum(0) / known.sum(0).clamp(min=1)
        prog_pw = ((1 - rate) / rate.clamp(min=1e-3)).clamp(max=20).detach()
    target = y if soft_targets is None else soft_targets
    n = len(y)
    for ep in range(epochs):
        m.train()
        tot = 0
        for b in torch.randperm(n).split(bs):
            opt.zero_grad()
            logit, plog = m.forward_all({k: v[b] for k, v in xs.items()})
            loss = nn.functional.binary_cross_entropy_with_logits(logit, target[b], pos_weight=pos_w)
            if prog is not None:
                tgt = prog[b].float()
                known = (tgt >= 0).float()
                pl = nn.functional.binary_cross_entropy_with_logits(plog, tgt.clamp(min=0), pos_weight=prog_pw,
                                                                    reduction="none")
                loss = loss + prog_weight * (pl * known).sum() / known.sum().clamp(min=1)
            loss.backward()
            opt.step()
            tot += loss.item() * len(b)
        if verbose:
            print(f"  seed {seed} epoch {ep + 1}: loss {tot / n:.4f}")
    m.eval()
    return m


@torch.no_grad()
def predict_logits(m, xs, drop=None, bs=4096, prog=False):
    n = xs["glob"].shape[0]
    out, pout = [], []
    for s in range(0, n, bs):
        b = slice(s, s + bs)
        x = {k: v[b] for k, v in xs.items()}
        d = None if drop is None else drop[b]
        if prog:
            lg, pl = m.forward_all(x, d)
            out.append(lg)
            pout.append(torch.sigmoid(pl))                      # cumulative probabilities
        else:
            out.append(m(x, d))
    if prog:
        return torch.cat(out).numpy(), torch.cat(pout).numpy()   # cumulative P(onset within each horizon)
    return torch.cat(out).numpy()


# ------------------------------------------------------------------ ensemble + calibration + conformal
class ProdromeEnsemble:
    def __init__(self, members):
        self.members = members
        self.a, self.b = 1.0, 0.0          # Platt scaling on mean logit
        self.q = None                      # conformal thresholds: {"all": {0: q0, 1: q1}, "V-VI": {...}, ...}
        self.alpha = 0.1
        self.group_support = {}            # per group: patients available and whether it got own thresholds
        self.prog_cal = None               # per-horizon Platt scaling of the onset survival curve

    def raw(self, xs, drop=None):
        L = np.stack([predict_logits(m, xs, drop) for m in self.members])
        return L.mean(0), (1 / (1 + np.exp(-L))).std(0)

    def raw_cdf(self, xs, drop=None):
        outs = [predict_logits(m, xs, drop, prog=True) for m in self.members]
        L = np.stack([o[0] for o in outs])
        return L.mean(0), (1 / (1 + np.exp(-L))).std(0), np.mean([o[1] for o in outs], 0)

    def calibrated_cdf(self, cdf):
        if not self.prog_cal:
            return cdf
        z = np.log(np.clip(cdf, 1e-6, 1 - 1e-6) / (1 - np.clip(cdf, 1e-6, 1 - 1e-6)))
        out = np.stack([1 / (1 + np.exp(-(a * z[:, k] + b))) for k, (a, b) in enumerate(self.prog_cal)], 1)
        return np.maximum.accumulate(out, axis=1)               # keep the curve non-decreasing

    def raw_all(self, xs, drop=None):
        logit, spread, cdf = self.raw_cdf(xs, drop)
        return logit, spread, cdf_to_bands(self.calibrated_cdf(cdf))

    def calibrate_progression(self, xs, targets):
        """Platt-scale each horizon of the onset curve on validation windows (censored ones skipped).
        Training balances each horizon's classes, which inflates the raw probabilities; this undoes it."""
        from sklearn.linear_model import LogisticRegression
        _, _, cdf = self.raw_cdf(xs)
        tg = np.asarray(targets)
        z = np.log(np.clip(cdf, 1e-6, 1 - 1e-6) / (1 - np.clip(cdf, 1e-6, 1 - 1e-6)))
        cal = []
        for k in range(cdf.shape[1]):
            ok = tg[:, k] >= 0
            if len(np.unique(tg[ok, k])) < 2:
                cal.append((1.0, 0.0))
                continue
            lr = LogisticRegression(C=1e4).fit(z[ok, k:k + 1], tg[ok, k])
            cal.append((float(lr.coef_[0, 0]), float(lr.intercept_[0])))
        self.prog_cal = cal
        return self

    @staticmethod
    def _q(scores, alpha):
        s = np.sort(scores)
        k = int(np.ceil((len(s) + 1) * (1 - alpha))) - 1
        return float(s[min(k, len(s) - 1)])

    def calibrate(self, xs, y, alpha=0.1, groups=None, patients=None, min_patients=20, min_per_class=30):
        """Platt scaling, then split-conformal thresholds per class (Mondrian).
        If `groups` (e.g. skin band per window) is given, a group gets its own thresholds only when it
        has enough independent evidence: at least `min_patients` septic AND `min_patients` non-septic
        patients (windows from one patient are strongly correlated, so windows alone overstate it),
        and at least `min_per_class` windows per class. Other groups use the pooled thresholds."""
        from sklearn.linear_model import LogisticRegression
        logit, _ = self.raw(xs)
        lr = LogisticRegression(C=1e4).fit(logit[:, None], y)
        self.a, self.b = float(lr.coef_[0, 0]), float(lr.intercept_[0])
        p = self.prob_from_logit(logit)
        nonconf = {1: 1 - p, 0: p}                     # 1 - p(true class)
        self.q = {"all": {c: self._q(nonconf[c][y == c], alpha) for c in (0, 1)}}
        self.group_support = {}
        if groups is not None:
            groups = np.asarray(groups)
            pid = np.arange(len(y)) if patients is None else np.asarray(patients)
            for g in np.unique(groups[groups != None]):  # noqa: E711
                m = groups == g
                n_pat = {c: len(np.unique(pid[m & (y == c)])) for c in (0, 1)}
                n_win = {c: int(((y == c) & m).sum()) for c in (0, 1)}
                use = all(n_pat[c] >= min_patients and n_win[c] >= min_per_class for c in (0, 1))
                self.group_support[str(g)] = {"septic_patients": n_pat[1], "other_patients": n_pat[0],
                                              "own_thresholds": bool(use)}
                if use:
                    self.q[str(g)] = {c: self._q(nonconf[c][(y == c) & m], alpha) for c in (0, 1)}
        self.alpha = alpha
        return self

    def prob_from_logit(self, logit):
        return 1 / (1 + np.exp(-(self.a * logit + self.b)))

    def _thresholds(self, n, groups):
        q0 = np.full(n, self.q["all"][0])
        q1 = np.full(n, self.q["all"][1])
        if groups is not None:
            groups = np.asarray(groups, dtype=object)
            for g, qq in self.q.items():
                if g != "all":
                    m = groups == g
                    q0[m], q1[m] = qq[0], qq[1]
        return q0, q1

    def predict(self, xs, drop=None, quality=None, min_quality=0.5, groups=None, progression=False):
        """risk (calibrated), spread (members' disagreement), pred_set ('neg'|'pos'|'unsure'), abstain,
        reason; with progression=True also 'progression' (B, 6) probabilities of when onset happens."""
        if progression:
            logit, spread, prog = self.raw_all(xs, drop)
        else:
            logit, spread = self.raw(xs, drop)
        p = self.prob_from_logit(logit)
        q0, q1 = self._thresholds(len(p), groups)
        inc1, inc0 = (1 - p) <= q1, p <= q0
        pred = np.where(inc1 & ~inc0, "pos", np.where(inc0 & ~inc1, "neg", "unsure"))
        reason = np.where(pred == "unsure", "model uncertain", "")
        if quality is not None:
            low = quality < min_quality
            pred = np.where(low, "unsure", pred)
            reason = np.where(low, "poor signal quality", reason)
        out = {"risk": p, "spread": spread, "pred_set": pred, "abstain": pred == "unsure", "reason": reason}
        if progression:
            out["progression"] = prog
        return out


def median_onset_hours(probs):
    """Time at which the onset probability reaches 50% (interpolated), or None if it stays below
    50% within 24 h. More robust than the mean, which 'later or never' pulls far out."""
    cdf = np.concatenate([[0.0], np.cumsum(np.asarray(probs, float))[:-1]])
    hs = np.concatenate([[0.0], PROG_EDGES])
    if cdf[-1] < 0.5:
        return None
    k = int(np.argmax(cdf >= 0.5))
    lo, hi = cdf[k - 1], cdf[k]
    return float(hs[k - 1] + (0.5 - lo) / max(hi - lo, 1e-9) * (hs[k] - hs[k - 1]))


def conditional_timing(probs):
    """'If onset happens within 24 h, when?': the first five bands renormalised. Returns
    (band probabilities (5,), median hours within that window)."""
    p = np.asarray(probs, float)[:len(PROG_EDGES)]
    tot = p.sum()
    if tot <= 1e-9:
        return np.full(len(PROG_EDGES), 1.0 / len(PROG_EDGES)), None
    c = p / tot
    med = median_onset_hours(np.concatenate([c, [0.0]]))
    return c, med


def progression_summary(probs):
    """Two questions, kept apart:
      whether  p_within_6h, p_within_24h       (calibrated chance of onset within the horizon)
      when     if_onset_band, if_onset_median_h (timing, assuming onset happens within 24 h)"""
    probs = np.asarray(probs, float)
    k = int(np.argmax(probs))
    cond, cmed = conditional_timing(probs)
    kc = int(np.argmax(cond))
    return {"band": PROG_LABELS[k], "p_band": float(probs[k]), "p_within_6h": float(probs[:3].sum()),
            "p_within_24h": float(probs[:len(PROG_EDGES)].sum()), "median_h": median_onset_hours(probs),
            "if_onset_band": PROG_LABELS[kc], "if_onset_p": float(cond[kc]), "if_onset_median_h": cmed,
            "expected_h": float((probs * PROG_MID).sum()), "probs": [float(v) for v in probs]}


def observed_fraction(xs):
    """Fraction of feature values actually observed over the window (from the mask channels)."""
    fr = [xs[g][..., -len(GROUPS[g]):].mean((1, 2)) for g in GROUP_NAMES]
    return torch.stack(fr, 1).mean(1).numpy()


def train_ensemble(xs, y, n_members=3, verbose=False, prog=None, pretrain_epochs=0, **kw):
    init = None
    if pretrain_epochs:
        init = pretrain(xs, epochs=pretrain_epochs, verbose=verbose, d=kw.get("d", 32),
                        layers=kw.get("layers", 2))
    return ProdromeEnsemble([train_model(xs, y, seed=s, verbose=verbose, prog=prog, init=init, **kw)
                             for s in range(n_members)])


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
