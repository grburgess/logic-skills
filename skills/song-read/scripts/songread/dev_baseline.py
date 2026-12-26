"""DEV ONLY, not part of the CLI: the comparison baseline. Runs the films' ORIGINAL grid code on the bank songs with
the same inputs song-read eval uses (stems where the truth names them, else the mix alone) and prints bpm and the
first-downbeat error per song, so a song-read change can be judged against what the old code got.

The two engines below are vendored, as close to verbatim as a function can be, from
  stems: ~/.claude/skills/paper-to-film/assets/engine/analysis/analyze.py (fit_grid 90-180 BPM on drums + mix,
         phase on drum-stem kicks; main: bar phase from stem change, phrase phase, bar 0 = first phrase downbeat)
  mix:   the mix-only copies (two projects' analysis/analyze.py: 60-180 BPM on the mix, phase on the sixteenth grid
         of all strong onsets, backbeat parity from strong hats, bar 0 = first downbeat), without per-part overrides.
The only change: the stems engine's coarse search loop is vectorised over phases (same scores, minutes faster).
They are the comparison baseline, not the implementation.

Run:  uv run --project skills/song-read python -m songread.dev_baseline [id,...]
Held-out songs are refused."""
import math
import sys

import numpy as np
from scipy.signal import sosfiltfilt

from . import bank as bk
from . import io, scoring
from .dsp import FPS, band_onsets, band_sos, frame_rms

SR = 44100


def _pooled_scores(o, ofps, duration, bpm, offs):
    P = 60 / bpm
    ts = offs[:, None] + P * np.arange(int(duration / P) + 1)[None, :]
    idx = np.round(ts * ofps).astype(int)
    ok = (idx > 2) & (idx < len(o) - 2)
    idx = np.where(ok, idx, 3)
    v = np.maximum(np.maximum(o[idx - 1], o[idx]), o[idx + 1]) * ok
    return v.sum(axis=1) / ok.sum(axis=1)


def _env(x, sr):
    import librosa
    e = librosa.onset.onset_strength(y=librosa.resample(x, orig_sr=sr, target_sr=22050), sr=22050, hop_length=32, lag=1, max_size=1)
    return e / (np.percentile(e, 99) + 1e-9)


def _search(o, ofps, duration, lo, hi):
    best = (0, None, None)
    for bpm in np.arange(lo, hi, 0.02):
        offs = np.arange(0, 60 / bpm, 0.004)
        s = _pooled_scores(o, ofps, duration, bpm, offs)
        j = int(np.argmax(s))
        if s[j] > best[0]:
            best = (float(s[j]), float(bpm), float(offs[j]))
    return best


def _beat_change(envs, beats, keys):
    def beat_energy(e):
        return np.array([e[int(beats[i] * FPS): int(beats[i + 1] * FPS)].mean() if i + 1 < len(beats) else 0 for i in range(len(beats))])
    change = np.zeros(len(beats))
    for k in keys:
        be = 20 * np.log10(beat_energy(envs[k]) + 1e-6)
        change[1:] += np.abs(np.diff(be)) / (np.std(np.diff(be)) + 1e-9)
    return change


def stems_engine(mix, stems, duration):
    o = _env(stems["drums"], SR) + _env(mix, SR)
    ofps = 22050 / 32
    best = _search(o, ofps, duration, 90.0, 180.0)
    _, bpm, off = best
    if bpm < 90.5 or bpm > 179.5:
        return dict(bpm=None, note=f"edge {bpm:.2f}")
    for b2 in np.arange(bpm - 0.02, bpm + 0.02, 0.001):
        offs = np.arange(off - 0.01, off + 0.01, 0.001)
        s = _pooled_scores(o, ofps, duration, b2, offs)
        j = int(np.argmax(s))
        if s[j] > best[0]:
            best = (float(s[j]), float(b2), float(offs[j]))
    _, bpm, off = best
    P = 60 / bpm
    kick_t, _ = band_onsets(stems["drums"], SR, None, 120, win=0.012, min_gap=0.2, rel_db=12)
    res = kick_t - (off + np.round((kick_t - off) / P) * P)
    res = res[np.abs(res) < 0.06]
    off = off + float(np.median(res))
    off = off - P * math.floor(off / P)
    beats = off + P * np.arange(int((duration - off) / P) + 1)
    n = int(math.ceil(duration * FPS))
    envs = {s: frame_rms(stems[s], SR)[:n] for s in ("vocals", "drums", "bass", "other")}
    change = _beat_change(envs, beats, ("bass", "drums", "vocals", "other"))
    ph = int(np.argmax([change[q::4].mean() for q in range(4)]))
    downbeats = beats[ph::4]
    bch = np.array([change[ph + 4 * b] for b in range(len(downbeats)) if ph + 4 * b < len(change)])
    phr = int(np.argmax([bch[q::8].mean() for q in range(8)]))
    return dict(bpm=bpm, bar0=float(downbeats[phr]), first_downbeat=float(downbeats[0]), note="stems 90-180")


