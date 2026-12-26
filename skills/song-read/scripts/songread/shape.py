"""The shape of the song on its bars: the per-bar table, the strength curve (crescendo, repetition, novelty, power),
section energy and a section's strongest onset."""
import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, minimum_filter1d

from .dsp import FPS

BLOCK_S = 2.0      # without a grid, the table uses blocks of this length
PREROLL_MIN = 0.05  # s: a shorter stretch before the first downbeat gets no row


def bar_spans(grid, duration):
    """[(bar, start, end)]. On a grid: bar 1 = the first phrase-starting downbeat, earlier bars 0, -1, ...;
    a stretch before the first downbeat is one more bar starting at 0. Without a grid: 2-s blocks numbered from 1."""
    if not grid.get("downbeats"):
        n = int(np.ceil(duration / BLOCK_S))
        return [(i + 1, i * BLOCK_S, min((i + 1) * BLOCK_S, duration)) for i in range(n)]
    d = grid["downbeats"]
    first = 1 - grid["bar1_index"]
    spans = [(first - 1, 0.0, d[0])] if d[0] > PREROLL_MIN else []
    spans += [(first + k, d[k], d[k + 1] if k + 1 < len(d) else duration) for k in range(len(d))]
    return [s for s in spans if s[2] > s[1]]


def seg_db(env, a, z, fps=FPS):
    """Level in dB of an rms envelope over [a, z) s: the rms of the envelope; -99 for an empty stretch."""
    seg = env[int(a * fps): max(int(z * fps), int(a * fps) + 1)]
    return round(float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9)), 2) if len(seg) else -99.0


def bar_table(spans, envs, ons, stems=()):
    """One row per bar: start, rms / low / mid / high dB, kick / snare / hat counts, stem dB per stem."""
    rows = []
    for bar, a, z in spans:
        row = dict(bar=bar, start=round(float(a), 3))
        for k in ("rms", "low", "mid", "high"):
            row[f"{k}_db"] = seg_db(envs[k], a, z)
        for k in ("kick", "snare", "hat"):
            t = np.asarray(ons.get(k, ((),))[0])
            row[k] = int(((t >= a) & (t < z)).sum())
        if stems:
            row["stems_db"] = {s: seg_db(envs[s], a, z) for s in stems}
        rows.append(row)
    return rows


def _nz(v):
    """Scale so the 5th percentile is 0 and the 95th is 1 (not clipped)."""
    return (v - np.percentile(v, 5)) / (np.percentile(v, 95) - np.percentile(v, 5) + 1e-9)


def _cos(a, b):
    return (a * b).sum(-1) / (np.linalg.norm(a, axis=-1) * np.linalg.norm(b, axis=-1) + 1e-9)


def strength_curve(x, sr_in, lag_s, sr=8000, fps=24, win=1024):
    """Per frame at fps: power (loudness over ~1 s, 0-1 over the song), crescendo (a real climb into loud music,
    or the peak it arrives at, held ~2 s), repetition (this moment's 16-band spectrum matches the one lag_s earlier;
    lag_s = 4 bars) and novelty (Foote-style change between the 4 s before and after). Returns a dict of arrays."""
    import soxr
    y = soxr.resample(np.asarray(x, np.float32), sr_in, sr) if sr_in != sr else np.asarray(x, np.float32)
    n = int(len(y) / sr * fps)
    hop = sr / fps
    yp = np.pad(y, (0, win))
    F = yp[(np.arange(n) * hop).astype(int)[:, None] + np.arange(win)[None, :]]
    spec = np.abs(np.fft.rfft(F * np.hanning(win), axis=1)) ** 2
    fr = np.fft.rfftfreq(win, 1 / sr)
    edges = np.geomspace(30, 3900, 17)
    mask = np.stack([(fr >= a) & (fr < b) for a, b in zip(edges[:-1], edges[1:])], axis=1).astype(float)
    B = np.log1p(spec @ mask)
    rms = np.sqrt((F ** 2).mean(axis=1))
    E = _nz(gaussian_filter1d(rms, fps))
    low = minimum_filter1d(E, 6 * fps, origin=(6 * fps) // 2 - 1)    # lowest loudness over the previous 6 s
    rise = E - low
    cresc = np.maximum(np.clip((rise - 0.2) / 0.2, 0, 1) * np.clip((E - 0.3) / 0.3, 0, 1), np.clip((E - 0.8) / 0.12, 0, 1))
    cresc = gaussian_filter1d(maximum_filter1d(cresc, 2 * fps), fps / 2)
    G = gaussian_filter1d(B, fps / 2, axis=0)
    G = (G - G.mean(0)) / (G.std(0) + 1e-9)
    L = max(1, int(round(lag_s * fps)))
    rep = np.zeros(n)
    if L < n:
        rep[L:] = _cos(G[L:], G[:-L])
    rep = gaussian_filter1d(np.clip((rep - 0.6) / 0.35, 0, 1), fps)
    h = 4 * fps
    nov = np.zeros(n)
    if n > 2 * h:
        c = np.concatenate([np.zeros((1, G.shape[1])), np.cumsum(G, axis=0)])
        k = np.arange(h, n - h)
        nov[k] = 1 - _cos((c[k] - c[k - h]) / h, (c[k + h] - c[k]) / h)
    nov = _nz(gaussian_filter1d(nov, fps / 4))
    return dict(fps=fps, power=np.clip(E, 0, 1), crescendo=np.clip(cresc, 0, 1), repetition=np.clip(rep, 0, 1),
                novelty=np.clip(nov, 0, 1))


def strength_per_bar(curve, spans):
    """Mean of each strength curve over each bar."""
    fps, out = curve["fps"], []
    n = len(curve["power"])
    for bar, a, z in spans:
        i, j = min(int(a * fps), n - 1), min(max(int(z * fps), int(a * fps) + 1), n)
        out.append(dict(bar=bar, **{k: round(float(curve[k][i:j].mean()), 3)
                                    for k in ("crescendo", "repetition", "novelty", "power")}))
    return out


def section_energy(rms_env, spans, fps=FPS):
    """Mean of the mix rms envelope over each (start, end) section, divided by the largest (loudest section = 1.0)."""
    e = np.array([rms_env[int(a * fps): max(int(z * fps), int(a * fps) + 1)].mean() for a, z in spans])
    return [round(float(v), 3) for v in e / (e.max() + 1e-12)]


def section_peak(onsets, a, z):
    """The strongest onset in [a, z) over all kinds ({kind: [[t, s], ...]}). Ties (>= max - 1e-9) all count:
    returns the earliest of them, its kind and strength, and how many tie; None if there is no onset."""
    hits = [(t, k, s) for k, v in onsets.items() for t, s in v if a <= t < z]
    if not hits:
        return None
    top = max(s for _, _, s in hits)
    tied = sorted(h for h in hits if h[2] >= top - 1e-9)
    t, k, s = tied[0]
    return dict(t=t, kind=k, strength=s, ties=len(tied))
