"""The beat grid: tempo (searched or given), phase refined on onsets, downbeat phase and 8-bar phrase phase from
energy change, the grid check. Produces song.json's `grid` and its unknowns."""
import math

import numpy as np

from . import tempo
from .check import grid_check
from .dsp import FPS
from .onsets import strong

PHRASE = 8   # bars per phrase


def beat_times(off, P, duration):
    """Beats from the phase off to the end of the song."""
    return off + P * np.arange(int((duration - off) / P) + 1)


def refine_phase(off, P, ref, unit):
    """Move the phase by the median residual (within 60 ms) of reference onsets from the nearest grid unit
    (the beat for drum-stem kicks; a sixteenth for the mix's strong onsets, whose kicks are diffuse), then wrap it
    into [0, P) allowing a first beat up to 20 ms early (clamped to 0)."""
    if len(ref):
        u = (np.asarray(ref) - off) / unit
        res = (u - np.rint(u)) * unit
        res = res[np.abs(res) < 0.06]
        if len(res):
            off += float(np.median(res))
    off -= P * math.floor((off + 0.02) / P)
    return max(off, 0.0)


def beat_means(env, beats, duration, fps=FPS):
    """Mean of an envelope over each beat (the last beat runs to the end of the song)."""
    edges = np.minimum((np.append(beats, duration) * fps).astype(int), len(env))
    c = np.concatenate([[0.0], np.cumsum(env)])
    a, z = edges[:-1], np.maximum(edges[1:], edges[:-1] + 1)
    z = np.minimum(z, len(env))
    return (c[z] - c[a]) / np.maximum(z - a, 1)


def beat_change(envs, beats, duration):
    """Per beat: the summed level change in dB from the previous beat, each envelope over its own spread."""
    change = np.zeros(len(beats))
    for e in envs:
        be = 20 * np.log10(beat_means(e, beats, duration) + 1e-6)
        d = np.diff(be)
        change[1:] += np.abs(d) / (np.std(d) + 1e-9)
    return change


def backbeat_parity(times, beats, off, P, meter=4):
    """Parity of the beat indices that carry the strong snares/claps, only when the backbeat is evident: the on-beat
    snares split evenly over two beat phases half a bar apart (2 and 4), as tempo.evidence measures it, at least
    tempo.BACKBEAT_MIN. A snare on beat 3 alone (a half-time feel) or snares everywhere say nothing: None.
    Bank (10 songs with a beat, at the true tempo): needed for 1 (a stems song whose energy change ties between
    beat 4 and beat 1); the strong-hat parity used before on the mix was wrong on 1 song and right on none."""
    on = times[np.min(np.abs(times[:, None] - beats[None, :]), axis=1) < 0.04] if len(times) else times
    if len(on) < 4 or meter % 2:
        return None
    h = np.bincount(np.rint((on - off) / P).astype(int) % meter, minlength=meter)
    half = meter // 2
    q = max(range(half), key=lambda q: min(h[q], h[q + half]))
    return q % 2 if 2 * min(h[q], h[q + half]) / len(on) >= tempo.BACKBEAT_MIN else None


def allowed_phases(meter, parity=None):
    """The bar phases a backbeat parity (when known) does not contradict."""
    return [q for q in range(meter) if parity is None or meter % 2 or q % 2 != parity]


def bar_phase(change, meter, parity=None):
    """The downbeat is the beat phase (mod meter) where the energy changes most (phrase boundaries: drops,
    breakdowns, parts in and out); a backbeat parity, when known, rules out the phases it contradicts."""
    scores = [float(change[ph::meter].mean()) if len(change[ph::meter]) else 0.0 for ph in range(meter)]
    return max(allowed_phases(meter, parity), key=lambda q: scores[q]), scores


