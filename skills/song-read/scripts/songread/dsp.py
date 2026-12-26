"""Signal helpers shared by every analysis step: band filters, rms envelopes, band onsets, strengths."""
import math

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d
from scipy.signal import butter, find_peaks, sosfiltfilt

FPS = 100   # frame rate of every envelope in song.json
BANDS = {"low": (None, 150), "mid": (150, 2000), "high": (4000, None)}


def band_sos(lo, hi, sr):
    """4th-order Butterworth: band-pass if both edges, low-pass if only hi, high-pass if only lo."""
    if lo and hi:
        return butter(4, [lo, hi], btype="band", fs=sr, output="sos")
    if hi:
        return butter(4, hi, btype="low", fs=sr, output="sos")
    return butter(4, lo, btype="high", fs=sr, output="sos")


def frame_rms(x, sr, fps=FPS, win=2048):
    """RMS over a centred window, one value per frame at fps (cumulative-sum, so any length is cheap)."""
    hop = sr / fps
    n = int(math.ceil(len(x) / sr * fps))
    pad = np.pad(x, (win // 2, win // 2 + int(hop) + 2))
    idx = (np.arange(n) * hop).astype(int)
    c = np.concatenate([[0.0], np.cumsum(pad.astype(np.float64) ** 2)])
    e = (c[idx + win] - c[idx]) / win
    return np.sqrt(np.maximum(e, 0))


def envelopes(mix, sr, stems=None, fps=FPS):
    """Raw rms envelopes at fps: the mix, its low / mid / high bands and, with stems, each stem by name."""
    n = int(math.ceil(len(mix) / sr * fps))
    env = {"rms": frame_rms(mix, sr, fps)[:n]}
    for name, (lo, hi) in BANDS.items():
        env[name] = frame_rms(sosfiltfilt(band_sos(lo, hi, sr), mix), sr, fps)[:n]
    for k, y in (stems or {}).items():
        env[k] = frame_rms(y, sr, fps)[:n]
    return env


def smooth_env(x, fps=FPS, attack=0.010, release=0.090):
    """One-pole follower: fast attack, slower release (reads well as motion in a picture)."""
    aa = math.exp(-1 / (attack * fps))
    ar = math.exp(-1 / (release * fps))
    y = np.empty_like(x)
    s = 0.0
    for i, v in enumerate(x):
        a = aa if v > s else ar
        s = a * s + (1 - a) * v
        y[i] = s
    return y


def norm01(x, pct=99.0):
    """Scale so the pct-th percentile is 1, clipped to [0, 1] (a few peaks do not squash the rest)."""
    ref = np.percentile(x, pct)
    return np.clip(x / (ref + 1e-12), 0, 1)


def band_onsets(x, sr, lo, hi, win=0.010, hop_s=0.002, min_gap=0.08, rel_db=10.0):
    """Onsets in a frequency band: the steepest rise of the band's log-energy envelope, kept when the
    rise over 20 ms is at least rel_db and the peak stands 3 dB over the 1-s median floor.
    Returns (times, peak_db): peak_db = the band's peak level in the 30 ms after the attack."""
    xb = sosfiltfilt(band_sos(lo, hi, sr), x)
    h = int(hop_s * sr)
    w = int(win * sr)
    e = np.convolve(xb.astype(np.float64) ** 2, np.ones(w) / w, mode="same")[::h]
    db = 10 * np.log10(e + 1e-10)
    fps = sr / h
    d = uniform_filter1d(np.diff(db, prepend=db[0]), 3)
    lag = int(0.02 * fps)
    rise = db - np.concatenate([np.full(lag, db[0]), db[:-lag]])
    floor = median_filter(db, int(1.0 * fps) | 1)
    pk, _ = find_peaks(rise, height=rel_db, distance=int(min_gap * fps))
    times, peak = [], []
    for p in pk:
        a = max(0, p - lag)
        q = a + int(np.argmax(d[a:p + 1]))
        peak_db = db[p:p + int(0.03 * fps)].max()
        if peak_db < floor[p] + 3:
            continue
        times.append(q / fps)
        peak.append(peak_db)
    return np.array(times), np.array(peak)


def strength01(db, scale="amplitude"):
    """Onset strength 0-1 from a peak level in dB: amplitude over the 99th-percentile amplitude, clipped at 1.
    One scale for stems and mix, so a threshold such as 'strong = > 0.3' means the same in both.
    scale="engine": the paper-to-film engine's scale instead, dB-linear from 0.2 at the 5th percentile to 1 at the 95th
    (its audio.json strengths; only differences of db matter, so any dB offset gives the same result)."""
    db = np.asarray(db, float)
    if len(db) == 0:
        return db
    if scale == "engine":
        lo, hi = np.percentile(db, 5), np.percentile(db, 95)
        return np.clip((db - lo) / (hi - lo + 1e-9) * 0.8 + 0.2, 0, 1)
    return np.clip(10 ** ((db - np.percentile(db, 99)) / 20), 0, 1)
