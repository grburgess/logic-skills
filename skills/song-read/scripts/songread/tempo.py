"""Constant-tempo search: an onset envelope, a comb score over (tempo, phase), ranked candidates, the edge guard,
and the half/double decision from evidence (kick IOI, snare backbeat, hat subdivision, bar repetition)."""
import numpy as np
from scipy.ndimage import maximum_filter1d
from scipy.signal import find_peaks

from .check import lock_share, phase_hist
from .onsets import strong

LO, HI = 60.0, 200.0   # BPM search range
EDGE = 0.5             # a fit within this many BPM of LO or HI is not a fit
COARSE_STEP = 0.02     # BPM
CLARITY_MIN = 1.5      # best comb score / median over tempos; below it there is no steady beat


def onset_envelope(signals, sr):
    """Spectral-flux onset envelope at 22050/32 fps (~1.45 ms) of each signal, each over its 99th percentile,
    summed, then max-pooled over +-1 frame (the comb looks at the best of three frames around each beat)."""
    import librosa
    o = 0.0
    for x in signals:
        e = librosa.onset.onset_strength(y=librosa.resample(x, orig_sr=sr, target_sr=22050), sr=22050,
                                         hop_length=32, lag=1, max_size=1)
        o = o + e / (np.percentile(e, 99) + 1e-9)
    return maximum_filter1d(o, 3), 22050 / 32


def grid_scores(o, ofps, duration, bpms, step):
    """For every tempo, the best phase (searched at `step` s) and its score: the mean pooled envelope at the beats.
    Vectorised over phases and beats; one numpy pass per tempo. Returns (scores, phases) arrays."""
    scores, offs = np.empty(len(bpms)), np.empty(len(bpms))
    n_o = len(o)
    for i, bpm in enumerate(bpms):
        P = 60.0 / bpm
        ph = np.arange(0, P, step)
        k = np.arange(int(duration / P) + 1)
        idx = np.rint((ph[:, None] + P * k[None, :]) * ofps).astype(np.int64)
        ok = (idx > 2) & (idx < n_o - 2)
        v = np.where(ok, o[np.clip(idx, 0, n_o - 1)], 0.0)
        s = v.sum(axis=1) / np.maximum(ok.sum(axis=1), 1)
        j = int(np.argmax(s))
        scores[i], offs[i] = s[j], ph[j]
    return scores, offs


def refine(o, ofps, duration, bpm):
    """Fine fit around a tempo: +-0.02 BPM at 0.001 BPM, phase at 1 ms. Returns (score, bpm, phase)."""
    bpms = np.arange(bpm - 0.02, bpm + 0.02, 0.001)
    s, ph = grid_scores(o, ofps, duration, bpms, 0.001)
    j = int(np.argmax(s))
    return float(s[j]), float(bpms[j]), float(ph[j])


def on_edge(bpm, lo=LO, hi=HI):
    """True when a fitted tempo is outside the search range or within EDGE BPM of its ends."""
    return not (lo + EDGE <= bpm <= hi - EDGE)


def search(o, ofps, duration, lo=LO, hi=HI, top=5):
    """Coarse comb search over lo-hi BPM. Returns the curve (bpms, scores), the coarse best, the top local peaks
    (at least 1 BPM apart) and the pulse clarity (best score over the median score)."""
    bpms = np.arange(lo, hi, COARSE_STEP)
    sc, _ = grid_scores(o, ofps, duration, bpms, 0.004)
    pk, _ = find_peaks(np.concatenate([[-1.0], sc, [-1.0]]), distance=int(1.0 / COARSE_STEP))
    pk = sorted(pk - 1, key=lambda i: -sc[i])[:top]
    return dict(best=float(bpms[int(np.argmax(sc))]), peaks=[(float(bpms[i]), float(sc[i])) for i in pk],
                clarity=float(sc.max() / (np.median(sc) + 1e-12)))


def kick_ioi_s(ons):
    """The most common interval between consecutive strong kicks, in seconds (5 ms bins, up to 3 s); None if < 8 kicks."""
    k = strong(ons, "kick")
    if len(k) < 8:
        return None
    ioi = np.diff(k)
    ioi = ioi[(ioi > 0.1) & (ioi < 3.0)]
    if not len(ioi):
        return None
    h, e = np.histogram(ioi, bins=np.arange(0.1, 3.0, 0.005))
    return float(e[np.argmax(h)] + 0.0025)


