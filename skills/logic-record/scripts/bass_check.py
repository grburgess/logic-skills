#!/usr/bin/env python3
"""Check a recorded bass DI, alone and against the kick. Reads only.

  bass_check.py BASS.wav [--kick KICK.wav] [--bpm 120] [--start 0] [--json OUT.json]

Both files must start at the same time. --bpm gives bars and beats (4/4) and a grid for notes without a kick; --start is
where bar 1 begins, in seconds. Run it once per take to compare takes.

take: notes, tuning, level, clipping, hum, and timing against the kick. A steady push or lag is the player's feel: it is
reported once and never listed as an edit. Only notes that leave that feel are.
kick: who is lowest, how long the kick rings, how loud each is at the hits, and whether the lows cancel.

It lists what stands out. Whether that is a fault, and what to do, is for the ear and the bass engineer.
If bass or kick has almost nothing above 600 Hz, `starts_sure` is false: the count is rough, and no timing or level edits
are given. Read `warnings` first.

Levels are judged against the notes around them, and every limit widens with how much the player varies. With --bpm, a
fault that a looped region repeats is listed once, with `repeats`. One real take, 2026-12-27: 312 edits before this, 41
after; the player heard none of the ten that were tried. Many of
the 33 tuning edits among those 41 were a low string that was sharp every time or a note that moves: now `off_notes` and a warning.

Known limits, all from made-up audio, not from records:
- A note more than 50 cents off counts as the next note. Tuning is mostly not judged in 16ths from about 150 bpm.
- A quiet note under a louder ringing one can be missed, and a lateness under 20 ms there is not judged.
- Finger noise 30 to 90 ms before a note, over a note still ringing, can pass for an early start.
- A kick file that starts a 16th, a half or a whole beat off looks right; one that is less than 18 ms off looks like feel.
"""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter1d
from scipy.signal import butter, resample_poly, sosfiltfilt, welch

LIMITS = {
    "unclear_share": 1 / 3,  # above this no edits: 0.45 on one released bass with printed effects, whose count was 48 % too high
    "timing_ms": 12,          # away from the player's own feel
    "feel_ms": 5,             # a steady offset smaller than this is not mentioned
    "tuning_cents": 15,       # away from the take's own tuning, or 3 times the take's own spread if that is more
    "moves_cents": 30,        # one end of a note this far from the whole of it: the note moves, so it has no tuning to judge
    "level_db": 4,            # a single note against the notes around it, or 3 times their spread if that is more
    "ghost_db": 11,           # quieter than this is a ghost note: played so, counted, not an edit
    "together_ms": 18,        # a steady offset larger than this may be the files, not the player
    "boom_db": 5,             # one pitch against the others, in its lows, most times it is played
    "hum_db": 12,             # a mains line above its neighbours in the gaps
    "same_band_octaves": 1/3,  # strongest lows of kick and bass closer than this
    "kick_long_ms": 300,      # until the kick has fallen 20 dB
    "kick_covered_db": 3,     # the bass is this much louder than the kick at the hits, 40 to 120 Hz
    "cancel_db": -1.5,        # lows of the sum against the two powers added
    "agree": 0.7,             # share of the hits that must agree about cancelling
    "dark_db": -42,           # above 600 Hz against the whole: below this, note starts are only roughly known
    "dull_db": -26,           # 200 to 2000 Hz against 40 to 200 Hz
}
NAMES = "C C# D D# E F F# G G# A A# B".split()


def load(path):
    """(rate, mono samples). Mono, or the mean of two channels."""
    if not Path(path).is_file():
        raise SystemExit(f"no such file: {path}")
    rate, channels = map(int, subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate,channels", "-of",
         "csv=p=0", path], capture_output=True, text=True, check=True).stdout.strip().split(","))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return rate, np.frombuffer(raw, np.float32).reshape(-1, channels).astype(float).mean(axis=1)


def db(power):
    return 10 * np.log10(np.maximum(power, 1e-20))


def band(x, rate, low, high):
    return sosfiltfilt(butter(4, (low, high), "bandpass", fs=rate, output="sos"), x)


def note_name(f):
    """Logic's names: middle C is C3."""
    midi = int(round(69 + 12 * np.log2(f / 440)))
    return f"{NAMES[midi % 12]}{midi // 12 - 2}"