DOWNBEAT_MARGIN = 0.3   # the chosen bar phase must beat the runner-up by this many standard errors, else the
                        # downbeat is flagged. Bank (10 songs with a grid): the one miss with a sound grid scores
                        # 0.05; the correct songs 0.6 / 0.7 / 1.4 / 1.2-2.2.


def phase_margin(change, meter, ph, parity=None):
    """How clearly phase ph wins: (mean change at ph - mean at the best other allowed phase) over the standard error of
    that difference (per-beat spread / sqrt(beats) at each phase), and that runner-up phase. (inf, None) when no
    other phase is allowed."""
    rest = [q for q in allowed_phases(meter, parity) if q != ph]
    if not rest:
        return math.inf, None
    m = lambda q: float(change[q::meter].mean())
    se2 = lambda q: float(change[q::meter].var() / max(len(change[q::meter]), 1))
    alt = max(rest, key=m)
    return (m(ph) - m(alt)) / math.sqrt(se2(ph) + se2(alt) + 1e-12), alt


def beats_text(d):
    n = abs(d)
    return f"{'one' if n == 1 else n} beat{'s' if n > 1 else ''} {'later' if d > 0 else 'earlier'}"


def downbeat_question(bar1, alt_d, P, why):
    """The unknown that asks for bar 1: the chosen time and the runner-up phase alt_d beats away."""
    alt = bar1 + alt_d * P
    return unknown(f"downbeat uncertain: {why}",
                   f"Is bar 1 at {bar1:.2f} s or {beats_text(alt_d)} at {alt:.2f} s (or on another beat)?")


def phrase_phase(change, ph, meter, phrase=PHRASE):
    """The bar phase (mod phrase) with the most change: where 8-bar phrases start."""
    bch = change[ph::meter]
    scores = [float(bch[q::phrase].mean()) for q in range(min(phrase, len(bch)))]
    return (int(np.argmax(scores)) if scores else 0), scores


def unknown(what, question):
    return dict(what=what, question=question)


CREDIBLE_SHARP = 0.5   # an in-range tempo is credible when >= this share of the strong onsets sit on its sixteenths.
                       # 1 bank song has an unresolved tempo (the evidence pointed past 200): its true 90 scores 0.63,
                       # 120 (the in-range octave of the 240 the evidence chose) 0.88, the 3:2 relative 80 0.35.


def in_range_candidates(get, cands, peaks, ons, meter):
    """When the evidence points outside the range: the tempos inside it worth offering, best first. Each refined
    candidate and comb peak is taken to its prior octave; those inside the range (off the edge) with at least
    CREDIBLE_SHARP of the strong onsets on their sixteenths, by that share. Each gets a `sharpness` field."""
    out = []
    for b in [c["bpm"] for c in cands] + [b for b, _ in peaks]:
        d = tempo.prior_octave(b)
        if tempo.on_edge(d) or any(abs(d / c["bpm"] - 1) < 0.01 for c in out):
            continue
        c = get(d, "in range")
        c["sharpness"] = round(tempo.sharpness(c, ons, meter), 3)
        out.append(c)
    return sorted((c for c in out if c["sharpness"] >= CREDIBLE_SHARP), key=lambda c: -c["sharpness"])


