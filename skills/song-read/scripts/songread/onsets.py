"""Kick / snare / hat onsets (from a drums stem, or from the mix alone) and vocal-chop onsets.
Every function returns {kind: (times, strength 0-1)}."""
import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import find_peaks, sosfiltfilt

from .dsp import band_onsets, band_sos, frame_rms, strength01, FPS

SILENCE_DB = -45.0   # mix level under which an onset is noise (a fade tail, a noise floor after the music)


def drum_onsets(d, sr):
    """Kick / clap-snare / hat onsets from the drums stem."""
    kt, kdb = band_onsets(d, sr, None, 120, win=0.012, min_gap=0.15, rel_db=12)
    # clap / snare: 1.5-5 kHz attacks with a long noisy 0.5-5 kHz tail (40-120 ms); kicks and hats have tails 12-30 dB lower
    st, _ = band_onsets(d, sr, 1500, 5000, win=0.010, min_gap=0.1, rel_db=10)
    xb = sosfiltfilt(band_sos(500, 5000, sr), d)
    e = np.sqrt(np.convolve(xb.astype(np.float64) ** 2, np.ones(441) / 441, mode="same"))
    tail = np.array([20 * np.log10(e[int((t + 0.04) * sr):int((t + 0.12) * sr)].mean() + 1e-9) for t in st])
    if len(st):
        rel = np.array([tail[i] - tail[np.abs(st - st[i]) < 2.5].max() for i in range(len(st))])
        keep = (rel > -8) & (tail > np.percentile(tail, 95) - 25)
        st, tail = st[keep], tail[keep]
    ht, hdb = band_onsets(d, sr, 7000, None, win=0.006, min_gap=0.06, rel_db=9)
    for other, gap in ((st, 0.04), (kt, 0.03)):   # a hat at a snare or kick attack is that drum's top end
        if len(other) and len(ht):
            keep = np.min(np.abs(ht[:, None] - other[None, :]), axis=1) > gap
            ht, hdb = ht[keep], hdb[keep]
    return {"kick": (kt, strength01(kdb)), "snare": (st, strength01(tail)), "hat": (ht, strength01(hdb))}


def mix_onsets(mix, sr):
    """Kick / snare / hat onsets from the full mix: kick = band onset below 120 Hz; snare/clap = band onset
    150 Hz - 4 kHz at least 60 ms from a kick; hat = band onset above 6 kHz. Onsets in near-silence are dropped."""
    kt, kdb = band_onsets(mix, sr, None, 120, win=0.012, min_gap=0.12, rel_db=9)
    st, sdb = band_onsets(mix, sr, 150, 4000, win=0.010, min_gap=0.1, rel_db=10)
    if len(kt) and len(st):
        keep = np.min(np.abs(st[:, None] - kt[None, :]), axis=1) >= 0.06
        st, sdb = st[keep], sdb[keep]
    ht, hdb = band_onsets(mix, sr, 6000, None, win=0.006, min_gap=0.06, rel_db=9)
    rms_db = 20 * np.log10(frame_rms(mix, sr) + 1e-9)
    out = {}
    for k, (t, db) in {"kick": (kt, kdb), "snare": (st, sdb), "hat": (ht, hdb)}.items():
        ok = rms_db[np.minimum((t * FPS).astype(int), len(rms_db) - 1)] > SILENCE_DB if len(t) else np.zeros(0, bool)
        out[k] = (t[ok], strength01(db[ok]))
    return out


def vocal_onsets(v, sr):
    """Vocal-chop onsets: log-mel flux peaks on the vocal stem while it is active (within 30 dB of its loudest).
    Strength = flux over its 95th percentile, clipped to [0.1, 1]."""
    import librosa
    y = librosa.resample(v, orig_sr=sr, target_sr=22050)
    hop = 110   # ~5 ms
    fl = librosa.onset.onset_strength(y=y, sr=22050, hop_length=hop, n_mels=64, fmax=8000)
    rdb = 20 * np.log10(librosa.feature.rms(y=y, frame_length=1024, hop_length=hop)[0] + 1e-9)
    active = rdb > np.percentile(rdb, 99) - 30
    fps = 22050 / hop
    thr = uniform_filter1d(fl, int(0.4 * fps)) * 1.5 + 0.15 * np.percentile(fl, 99)
    pk, _ = find_peaks(fl, distance=int(0.09 * fps))
    pk = [p for p in pk if fl[p] > thr[p] and active[min(len(active) - 1, p + int(0.03 * fps))]]
    if not pk:
        return {"vocal": (np.zeros(0), np.zeros(0))}
    s = fl[pk]
    return {"vocal": (np.array(pk) / fps, np.clip(s / np.percentile(s, 95), 0.1, 1.0))}


def strong(ons, kind, thr=0.3):
    """Times of the onsets of one kind whose strength is above thr."""
    t, s = ons.get(kind, (np.zeros(0), np.zeros(0)))
    return np.asarray(t)[np.asarray(s) > thr]


def as_pairs(ons):
    """{kind: [[time, strength], ...]} rounded for song.json."""
    return {k: [[round(float(a), 3), round(float(b), 3)] for a, b in zip(t, s)] for k, (t, s) in ons.items()}