# --- one track ---

def dark(x, rate):
    """Too little above 600 Hz to place a note start to the millisecond."""
    upper = sosfiltfilt(butter(2, 600, "highpass", fs=rate, output="sos"), x)
    return bool(db(np.mean(upper ** 2)) - db(np.mean(x ** 2)) < LIMITS["dark_db"])


def onsets(x, rate, gap=0.07):
    return find_starts(x, rate, gap)[0]


def find_starts(x, rate, gap=0.07):
    """Start of every note or hit in seconds, and whether it is unclear: another attack follows within 95 ms, or the
    lows do not go with it.

    A ringing string gives one pulse per period, each weaker than the last. So a start is where a pulse beats every pulse
    of the 30 ms before it; comparing with the moment before would make a new note of every pulse. Finger noise beats them
    too, but brings no lows with it.
    """
    down = max(1, rate // 12000)
    y, r = resample_poly(x, 1, down), rate / down
    if np.abs(y).max() < 1e-5:
        return np.array([]), np.array([], bool)
    upper = sosfiltfilt(butter(2, 200 if dark(x, rate) else 600, "highpass", fs=r, output="sos"), y)
    short, back, body = int(r * 0.003), int(r * 0.03), int(r * 0.04)
    power, whole = np.r_[0, np.cumsum(upper ** 2)], np.r_[0, np.cumsum(y ** 2)]
    lows = np.r_[0, np.cumsum(sosfiltfilt(butter(2, 400, fs=r, output="sos"), y) ** 2)]
    pulse = (power[short:] - power[:-short]) / short
    before = np.r_[np.zeros(short), maximum_filter1d(pulse, back, origin=(back - 1) // 2)[:-short]]
    recent = maximum_filter1d(np.abs(y), short, origin=(short - 1) // 2)  # loudest of the last 3 ms, all of the sound
    fresh = np.flatnonzero(pulse > 1.3 * (before + 1e-4 * np.percentile(pulse, 99.5)))
    typical = np.percentile(lows[body::body] - lows[:-body:body], 90)  # the lows of this take's notes
    found, k, last = [], 0, None
    while k < len(fresh):
        a = fresh[k]
        head, old = np.abs(upper[a: a + 2 * short]), np.abs(upper[max(0, a - back): a]).max(initial=0)
        at = a + int(np.argmax(head > max(0.15 * head.max(), old)))
        silent = np.flatnonzero(recent[max(short, at - back): at] < 0.05 * np.abs(y[at: at + back]).max())
        if len(silent):  # the old note had stopped: this one starts where the silence ends, if the top jumps there too
            end = max(short, at - back) + int(silent[-1]) + 1
            top = np.median(np.abs(upper[end - short: end])), np.median(np.abs(upper[end: end + short]))
            at = end if top[1] > 6 * top[0] else at  # else it is only a flat spot in a ringing wave
        stop, prior = min(at + body, len(y)), max(0, at - body)
        rise = (whole[stop] - whole[at]) / (whole[at] - whole[prior] + 1e-12)
        low, had = lows[stop] - lows[at], lows[at] - lows[prior]
        grows, loud = low / (had + 1e-12), pulse[at: at + 2 * short].max()
        if rise > 0.1 and low > 0.003 * typical:
            if not found or at / r - found[-1] > gap:
                found.append(at / r)
                last = grows, loud
            elif grows > 2 * last[0] and loud > 2 * last[1]:
                found[-1], last = at / r, (grows, loud)  # the last one was noise over a ringing note: this is the pluck
        k = np.searchsorted(fresh, a + int(r * 0.02))
    unclear = []
    for t, following in zip(found, found[1:] + [np.inf]):
        a, b, c, d = (min(int((t + s) * r), len(y)) for s in (0, 0.02, 0.04, 0.07))
        # a note of its own may follow this soon in fast 16ths, but only after something that was a note itself
        noted = following < t + 0.095 and lows[c] - lows[a] > max(0.1 * typical, 1.2 * (lows[a] - lows[max(0, a - body)]))
        d = min(d, int(following * r) - 1) if noted else d
        end = following - 0.01 if noted else t + 0.095
        again = np.searchsorted(fresh, int(end * r)) > np.searchsorted(fresh, b)
        ratio = (lows[d] - lows[c]) / (d - c + 1) / ((lows[b] - lows[a]) / (b - a + 1) + 1e-12)
        unclear.append(bool(again or not 0.05 < ratio < 4))  # the lows die or only come later: noise beside a note
    return np.array(found), np.array(unclear, bool)


def pitch(x, rate):
    """Fundamental in Hz between 28 and 400, or None. Normalised autocorrelation with interpolation."""
    down = max(1, rate // 6000)
    y, r = resample_poly(x, 1, down), rate / down
    y = sosfiltfilt(butter(4, 900, fs=r, output="sos"), y - y.mean())
    low, high = int(r / 400), int(r / 28)
    n = len(y) - high - 2
    if n < r * 0.04:
        return None
    lags = np.arange(low, high + 2)
    score = np.array([2 * np.dot(y[:n], y[k:k + n]) / (np.dot(y[:n], y[:n]) + np.dot(y[k:k + n], y[k:k + n]) + 1e-20)
                      for k in lags])
    tops = [i for i in range(1, len(score) - 1) if score[i] >= score[i - 1] and score[i] > score[i + 1]]
    if not tops or max(score[i] for i in tops) < 0.8:
        return None
    best = max(score[i] for i in tops)
    i = next(i for i in tops if score[i] > best - 0.03)  # the first good one, not an octave below
    a, b, c = score[i - 1: i + 2]
    return r / (lags[i] + (a - c) / (2 * (a - 2 * b + c) or 1e-9))


def clipped(x, rate):
    """Times of flattened peaks: four or more equal samples at the top, wherever the top is."""
    top = np.abs(x).max()
    flat = (np.abs(x) > 0.98 * top) & (np.abs(np.diff(x, prepend=0)) < 1e-6 * top)
    runs = np.flatnonzero(np.convolve(flat, np.ones(3), "valid") == 3) / rate
    return [float(t) for i, t in enumerate(runs) if i == 0 or t - runs[i - 1] > 0.05]


def hum(x, rate):
    """(judged, the mains frequency with its level, or None). Judged where the bass is silent or nothing changes for 0.4 s."""
    n = int(rate * 0.1)
    rms = db((x[: len(x) // n * n].reshape(-1, n) ** 2).mean(axis=1))
    if len(rms) < 4:
        return False, None
    silent = rms < np.percentile(rms, 95) - 30
    gap = silent.copy()
    for i in range(len(rms) - 3):  # loud hum fills the gaps, but unlike a note it does not fade
        if np.ptp(rms[i: i + 4]) < 0.5 and rms[i: i + 4].max() < rms.min() + 1:
            gap[i: i + 4] = True
    quiet = np.flatnonzero(gap)
    run = max(np.split(quiet, np.flatnonzero(np.diff(quiet) > 1) + 1), key=len)
    if len(run) < 4:
        return False, None
    part = x[run[0] * n + n // 2: (run[-1] + 1) * n - n // 2]
    f, p = welch(part, rate, nperseg=min(len(part), int(rate * 0.5)), nfft=rate)
    best = None
    top = np.argmax(np.abs(np.fft.rfft(part * np.hanning(len(part)), 20 * rate))[: 20 * 200]) / 20
    if not silent[run].all() and min(abs(top - m) for m in (50, 60, 100, 120, 150, 180)) > 0.4:
        return False, None  # steady, but a held note: no note lies this close to the mains
    for mains in (50, 60):
        lines = (mains, 2 * mains, 3 * mains)
        height = max(db(p[m - 2: m + 3].max()) - db(np.median(p[max(5, m - 25): m + 26])) for m in lines)
        level = db(sum(p[m - 2: m + 3].sum() for m in lines))
        if height > LIMITS["hum_db"] and (best is None or level > best[1]):
            best = (mains, float(level))
    return True, best and {"hz": best[0], "level_db": round(best[1], 1)}


def loudest(x, rate, a, b):
    """dB of the loudest 60 ms between a and b, so that the silence after a short note does not count."""
    power = np.r_[0, np.cumsum(x[int(a * rate): int(b * rate)] ** 2)]
    size = min(int(0.06 * rate), len(power) - 1)
    return float(db((power[size:] - power[:-size]).max() / size))


def named(places, count=8):
    return ", ".join(places[:count]) + (f" and {len(places) - count} more" if len(places) > count else "")


def notes_of(x, rate, starts):
    ends = np.r_[starts[1:], len(x) / rate]
    low = band(x, rate, 35, 200)
    notes = []
    for a, b in zip(starts, ends):
        b = min(b, a + 0.6)
        body = x[int((a + 0.02) * rate): int((b - 0.01) * rate)]
        first = a + 0.03 if b - a > 0.1 else a  # past the tail of the note before
        f = pitch(body, rate) if len(body) > rate * 0.08 else None
        size = max(0.4 * (b - a - 0.03), 0.09)  # a slide, a hammer-on or a second note: its two ends differ, and the whole is neither
        parts = [pitch(x[int(p * rate): int((p + size) * rate)], rate) for p in (a + 0.02, b - 0.01 - size)] if f else []
        moves = any(p and LIMITS["moves_cents"] < abs(1200 * np.log2(p / f)) < 700 for p in parts)  # further is a misread octave
        notes.append({"time_s": float(a), "hz": f, "moves": moves, "level_db": loudest(x, rate, first, min(b, a + 0.25)),
                      "low_db": loudest(low, rate, first, min(b, a + 0.25))})
    return notes


def reference(starts, hits, bpm, start):
    """Offset of every note in ms from the kick beside it, else from the 16th grid (moved by the kick's own offset)."""
    step = 15 / bpm if bpm else None
    reach = min(0.09, 0.48 * step) if step else 0.09

    def off_grid(t):
        return (t - start + step / 2) % step - step / 2

    shift = float(np.median([off_grid(h) for h in hits])) if step and len(hits) else 0.0
    out = []
    for t in starts:
        near = hits[np.argmin(np.abs(hits - t))] if len(hits) else None
        if near is not None and abs(t - near) <= reach:
            out.append((1000 * (t - near), "kick"))
        elif step:
            out.append((1000 * off_grid(t - shift), "grid"))
        else:
            out.append((None, None))
    return out


def spread(values):
    return 1.4826 * float(np.median(np.abs(np.array(values) - np.median(values)))) if len(values) else 0.0


def over_neighbours(levels, reach=16):
    """dB of each note over the notes before it or after it, whichever is nearer: a quieter section is not a fault.
    And how much the player varies: the spread around the notes on both sides."""
    def usual(part):  # the median of the notes that are not ghosts, also where every second one is
        return np.median([v for v in part if v > np.percentile(part, 80) - LIMITS["ghost_db"]])

    out, around = [], []
    for i, level in enumerate(levels):
        sides = [part for part in (levels[max(0, i - reach): i], levels[i + 1: i + 1 + reach]) if len(part) >= reach // 2]
        out.append(float(min((level - usual(part) for part in sides or [levels]), key=abs)))
        around.append(level - usual(levels[max(0, i - reach): i + 1 + reach]))
    return out, spread([v for v in around if v >= -LIMITS["ghost_db"]])


def once(edits, bpm):
    """A looped region repeats its faults: the same edit whole bars later is counted on the first one."""
    if not bpm:
        return edits
    bar, kept = 240 / bpm, []
    for e in sorted(edits, key=lambda e: e["time_s"]):
        for k in kept:
            away = (e["time_s"] - k["time_s"]) / bar
            if e["kind"] == k["kind"] != "clipping" and e["why"] == k["why"] and round(away) >= 1 \
                    and abs(away - round(away)) * bar < 0.005 and abs(e["amount"] - k["amount"]) <= 0.5:
                k["repeats"] = k.get("repeats", 0) + 1
                break
        else:
            kept.append(e)
    return kept


def take(x, rate, hits, bpm, start, sure=True):
    starts, unclear = find_starts(x, rate)
    sure = sure and not dark(x, rate)
    notes = notes_of(x, rate, starts)
    edits = []

    def edit(kind, t, amount, unit, why):
        edits.append({"kind": kind, "time_s": round(t, 3), "where": place(t, bpm, start), "amount": round(amount, 1),
                      "unit": unit, "why": why, "by": "hand"})

    # tuning
    cents = [None if n["hz"] is None else 100 * ((12 * np.log2(n["hz"] / 440)) % 1) for n in notes]
    cents = [c if c is None or c <= 50 else c - 100 for c in cents]
    known = [c for c in cents if c is not None]
    tuning = float(np.median(known)) if known else None
    limit, moving, same = max(LIMITS["tuning_cents"], 3 * spread(known)), [], {}
    for n, c in zip(notes, cents):
        if c is not None:
            n["note"] = note_name(n["hz"] / 2 ** (c / 1200))
            same.setdefault(n["note"], []).append(c)
    # a note that is off every time is the string, the fret or the hand: said once, and the others judged against that
    usual = {name: float(np.median(group)) for name, group in same.items() if len(group) >= 8}
    usual = {name: v for name, v in usual.items() if abs(v - tuning) >= LIMITS["tuning_cents"]}
    off_notes = [{"note": name, "cents": round(v - tuning, 1), "times": len(same[name])} for name, v in usual.items()]
    for n, c in zip(notes, cents):
        if c is None or abs(c - usual.get(n["note"], tuning)) < limit:
            continue
        if n["moves"]:
            moving.append(place(n["time_s"], bpm, start) or f"{n['time_s']:.2f} s")
        else:
            edit("tuning", n["time_s"], c - usual.get(n["note"], tuning), "cents", f"{n['note']}, against "
                 + (f"the other {n['note']}" if n["note"] in usual else "the rest of the take"))

    # timing
    offsets = reference(starts, hits, bpm, start)
    known = [o for o, _ in offsets if o is not None]
    feel, hidden = {"median_ms": None, "spread_ms": None}, []
    if len(known) >= 4:
        middle = float(np.median(known))
        feel = {"median_ms": round(middle, 1), "spread_ms": round(spread(known), 1)}
        limit = max(LIMITS["timing_ms"], 3 * spread(known))
        for i, (t, (o, by)) in enumerate(zip(starts, offsets)):
            if not sure or unclear[i] or o is None or abs(o - middle) < limit:
                continue
            # the start of a note is hidden while a louder one rings: it can only read late, by up to a period
            tail = float(db(np.mean(x[int(max(0, t - 0.03) * rate): int((t - 0.002) * rate)] ** 2)))
            if i and 0 < o - middle < 20 and tail > notes[i]["level_db"] - 3 \
                    and notes[i - 1]["level_db"] > notes[i]["level_db"] + 3:
                hidden.append(place(t, bpm, start) or f"{t:.2f} s")
            else:
                edit("timing", t, o - middle, "ms", f"{'late' if o > middle else 'early'} against the player's own feel, "
                                                    f"measured from the {by}")

    # one pitch that booms every time, then single notes
    boom, by_pitch = [], {}
    for n in notes:
        if "note" in n:
            by_pitch.setdefault(n["note"], []).append(n)
    for name, group in by_pitch.items():
        others = [n["low_db"] for other, g in by_pitch.items() if other != name for n in g]
        if len(group) >= 2 and len(others) >= 4:
            over = np.array([n["low_db"] for n in group]) - np.median(others)
            if np.median(over) >= LIMITS["boom_db"] and np.percentile(over, 25) >= LIMITS["boom_db"] / 2:
                boom.append({"note": name, "hz": round(float(np.median([n["hz"] for n in group])), 1),
                             "over_db": round(float(np.median(over)), 1), "times": len(group)})
    booming = {b["note"] for b in boom}
    judged_notes = [(n, vague) for n, vague in zip(notes, unclear) if n.get("note") not in booming]
    over, varies = over_neighbours([n["level_db"] for n, _ in judged_notes])
    limit = max(LIMITS["level_db"], 3 * varies)
    ghosts = []
    for (n, vague), v in zip(judged_notes, over):
        if v < -LIMITS["ghost_db"]:
            ghosts.append(place(n["time_s"], bpm, start) or f"{n['time_s']:.2f} s")
        elif sure and not vague and abs(v) >= limit:
            edit("level", n["time_s"], v, "dB", "against the notes around it")

    flat = clipped(x, rate)
    for t in flat[:50]:
        edit("clipping", t, 0, "", "flattened peak: turning it down does not repair it")
    f, p = welch(x, rate, nperseg=min(len(x), 16384))
    part = {(lo, hi): float(db(p[(f >= lo) & (f < hi)].sum() * (f[1] - f[0])))
            for lo, hi in ((20, 40), (40, 200), (200, 350), (350, 700), (700, 2000), (2000, 8000), (200, 2000))}
    harmonics = part[(200, 2000)] - part[(40, 200)]
    judged, mains = hum(x, rate)
    pitched = sum(n["hz"] is not None for n in notes)
    doubtful = sure and unclear.mean() > LIMITS["unclear_share"]
    if doubtful:
        edits = [e for e in edits if e["kind"] == "clipping"]
    warnings = [text for wrong, text in (
        (doubtful, f"{unclear.sum()} of {len(notes)} starts are unclear: the note count is not to be trusted, no level, tuning or timing "
                   "edits are listed. Usual with effects printed on the bass"),
        (not sure, "too little top to place notes: the count is rough, timing and single-note levels were not judged"),
        (pitched < 0.8 * len(notes), f"tuning was judged on only {pitched} of {len(notes)} notes: the others are too short or unclear"),
        (sure and unclear.any(), f"{unclear.sum()} starts are unclear (finger noise, a double attack or very fast notes), so their timing "
                                 f"and level are not judged: {named([place(t, bpm, start) or f'{t:.2f} s' for t in starts[unclear]])}"),
        (moving, f"{len(moving)} notes move in pitch (a slide, a hammer-on, or two notes heard as one), so their tuning is not "
                 f"judged: {named(moving)}"),
        (hidden, f"start hidden by the ringing note before it, so a small lateness is not judged: {named(hidden)}"),
        (ghosts, f"{len(ghosts)} notes are far quieter than the rest, ghost notes or dropped ones: {named(ghosts)}"),
        (not judged, "hum was not judged: no gap of 0.4 s to listen in"),
        (abs(feel["median_ms"] or 0) > LIMITS["together_ms"], "the steady offset is large: check that both files start at the same "
                                                              "time and that bpm and start are right, before calling it feel"),
    ) if wrong]
    return {"warnings": warnings, "notes": len(notes), "with_pitch": pitched, "ghost_notes": len(ghosts),
            "peak_dbfs": round(float(db(np.abs(x).max() ** 2)), 1), "tuning_cents": None if tuning is None else round(tuning, 1),
            "off_notes": off_notes,
            "starts_sure": sure, "feel": feel, "timed": {by: sum(b == by for _, b in offsets) for by in ("kick", "grid")},
            "hum": mains, "booming": boom, "clipped_spots": len(flat),
            "bands_against_40_200_db": {f"{lo}-{hi}": round(v - part[(40, 200)], 1) for (lo, hi), v in part.items()
                                        if (lo, hi) not in ((40, 200), (200, 2000))},
            "harmonics_db": round(harmonics, 1), "dull": bool(harmonics < LIMITS["dull_db"]),
            "edits": sorted(once(edits, bpm), key=lambda e: e["time_s"])}


def place(t, bpm, start):
    if not bpm:
        return None
    bar, step = divmod(round((t - start) * bpm / 15), 16)  # the nearest 16th: an early note belongs to the next one
    return f"{f'bar {bar + 1}' if bar >= 0 else 'pickup'} beat {step // 4 + 1}.{step % 4 + 1}"


# --- the pair ---

def strongest(x, rate):
    """Centre of the strongest third of an octave between 30 and 200 Hz."""
    f, p = welch(x, rate, nperseg=min(len(x), rate // 2), nfft=2 * rate)
    centres = 30 * 2 ** np.arange(0, np.log2(200 / 30), 1 / 12)
    power = [p[(f >= c * 2 ** (-1 / 6)) & (f < c * 2 ** (1 / 6))].sum() for c in centres]
    return float(centres[int(np.argmax(power))])


def pair(bass, kick, rate, hits):
    n = min(len(bass), len(kick))
    hits = np.array([h for h in hits if (h + 0.5) * rate < n])
    if len(hits) < 4:
        return {"hits": len(hits), "note": "too few kick hits to compare"}
    low_b, low_k = band(bass[:n], rate, 40, 120), band(kick[:n], rate, 40, 120)
    window = [slice(int(h * rate), int((h + 0.12) * rate)) for h in hits]
    pb = np.array([np.mean(low_b[w] ** 2) for w in window])
    pk = np.array([np.mean(low_k[w] ** 2) for w in window])
    both = np.abs(db(pb) - db(pk)) < 12
    out = {"hits": len(hits), "hits_with_bass": int((db(pb) > db(pk) - 20).sum())}

    # how long the kick rings: 10 ms steps until 20 dB under its own top
    size = int(rate * 0.01)
    gaps = np.diff(np.r_[hits, n / rate])
    ring = []
    for h, gap in zip(hits, gaps):
        part = kick[int(h * rate): int((h + min(gap, 1.0) - 0.01) * rate)]
        steps = db((part[: len(part) // size * size].reshape(-1, size) ** 2).mean(axis=1))
        under = np.flatnonzero(steps[int(np.argmax(steps)):] < steps.max() - 20)
        ring.append(10.0 * (under[0] + int(np.argmax(steps))) if len(under) else 1000 * min(gap, 1.0))
    bass_hz, kick_hz = strongest(bass, rate), strongest(np.concatenate([kick[int(h * rate): int((h + 0.3) * rate)] for h in hits]), rate)
    gap = abs(np.log2(bass_hz / kick_hz))
    out |= {"bass_strongest_hz": round(bass_hz), "kick_strongest_hz": round(kick_hz),
            "lowest": "kick" if kick_hz < bass_hz else "bass", "same_band": bool(gap < LIMITS["same_band_octaves"]),
            "kick_rings_ms": round(float(np.median(ring))), "kick_long": bool(np.median(ring) > LIMITS["kick_long_ms"]),
            "bass_over_kick_at_hits_db": round(float(np.median(db(pb) - db(pk))), 1)}
    out["kick_covered"] = bool(out["bass_over_kick_at_hits_db"] > LIMITS["kick_covered_db"])

    # lows of the sum against both powers; and what the other polarity would give
    out["cancel"] = {"median_db": None, "flipped_db": None, "agree": None, "flag": False}
    if both.sum() >= 4:
        cross = np.array([np.mean(low_b[w] * low_k[w]) for w in window])[both]
        total = (pb + pk)[both]
        change, flipped = db((total + 2 * cross) / total), db((total - 2 * cross) / total)
        agree = float(np.mean(change <= LIMITS["cancel_db"]))
        out["cancel"] = {"median_db": round(float(np.median(change)), 1), "flipped_db": round(float(np.median(flipped)), 1),
                         "agree": round(agree, 2),
                         "flag": bool(np.median(change) <= LIMITS["cancel_db"] and agree >= LIMITS["agree"])}
    return out


def check(bass_path, kick_path=None, bpm=None, start=0.0):
    rate, bass = load(bass_path)
    kick, hits = None, np.array([])
    if kick_path:
        kick_rate, kick = load(kick_path)
        if kick_rate != rate:
            raise SystemExit(f"the files have different sample rates: {rate} and {kick_rate}")
        hits = onsets(kick, rate, gap=0.09)
    if len(bass) < rate or (kick is not None and len(kick) < rate):
        raise SystemExit("a file is shorter than one second")
    if np.abs(bass).max() < 1e-4:
        raise SystemExit("the bass file is silent")
    report = take(bass, rate, hits, bpm, start, sure=kick is None or not dark(kick, rate))
    out = {"bass_file": Path(bass_path).name, "bpm": bpm, "bar_1_at_s": start, "take": report}
    if kick is not None:
        out |= {"kick_file": Path(kick_path).name, "kick": pair(bass, kick, rate, hits)}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bass")
    parser.add_argument("--kick")
    parser.add_argument("--bpm", type=float)
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--json")
    args = parser.parse_args()
    if args.bpm is not None and args.bpm <= 0:
        raise SystemExit("bpm must be above 0")
    if args.json and Path(args.json).exists():
        raise SystemExit(f"already there, not replaced: {args.json}")
    text = json.dumps(check(args.bass, args.kick, args.bpm, args.start), indent=1)
    if args.json:
        with Path(args.json).open("x") as handle:
            handle.write(text)
    print(text)


if __name__ == "__main__":
    main()