def comb_at(o, ofps, duration, P, off):
    """Mean pooled envelope at the grid off + k * P (the comb score of one phase)."""
    idx = np.rint((off + P * np.arange(int(duration / P) + 1)) * ofps).astype(np.int64)
    idx = idx[(idx > 2) & (idx < len(o) - 2)]
    return float(o[idx].mean()) if len(idx) else 0.0


def evidence(c, o, ofps, duration, ons, ioi_s, meter=4):
    """Numbers that say whether a candidate (bpm, phase, score) is the beat, its half or its double:
    onbeat   share of strong kicks within 40 ms of a beat, corrected for chance (0 = random, 1 = all on beats; strong
             snares when there are fewer than 8 kicks);
    half     onset envelope at the mid-beats over that at the beats (near 1: the mid-beats are beats too);
    kick_ioi_beats  the kick IOI peak in beats;
    backbeat 0-1, strong on-beat snares split evenly over beats 2 and 4 (0.5 = on every beat, 0 = on one beat a bar);
    hats_per_beat  median hat onsets per beat (4 = sixteenths, which at double tempo are eighths);
    repetition  mean cosine similarity of consecutive bars' 16-step onset patterns (reported, not voted)."""
    P, off = 60.0 / c["bpm"], c["phase"]
    beats = off + P * np.arange(int((duration - off) / P) + 1)
    ks = strong(ons, "kick")
    ks = ks if len(ks) >= 8 else strong(ons, "snare")
    chance = min(1.0, 2 * 0.04 / P)
    sn = strong(ons, "snare")
    sn = sn[np.min(np.abs(sn[:, None] - beats[None, :]), axis=1) < 0.04] if len(sn) else sn
    backbeat = None
    if len(sn) >= 4 and meter % 2 == 0:
        h = np.bincount(np.rint((sn - off) / P).astype(int) % meter, minlength=meter)
        half = meter // 2
        backbeat = max(2 * min(h[q], h[q + half]) for q in range(half)) / len(sn)
    ht = ons.get("hat", (np.zeros(0),))[0]
    per_beat = np.histogram(ht, bins=beats - 0.02)[0] if len(ht) and len(beats) > 1 else np.zeros(0)
    per_beat = per_beat[per_beat > 0]
    return dict(onbeat=round((lock_share(ks, beats) - chance) / (1 - chance + 1e-9), 3) if len(ks) >= 8 else None,
                half=round(comb_at(o, ofps, duration, P, off + P / 2) / (c["score"] + 1e-12), 3),
                kick_ioi_beats=round(ioi_s / P, 3) if ioi_s else None,
                backbeat=round(float(backbeat), 3) if backbeat is not None else None,
                hats_per_beat=float(np.median(per_beat)) if len(per_beat) else None,
                repetition=bar_repetition(ons, off, P * meter, duration))