def fit_tempo(o, ofps, duration, ons, meter):
    """Search 60-200 BPM; refine the best, its x2 and x1/2 (and the prior octave and its neighbours); decide.
    Returns (bpm, phase or None, grid fields, unknowns)."""
    sr_ = tempo.search(o, ofps, duration)
    ioi_s = tempo.kick_ioi_s(ons)
    best = sr_["best"]
    cands = []

    def get(bpm, relation=None):
        for c in cands:
            if abs(c["bpm"] / bpm - 1) < 0.002:
                return c
        s, b, off = tempo.refine(o, ofps, duration, bpm)
        c = dict(bpm=round(b, 3), score=round(s, 4), phase=round(off, 4), on_edge=tempo.on_edge(b),
                 relation=relation or f"x{bpm / best:g}")
        c["evidence"] = tempo.evidence(c, o, ofps, duration, ons, ioi_s, meter)
        cands.append(c)
        return c

    get(best / 2, "x1/2")
    get(best, "best")
    get(best * 2, "x2")
    fields = dict(clarity=round(sr_["clarity"], 3), ambiguous=False)
    unknowns = []
    if sr_["clarity"] < tempo.CLARITY_MIN:
        fields.update(candidates=cands, steady_beat=False)
        unknowns.append(unknown(f"no steady beat: pulse clarity {sr_['clarity']:.2f} (a beat scores >= {tempo.CLARITY_MIN})",
                                "Does this song have a steady beat? If so, give its tempo with --bpm."))
        return None, None, fields, unknowns
    starts = [best]
    for b, sc in sr_["peaks"]:
        if sc >= (1 - tempo.FAMILY_TOL) * max(s for _, s in sr_["peaks"]) and not any(tempo.octave_related(b, x) for x in starts):
            starts.append(b)
    walks = [tempo.decide(get, b) for b in starts]
    sharp = [round(tempo.sharpness(w[4], ons, meter), 3) for w in walks]
    k = int(np.argmax(sharp))
    chosen, amb, alt, reason, _ = walks[k]
    if len(walks) > 1:
        reason += " | tempo families (prior octave, onsets on sixteenths): " + ", ".join(
            f"{w[4]['bpm']:.2f} {s:.0%}" for w, s in zip(walks, sharp))
        rival = max((j for j in range(len(walks)) if j != k), key=lambda j: sharp[j])
        if chosen is not None and walks[rival][0] is not None and sharp[k] - sharp[rival] < 0.05:
            amb, alt = True, walks[rival][0]
    peaks = [dict(bpm=round(b, 2), score=round(s, 4), relation="peak") for b, s in sr_["peaks"]
             if all(abs(b / c["bpm"] - 1) > 0.01 for c in cands)]
    fields.update(candidates=sorted(cands, key=lambda c: c["bpm"]) + peaks, steady_beat=True, decision=reason)
    if chosen is None:
        inside = in_range_candidates(get, cands, sr_["peaks"], ons, meter)
        if not inside:
            unknowns.append(unknown(f"tempo unresolved: {reason}",
                                    f"Is the beat outside {tempo.LO:g}-{tempo.HI:g} BPM? Give the tempo with --bpm."))
            return None, None, fields, unknowns
        chosen, alt = inside[0], (inside[1] if len(inside) > 1 else walks[k][4])
        peaks = [p for p in peaks if all(abs(p["bpm"] / c["bpm"] - 1) > 0.01 for c in cands)]
        by_onsets = ", ".join(f"{c['bpm']:.2f} {c['sharpness']:.0%}" for c in inside)
        ask = f"{round(chosen['bpm'], 1):g} or {round(alt['bpm'], 1):g} BPM"
        fields.update(candidates=sorted(cands, key=lambda c: c["bpm"]) + peaks, ambiguous=True,
                      decision=f"the grid uses {chosen['bpm']:g} and asks {ask} (in range, by onsets on sixteenths: "
                               f"{by_onsets}); the octave walk alone ended outside the range: {reason}")
        unknowns.append(unknown(f"tempo unresolved: {reason}; in range, by onsets on sixteenths: {by_onsets}"
                                f"; the grid uses {chosen['bpm']:g}", f"Is the beat {ask}?"))
        return chosen["bpm"], chosen["phase"], fields, unknowns
    if amb:
        fields["ambiguous"] = True
        lo_, hi_ = sorted([chosen["bpm"], alt["bpm"]])
        unknowns.append(unknown(f"half/double undecided ({reason}); the grid uses {chosen['bpm']:g}",
                                f"Is the beat {round(lo_, 1):g} or {round(hi_, 1):g} BPM?"))
    return chosen["bpm"], chosen["phase"], fields, unknowns