def _mix_onsets(mix):
    def amp(db):
        return np.sqrt(10 ** (np.asarray(db) / 10))
    kt, kdb = band_onsets(mix, SR, 55, 120, win=0.012, min_gap=0.12, rel_db=9)
    ka = amp(kdb)
    keep = ka >= 0.5 * np.percentile(ka, 99) if len(ka) else np.zeros(0, bool)
    kt, ka = kt[keep], ka[keep]
    st, sdb = band_onsets(mix, SR, 150, 4000, win=0.010, min_gap=0.1, rel_db=10)
    sa = amp(sdb)
    if len(kt) and len(st):
        dist = np.min(np.abs(st[:, None] - kt[None, :]), axis=1)
        st, sa = st[dist >= 0.06], sa[dist >= 0.06]
    ht, hdb = band_onsets(mix, SR, 6000, None, win=0.006, min_gap=0.06, rel_db=9)
    ha = amp(hdb)
    rms_db = 20 * np.log10(frame_rms(mix, SR) + 1e-9)
    out = {}
    for k, (t, a) in {"kick": (kt, ka), "snare": (st, sa), "hat": (ht, ha)}.items():
        ok = rms_db[np.minimum((t * FPS).astype(int), len(rms_db) - 1)] > -45.0 if len(t) else np.zeros(0, bool)
        out[k] = (t[ok], a[ok])
    return out


def _s01(a):
    return np.clip(a / (np.percentile(a, 99) + 1e-12), 0, 1) if len(a) else a


def mix_engine(mix, duration):
    ons = _mix_onsets(mix)
    strong = np.concatenate([t[_s01(a) > 0.3] for t, a in ons.values()])
    o, ofps = _env(mix, SR), 22050 / 32
    _, bpm, off = _search(o, ofps, duration, 60.0, 180.0)
    if bpm < 60.5 or bpm > 179.5:
        return dict(bpm=None, note=f"edge {bpm:.2f}")
    best = (0, None, None)
    for b2 in np.arange(bpm - 0.02, bpm + 0.02, 0.001):
        offs = np.arange(0, 60 / b2, 0.001)
        s = _pooled_scores(o, ofps, duration, b2, offs)
        j = int(np.argmax(s))
        if s[j] > best[0]:
            best = (float(s[j]), float(b2), float(offs[j]))
    _, bpm, off = best
    P = 60 / bpm
    U = P / 4
    u = (strong - off) / U
    res = (u - np.round(u)) * U
    res = res[np.abs(res) < 0.06]
    off = off + float(np.median(res))
    off = max(off - P * math.floor((off + 0.02) / P), 0.0)
    beats = off + P * np.arange(int((duration - off) / P) + 1)
    n = int(math.ceil(duration * FPS))
    envs = {name: frame_rms(sosfiltfilt(band_sos(lo, hi, SR), mix), SR)[:n]
            for name, (lo, hi) in {"low": (None, 150), "mid": (150, 2000), "high": (4000, None)}.items()}
    change = _beat_change(envs, beats, ("low", "mid", "high"))
    ht, ha = ons["hat"]
    hs = ht[_s01(ha) >= 0.5]
    bb = np.bincount(np.round((hs - off) / P).astype(int) % 4, minlength=4)
    par = 1 if bb[1] + bb[3] >= bb[0] + bb[2] else 0
    sc = [change[q::4].mean() for q in range(4)]
    ph = max([q for q in range(4) if q % 2 != par], key=lambda q: sc[q])
    downbeats = beats[ph::4]
    return dict(bpm=bpm, bar0=float(downbeats[0]), first_downbeat=float(downbeats[0]), note="mix 60-180")


def run(ids=None):
    bank = bk.bank_path()
    print(f"{'song':24} {'truth':>8} {'old bpm':>8} {'tempo':8} {'dbeat ms':>8}  engine")
    for sid in ids or bk.song_ids(bank):
        truth = bk.load_truth(sid, bank)
        if truth["held_out"]:
            print(f"{sid:24} held out: not read")
            continue
        mix = io.load_mono(truth["audio"]["path"], SR)
        duration = len(mix) / SR
        if truth.get("stems"):
            r = stems_engine(mix, io.load_stems(truth["stems"], len(mix), SR), duration)
        else:
            r = mix_engine(mix, duration)
        t = truth["tempo"]
        g = dict(bpm=r["bpm"], steady_beat=r["bpm"] is not None, ambiguous=False)
        outcome, _ = scoring.tempo_outcome(t["bpm"], t["steady_beat"], (t["decision"] or {}).get("kind"), g)
        fd = truth["first_downbeat_s"]
        err = "-"
        if fd and r["bpm"] and t["bpm"]:
            err = f"{scoring.downbeat_error(r['bar0'], fd['value'], 4 * 60.0 / t['bpm']) * 1000:.0f}"
        bpm = f"{r['bpm']:.3f}" if r["bpm"] else "none"
        print(f"{sid:24} {t['bpm'] or 0:8.3f} {bpm:>8} {outcome:8} {err:>8}  {r['note']}", flush=True)


if __name__ == "__main__":
    run(sys.argv[1].split(",") if len(sys.argv) > 1 else None)