def bar_repetition(ons, off, bar, duration):
    """Mean cosine similarity between consecutive bars' 16-step patterns of onset strength (all kinds summed)."""
    nb = int((duration - off) / bar)
    if nb < 2:
        return None
    m = np.zeros((nb, 16))
    for t, s in ons.values():
        q = np.rint((np.asarray(t) - off) / (bar / 16)).astype(int)
        ok = (q >= 0) & (q < nb * 16)
        np.add.at(m, (q[ok] // 16, q[ok] % 16), np.asarray(s)[ok])
    a, b = m[:-1], m[1:]
    na, nb_ = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    use = (na > 0) & (nb_ > 0)
    return round(float(np.mean((a * b).sum(1)[use] / (na[use] * nb_[use]))), 3) if use.any() else None


BACKBEAT_MIN = 0.75  # snares on 2 and 4
PRIOR_BPM = 120.0    # centre of the tempo prior (librosa's default start_bpm): of an octave chain the read takes the
                     # tempo nearest it in log2, i.e. one inside ~85-170 BPM. On the bank every true tempo is that
                     # octave of its comb best (10 of 10 songs with a beat); the comb itself favours the slowest octave
                     # in range (4 of 10 songs read at half tempo with a flat 60-200 search).


def prior_octave(bpm, lo=LO, hi=HI):
    """Of bpm * 2^k inside [lo, hi], the one nearest PRIOR_BPM in log2 (bpm itself if none is inside)."""
    chain = [bpm * 2.0 ** k for k in range(-4, 5) if lo <= bpm * 2.0 ** k <= hi]
    return min(chain, key=lambda b: abs(np.log2(b / PRIOR_BPM))) if chain else bpm


def votes(slow, fast):
    """Evidence on a pair (c, 2c). For the faster: the double holds clearly more strong kicks on its beats
    (on-beat share at c under 75 % of that at 2c); sixteenth hats at c (a median of 4 per beat: eighths at 2c; 5 or
    more is denser than sixteenths, rolls or shakers, and says nothing about the octave: 1 bank song, 105 BPM with
    5 per beat, read as a vote for 210 before). For the slower: snares on beats 2 and 4 at c; a kick on every beat at c.
    The mid-beat energy ratio (`half`) is reported, not voted: on the bank it is >= 0.7 at the true tempo in 4 of 9
    songs and at its half in 6 of 9, no better than a coin.
    Returns (votes_slow, votes_fast) as lists of reasons."""
    e, f = slow["evidence"], fast["evidence"]
    b1, b2 = f"{slow['bpm']:.2f}", f"{fast['bpm']:.2f}"
    vs, vf = [], []
    if e["onbeat"] is not None and f["onbeat"] is not None and f["onbeat"] >= 0.3 and e["onbeat"] < 0.75 * f["onbeat"]:
        vf.append(f"kicks on beats: {e['onbeat']:.2f} at {b1} vs {f['onbeat']:.2f} at {b2}")
    if e["hats_per_beat"] is not None and 3.5 <= e["hats_per_beat"] < 4.5:
        vf.append(f"{e['hats_per_beat']:g} hats per beat at {b1} = eighths at {b2}")
    if e["backbeat"] is not None and e["backbeat"] >= BACKBEAT_MIN:
        vs.append(f"snares on beats 2 and 4 at {b1} (backbeat {e['backbeat']})")
    if e["kick_ioi_beats"] is not None and abs(e["kick_ioi_beats"] - 1) < 0.05:
        vs.append(f"a kick on every beat at {b1}")
    return vs, vf


def decide(get, best):
    """The tempo of one octave chain: the prior octave d of `best`, checked against d/2 and 2d.
    `get(bpm)` returns a refined candidate. A neighbour inside the range with at least as many votes as d makes the
    read ambiguous between d and it (the grid uses d: the prior picks, it does not settle split evidence); a neighbour
    outside the range with more votes than d leaves the tempo unresolved (edge guard).
    Returns (chosen or None, ambiguous, alternative or None, reason, d)."""
    d = get(prior_octave(best))
    why = [f"{d['bpm']:.2f} is the octave of {best:.2f} nearest {PRIOR_BPM:g} BPM"]
    lower, upper = get(d["bpm"] / 2), get(2 * d["bpm"])
    rivals, outside = [], []
    for n, (vd, vn) in ((lower, votes(lower, d)[::-1]), (upper, votes(d, upper))):
        if vd or vn:
            why.append(f"{d['bpm']:.2f} vs {n['bpm']:.2f}: " + "; ".join(vd + vn))
        if on_edge(n["bpm"]):
            if len(vn) > len(vd):
                outside.append(n)
        elif vn and len(vn) >= len(vd):
            rivals.append(n)
    reason = " | ".join(why)
    if outside:
        n = outside[0]
        return None, False, None, f"the evidence points to {n['bpm']:.2f} BPM, on or past the edge of [{LO:g}, {HI:g}] ({reason})", n
    if rivals:
        return d, True, max(rivals, key=lambda c: c["score"]), reason, d
    return d, False, None, reason, d


FAMILY_TOL = 0.03   # comb peaks this close to the best start their own octave walk


def octave_related(a, b, tol=0.01):
    """True when a / b is a power of two (within tol)."""
    r = np.log2(a / b)
    return abs(r - round(r)) < tol


def sharpness(c, ons, meter=4):
    """Share of the strong kick / snare / hat onsets within 0.2 sixteenth of a sixteenth of the candidate's grid:
    the right tempo family puts them on sixteenths, a x3 or x2/3 relative smears them."""
    t = np.concatenate([strong(ons, k) for k in ("kick", "snare", "hat")])
    return phase_hist(t, c["phase"], 60.0 / c["bpm"], meter)[1] if len(t) else 0.0