def fit_grid(o, ofps, duration, ons, envs, meter=4, bpm=None, first_beat=None, stems=False):
    """The whole grid. o/ofps: the pooled onset envelope; ons: onsets {kind: (t, s)}; envs: raw 100 fps envelopes
    (stem envelopes with stems, else low/mid/high bands) for the bar and phrase phase.
    bpm given: no tempo search, the phase is still fitted. first_beat given: it is bar 1's downbeat."""
    empty = dict(bpm=None, meter=meter, beat_period=None, first_beat=None, bar1_s=None, beats=[], downbeats=[],
                 candidates=[], ambiguous=False, steady_beat=None, check=None, downbeat_flagged=None,
                 downbeat_margin=None, clarity=None)
    if bpm is None:
        bpm, off, fields, unknowns = fit_tempo(o, ofps, duration, ons, meter)
        grid = dict(empty, **fields, source="search")
        if bpm is None:
            return grid, unknowns
    else:
        s, off = (float(v[0]) for v in tempo.grid_scores(o, ofps, duration, np.array([bpm]), 0.001))
        grid = dict(empty, steady_beat=True, source="given",
                    candidates=[dict(bpm=bpm, score=round(s, 4), relation="given", phase=round(off, 4))])
        unknowns = []
    P = 60.0 / bpm
    if first_beat is not None:
        off = first_beat - P * math.floor(first_beat / P)
    elif stems:
        off = refine_phase(off, P, ons["kick"][0], P)
    else:
        ref = np.concatenate([strong(ons, k) for k in ("kick", "snare", "hat")])
        off = refine_phase(off, P, ref, P / 4)
    beats = beat_times(off, P, duration)
    keys = ("bass", "drums", "vocals", "other") if stems else ("low", "mid", "high")
    change = beat_change([envs[k] for k in keys], beats, duration)
    margin, alt = math.inf, None
    if first_beat is not None:
        ph = int(round((first_beat - off) / P)) % meter
    else:
        parity = backbeat_parity(strong(ons, "snare"), beats, off, P, meter)
        ph, _ = bar_phase(change, meter, parity)
        margin, alt = phase_margin(change, meter, ph, parity)
    downbeats = beats[ph::meter]
    if first_beat is not None:
        phr = int(np.argmin(np.abs(downbeats - first_beat)))
    else:
        phr, _ = phrase_phase(change, ph, meter)
    phr = min(phr, len(downbeats) - 1)
    kicks = strong(ons, "kick")
    check = grid_check(beats, downbeats, kicks, meter)
    if check["verdict"] != "ok":
        unknowns.append(unknown(f"grid check suspect: {check['reason']}",
                                "Is the beat grid right? Check a few bars by ear, or give --bpm and --first-beat."))
    bar1 = float(downbeats[phr])
    why = [w for w, bad in ((f"bar phase wins by {margin:.2f} standard errors (< {DOWNBEAT_MARGIN})", margin < DOWNBEAT_MARGIN),
                            ("half/double time undecided", grid["ambiguous"]),
                            ("grid check suspect", check["verdict"] != "ok")) if bad]
    flagged = first_beat is None and bool(why)
    if flagged:
        d = ((alt if alt is not None else ph + 1) - ph) % meter
        d = d - meter if d > meter / 2 and bar1 - (meter - d) * P >= 0 else d
        unknowns.append(downbeat_question(bar1, d, P, "; ".join(why)))
    grid.update(downbeat_flagged=flagged, downbeat_margin=None if math.isinf(margin) else round(margin, 3),
                bpm=round(bpm, 4), beat_period=round(P, 6), first_beat=round(float(beats[0]), 4),
                bar1_s=round(float(downbeats[phr]), 4), bar1_index=phr,
                beats=[round(float(b), 4) for b in beats], downbeats=[round(float(b), 4) for b in downbeats], check=check)
    return grid, unknowns
