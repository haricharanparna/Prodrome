"""Static clinician dashboard (single HTML file, no dependencies) from gateway records."""
import html
import numpy as np

from .gateway import LABEL, UNITS

W, H, PAD = 760, 170, 36


def _path(ts, vs, lo, hi, tmax):
    pts = [(PAD + (t / tmax) * (W - 2 * PAD), H - PAD - (v - lo) / (hi - lo + 1e-9) * (H - 2 * PAD))
           for t, v in zip(ts, vs) if v is not None and np.isfinite(v)]
    return " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(pts))


def _xmark(t, tmax):
    return PAD + t / tmax * (W - 2 * PAD)


def render(recs, info, threshold, path):
    tmax = recs[-1]["t_hours"]
    ts = [r["t_hours"] for r in recs]
    risk = [r.get("risk") for r in recs]
    spread = [r.get("spread") for r in recs]
    onset = info.get("onset_hours")

    # risk panel with uncertainty band, unsure shading, alerts, onset line
    band_hi = [None if r is None else min(1, r + 2 * s) for r, s in zip(risk, spread)]
    band_lo = [None if r is None else max(0, r - 2 * s) for r, s in zip(risk, spread)]
    svg = [f'<svg viewBox="0 0 {W} {H}" class="chart">']
    for r in recs:
        if r["status"].startswith("REVIEW"):
            x = _xmark(r["t_hours"], tmax)
            svg.append(f'<rect x="{x:.1f}" y="{PAD}" width="{(W - 2 * PAD) / len(recs) + 0.5:.2f}" height="{H - 2 * PAD}" class="unsure"/>')
    svg.append(f'<path d="{_path(ts, band_hi, 0, 1, tmax)}" class="band"/><path d="{_path(ts, band_lo, 0, 1, tmax)}" class="band"/>')
    svg.append(f'<path d="{_path(ts, risk, 0, 1, tmax)}" class="risk"/>')
    ty = H - PAD - threshold * (H - 2 * PAD)
    svg.append(f'<line x1="{PAD}" x2="{W - PAD}" y1="{ty:.1f}" y2="{ty:.1f}" class="thr"/><text x="{W - PAD}" y="{ty - 4:.1f}" class="lbl" text-anchor="end">alert threshold</text>')
    first_alert = next((r for r in recs if r["status"] == "ALERT"), None)
    if first_alert:
        x = _xmark(first_alert["t_hours"], tmax)
        svg.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{PAD}" y2="{H - PAD}" class="alert"/><text x="{x + 4:.1f}" y="{PAD + 10}" class="lbl">first alert {first_alert["t_hours"]:.1f} h</text>')
    if onset is not None:
        x = _xmark(onset, tmax)
        svg.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{PAD}" y2="{H - PAD}" class="onset"/><text x="{x + 4:.1f}" y="{PAD + 24}" class="lbl">sepsis onset (simulated) {onset:.1f} h</text>')
    for v in (0, 0.5, 1):
        y = H - PAD - v * (H - 2 * PAD)
        svg.append(f'<text x="{PAD - 6}" y="{y + 4:.1f}" class="lbl" text-anchor="end">{v:.1f}</text>')
    for h in range(0, int(tmax) + 1, 6):
        svg.append(f'<text x="{_xmark(h, tmax):.1f}" y="{H - PAD + 16}" class="lbl" text-anchor="middle">{h} h</text>')
    svg.append("</svg>")

    # vitals small multiples
    vit = []
    for f in ["hr", "resp_rate", "t_gradient", "perf_index", "spo2", "rmssd"]:
        vs = [r["features"].get(f) for r in recs]
        arr = np.array([v for v in vs if v is not None and np.isfinite(v)])
        lo, hi = np.percentile(arr, 2), np.percentile(arr, 98)
        last = arr[-1]
        p = _path(ts, [None if v is None or not np.isfinite(v) else float(np.clip(v, lo, hi)) for v in vs], lo, hi, tmax)
        vit.append(f'<div class="vital"><div class="vname">{LABEL[f]}</div><div class="vval">{last:.1f} <span>{UNITS[f]}</span></div>'
                   f'<svg viewBox="0 0 {W} {H}" preserveAspectRatio="none"><path d="{p}" class="spark"/></svg></div>')

    latest = recs[-1]
    status = latest["status"]
    cls = "alert" if status == "ALERT" else "ok" if status in ("ok", "warming up") else "unsure"   # unknown is never OK
    expl_rec = next((r for r in reversed(recs) if r.get("explanation")), None)
    expl = ""
    if expl_rec:
        e = expl_rec["explanation"]
        bars = "".join(f'<div class="bar"><span>{g.upper()}</span><div style="width:{max(0, v) * 300:.0f}px"></div><em>{v:+.2f}</em></div>'
                       for g, v in sorted(e["sensor_contribution"].items(), key=lambda kv: -kv[1]))
        changes = "".join(f"<li>{html.escape(c)}</li>" for c in e["biggest_changes"]) or "<li>No single signal far from normal</li>"
        expl = (f'<h2>Why (at {expl_rec["t_hours"]:.1f} h)</h2><div class="cols"><div><h3>Risk added by each sensor</h3>{bars}</div>'
                f'<div><h3>Biggest changes from this patient\'s normal</h3><ul>{changes}</ul></div></div>')
    n_alert = sum(r["status"] == "ALERT" for r in recs)
    n_unsure = sum(r["status"].startswith("REVIEW") for r in recs)

    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Prodrome - bed 1</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root {{ --bg:#f7f7f5; --card:#fff; --ink:#1d1d1f; --mute:#6b6b70; --line:#e3e3e0; --risk:#2f5fb3; --alert:#c0392b; --unsure:#d68910; --ok:#1e8449; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#141416; --card:#1d1d20; --ink:#ececef; --mute:#9a9aa0; --line:#333338; --risk:#6e9be8; }} }}
body {{ font:15px/1.45 system-ui,-apple-system,Segoe UI,sans-serif; background:var(--bg); color:var(--ink); margin:0; padding:24px; }}
main {{ max-width:860px; margin:auto; }} h1 {{ font-size:22px; margin:0 0 4px; }} h2 {{ font-size:16px; margin:24px 0 8px; }} h3 {{ font-size:13px; color:var(--mute); font-weight:500; margin:0 0 8px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px; margin-top:14px; }}
.status {{ display:inline-block; padding:4px 10px; border-radius:6px; font-weight:600; color:#fff; }} .status.ok {{ background:var(--ok); }} .status.alert {{ background:var(--alert); }} .status.unsure {{ background:var(--unsure); }}
.meta {{ color:var(--mute); font-size:13px; }} .chart {{ width:100%; }}
.risk {{ fill:none; stroke:var(--risk); stroke-width:2; }} .band {{ fill:none; stroke:var(--risk); stroke-opacity:.3; stroke-dasharray:2 3; }}
.thr {{ stroke:var(--mute); stroke-dasharray:4 4; }} .alert {{ stroke:var(--alert); stroke-width:2; }} .onset {{ stroke:var(--ink); stroke-dasharray:6 3; }}
.unsure {{ fill:var(--unsure); fill-opacity:.14; }} .lbl {{ font-size:11px; fill:var(--mute); }}
.grid {{ display:grid; grid-template-columns:repeat(3,1fr); gap:10px; }} .vital {{ background:var(--card); border:1px solid var(--line); border-radius:8px; padding:10px; }}
.vname {{ font-size:12px; color:var(--mute); }} .vval {{ font-size:20px; font-weight:600; }} .vval span {{ font-size:12px; color:var(--mute); font-weight:400; }}
.vital svg {{ width:100%; height:40px; }} .spark {{ fill:none; stroke:var(--risk); stroke-width:3; vector-effect:non-scaling-stroke; }}
.cols {{ display:grid; grid-template-columns:1fr 1fr; gap:20px; }} .bar {{ display:flex; align-items:center; gap:8px; font-size:12px; margin:4px 0; }}
.bar span {{ width:44px; color:var(--mute); }} .bar div {{ height:10px; background:var(--risk); border-radius:2px; }} .bar em {{ font-style:normal; color:var(--mute); }}
.legend {{ font-size:12px; color:var(--mute); }} .warn {{ font-size:12px; color:var(--mute); border-top:1px solid var(--line); margin-top:24px; padding-top:10px; }}
@media (max-width:640px) {{ .grid {{ grid-template-columns:1fr 1fr; }} .cols {{ grid-template-columns:1fr; }} }}
</style></head><body><main>
<h1>Prodrome · Bed 1</h1>
<div class="meta">Simulated patient · age {info['age']:.0f} · skin tone (Fitzpatrick) {info['skin_tone']} · {tmax:.1f} h monitored</div>
<div class="card"><span class="status {cls}">{html.escape(status)}</span>
<span class="meta">&nbsp; risk {(latest.get('risk') or 0):.2f} ± {2 * (latest.get('spread') or 0):.2f} · {n_alert} alert epochs · {n_unsure} "review" epochs</span>
<h2>Sepsis risk, next 6 hours</h2>{''.join(svg)}
<div class="legend">Solid line: calibrated risk. Dotted: ensemble spread (±2 SD). Orange shading: risk elevated but the model said "I don't know" (members disagree, ambiguous, or poor signal) - nurse review, not an alarm.</div></div>
<h2>Patch signals</h2><div class="grid">{''.join(vit)}</div>
<div class="card">{expl or '<h3>No elevated-risk periods to explain.</h3>'}</div>
<div class="warn">Research prototype on simulated data. Not a medical device. Not for clinical decisions.</div>
</main></body></html>"""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
