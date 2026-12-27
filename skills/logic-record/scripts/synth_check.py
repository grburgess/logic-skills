#!/usr/bin/env python3
"""Check a recorded mono synth against the MIDI that played it. Reads only.

  synth_check.py AUDIO.wav --midi PART.mid [--start 0] [--json OUT.json]
  synth_check.py AUDIO.wav                                  only the file: channels, level, noise, hum

Both must start at bar 1. --start is where bar 1 lies in the audio, in seconds. Tempo and metre come from the MIDI file.

input: is something there, on which side, twice? A square wave has flat tops: only flat tops at full scale are clipping.
delay: audio against MIDI. Positive: the audio is late. Only notes that stand clear of the one before are used; the rest are counted.
tuning: each note against its MIDI note, split in an offset, a drift over the take, and a tracking error per octave.
Drift is the change from the first note to the last. Vibrato and loose notes make it uncertain; then a warning says so.

It lists what stands out. A drifting or loose synth can be what the user wants. The limits below were set on made-up audio.
"""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from scipy.fft import irfft, next_fast_len, rfft
from scipy.ndimage import maximum_filter1d
from scipy.signal import resample_poly

from bass_check import db, hum, note_name

LIMITS = {
    "silent_dbfs": -60,      # peak below this: nothing recorded
    "low_peak_dbfs": -30,    # quieter than this: noise comes up with the gain
    "dead_side_db": 40,      # one side this much under the other
    "same_db": -35,          # left minus right, against the sum: both sides are one signal
    "delay_ms": 3,           # a steady delay smaller than this is left alone
    "late_note_ms": 12,      # one note away from the steady delay
    "search_ms": (-60, 200),  # where a note may start, around its MIDI note
    "drift_cents": 6,
    "tuning_cents": 8,       # steady offset worth a word
    "tracking_cents": 6,     # per octave
    "overtones_db": -35,     # purer than this: a copy cannot be seen in the spectrum
    "echo": 0.03,            # height of a fixed echo in the cepstrum, reached by three pitches out of four
    "echo_unsure": 0.012,
    "echo_pitches": 8,       # with fewer different notes a pulse wave can look like a copy: then
    "echo_strong": 0.2,      # only this much is sure
    "noise_db": -40,         # noise in the gaps against the loudest notes
}


# --- reading ---

def load(path):
    """(rate, samples by channel)"""
    if not Path(path).is_file():
        raise SystemExit(f"no such file: {path}")
    rate, channels = map(int, subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate,channels", "-of",
         "csv=p=0", path], capture_output=True, text=True, check=True).stdout.strip().split(","))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, channels).astype(float).T
    if x.shape[1] < rate:
        raise SystemExit("the audio is shorter than one second")
    return rate, x


def read_midi(path):
    """Notes as (start beat, end beat, pitch, velocity), a beats-to-seconds function, and beats per bar."""
    data = Path(path).read_bytes()
    if data[:4] != b"MThd":
        raise SystemExit(f"not a MIDI file: {path}")
    count, division = int.from_bytes(data[10:12], "big"), int.from_bytes(data[12:14], "big")
    if division & 0x8000:
        raise SystemExit("this MIDI file counts in SMPTE time, not in beats")
    at, notes, tempos, metre = 8 + int.from_bytes(data[4:8], "big"), [], [(0.0, 500000)], 4.0

    for _ in range(count):
        end, i = at + 8 + int.from_bytes(data[at + 4: at + 8], "big"), at + 8
        tick, status, held = 0, 0, {}

        def number():
            nonlocal i
            value = 0
            while True:
                byte = data[i]
                i += 1
                value = value << 7 | byte & 0x7F
                if byte < 0x80:
                    return value

        while i < end:
            tick += number()
            if data[i] >= 0x80:
                status = data[i]
                i += 1
            if status == 0xFF:
                kind = data[i]
                i += 1
                size = number()
                body = data[i: i + size]
                i += size
                if kind == 0x51:
                    tempos.append((tick / division, int.from_bytes(body, "big")))
                elif kind == 0x58 and tick == 0:
                    metre = body[0] * 4 / 2 ** body[1]
            elif status in (0xF0, 0xF7):
                i += number()
            else:
                a = data[i]
                b = 0 if status & 0xF0 in (0xC0, 0xD0) else data[i + 1]
                i += 1 if status & 0xF0 in (0xC0, 0xD0) else 2
                if status & 0xF0 == 0x90 and b:
                    held.setdefault(a, []).append((tick / division, b))
                elif status & 0xF0 in (0x80, 0x90) and held.get(a):
                    start, velocity = held[a].pop(0)
                    notes.append((start, tick / division, a, velocity))
        at = end
    if not notes:
        raise SystemExit("the MIDI file has no notes")
    changes = sorted(dict(tempos).items())  # of two tempos on one beat, the one read last

    def seconds(beat):
        total = 0.0
        for (a, tempo), (b, _) in zip(changes, changes[1:] + [(np.inf, 0)]):
            if beat <= a:
                break
            total += (min(beat, b) - a) * tempo / 1e6
        return total

    return sorted(notes), seconds, metre


# --- the file ---

def check_input(x, rate):
    peaks = np.abs(x).max(axis=1)
    level = db(np.mean(x ** 2, axis=1))
    out = {"channels": len(x), "peak_dbfs": round(float(db(peaks.max() ** 2)), 1), "problems": []}
    if out["peak_dbfs"] < LIMITS["silent_dbfs"]:
        out["problems"].append("silent: nothing was recorded. Check input, cable, synth volume and the armed track")
        return out, x[0]
    mono = x[int(np.argmax(level))]
    if len(x) == 2:
        if abs(level[0] - level[1]) > LIMITS["dead_side_db"]:
            out["problems"].append(f"stereo file with a dead {'right' if level[0] > level[1] else 'left'} side: "
                                   "it plays from one side only. Use a mono track, or keep the live side as mono")
        elif db(np.mean((x[0] - x[1]) ** 2)) - level.max() < LIMITS["same_db"]:
            out["problems"].append("stereo file with the same signal on both sides: a mono track is enough")
        else:
            out["problems"].append("true stereo file: the user's synths are mono. Were two inputs recorded?")
    if out["peak_dbfs"] < LIMITS["low_peak_dbfs"]:
        out["problems"].append("very low level: turn up the synth's own volume first, then the input gain")
    flat = np.convolve(np.abs(mono) > 0.998, np.ones(3), "valid") == 3
    out["clipped_samples"] = int(flat.sum())
    if flat.any():
        out["problems"].append("clipping at full scale: turning it down does not repair it, record again with less gain")
    return out, mono


def echo(x, rate, spans):
    """Lag in ms and height of a copy of the signal inside itself. spans: (from, to, MIDI pitch as it sounds).

    A note looks like a copy of itself at every multiple of its period, so each lag is judged only by notes
    it does not belong to. Notes of one chord share a common period; without this they look like an echo.
    A real copy shows at every pitch, so the height is the lower quartile over the pitches.
    """
    down = max(1, rate // 16000)
    y, r = resample_poly(x, 1, down), rate / down
    size, by_pitch, rich = int(0.25 * r), {}, [-np.inf]
    lags = np.arange(int(0.002 * r), int(0.06 * r))
    for a, b, pitch in spans:
        part = y[int(a * r): int(a * r) + size]
        if len(part) == size and b - a > 0.1 and np.abs(part).max() > 0:
            power = np.abs(np.fft.rfft(part * np.hanning(size), 2 * size)) ** 2
            main = int(np.argmax(power))
            rich.append(db(np.sum(power[int(1.5 * main):]) / power.sum()))
            by_pitch.setdefault(pitch, []).append(np.fft.irfft(np.log(power + 1e-7 * power.max()))[lags])
    if np.median(rich) < LIMITS["overtones_db"]:
        return None
    rows = []
    for pitch, found in by_pitch.items():
        period = r / (440 * 2 ** ((pitch - 69) / 12))
        off = np.abs(lags / period - np.round(lags / period)) * period
        rows.append(np.where(off > np.minimum(2 + 0.01 * lags, 0.25 * period), np.median(found, axis=0), np.nan))
    if len(rows) < 3:
        return None
    rows = np.array(rows)
    judged = np.isfinite(rows).sum(axis=0) >= 3
    if not judged.any():
        return None
    middle = np.full(len(lags), -1.0)
    middle[judged] = np.nanpercentile(rows[:, judged], 25, axis=0)
    i = int(np.argmax(middle))
    return {"lag_ms": round(float(1000 * lags[i] / r), 1), "height": round(float(middle[i]), 3), "pitches": len(rows)}


# --- the notes ---

def start_of(x, rate, when, room_before, room, loud, noise):
    """((seconds from `when` to the start of the sound, attack in ms, what sounded before against this note), None),
    or (None, why it cannot be told). loud, noise: peaks of the take and of its quietest moments.

    A dying note never gets louder than it was in the last 25 ms. A new note does, by a lot.
    """
    before, after = LIMITS["search_ms"]
    look = int(0.025 * rate)
    a = max(0, int((when - min(-before / 1000, room_before / 2)) * rate))
    b = min(len(x), int((when + min(after / 1000, room)) * rate))
    if b - a < 0.03 * rate:
        return None, "too short"
    near = np.abs(x[max(0, a - look): b])
    near = np.pad(near, (look - (a - max(0, a - look)), 0), constant_values=noise)  # before the file starts
    top = near[look:].max()
    if top < max(0.003 * loud, 2 * noise):
        return None, "missing"
    recent = maximum_filter1d(near, look, origin=(look - 1) // 2)[look - 1: -1]  # the loudest of the 25 ms before
    now, ms = near[look:], int(0.001 * rate)
    soon = maximum_filter1d(now, ms, origin=-(ms // 2))    # and of the next one
    ahead = maximum_filter1d(now, 2 * look, origin=-look)  # and of the next 50
    new = np.flatnonzero((soon > 2.5 * recent) & (soon > 0.01 * top) & (ahead > 4 * recent) & (ahead > 0.3 * top))
    if not len(new):
        rest = now[-len(now) // 3:].max()
        return None, "missing" if rest < max(0.003 * loud, 2 * noise) else "the note before still sounds"
    first = new[0] + int(np.argmax(now[new[0]: new[0] + ms] > max(1.5 * recent[new[0]], 0.01 * top)))
    attack = 1000 * np.argmax(np.maximum.accumulate(now[first:]) >= 0.9 * top) / rate
    return ((a + first) / rate - when, float(attack), float(recent[new[0]] / top)), None


def pitch_near(x, rate, expected):
    """Hz close to `expected` (within 70 cents), or None. Coarse from one period, then sharpened over many."""
    n = len(x)
    size, window = next_fast_len(2 * n, real=True), np.hanning(n)
    norm = irfft(np.abs(rfft(window, size)) ** 2, size)[:n]
    auto = irfft(np.abs(rfft(x * window, size)) ** 2, size)[:n] / np.maximum(norm, 1e-3 * norm[0])
    auto /= auto[0] + 1e-20
    best, width = expected, 2 ** (70 / 1200)
    times = 1
    while True:
        lag = times * rate / best
        a, b = int(lag - lag * (width - 1)), int(np.ceil(lag + lag * (width - 1))) + 1
        if b + 1 >= n * 0.6:
            break
        i = a + int(np.argmax(auto[a: b + 1]))
        if auto[i] < 0.5 or i in (a, b) and times == 1:
            return None if times == 1 else best
        p, q, s = auto[i - 1: i + 2]
        best = rate * times / (i + (p - s) / (2 * (p - 2 * q + s) or 1e-12))
        width = 1 + 0.25 / (2 * times)  # stay within the same period as the multiple grows
        times *= 2
    return best if times > 1 else None


def cents_of(x, rate, notes, shift):
    """For every note the cents of its frames against MIDI pitch + shift, or None. The first third may be a glide."""
    out = []
    for n in notes:
        b = n["to"] - 0.01
        expected = 440 * 2 ** ((n["pitch"] + shift - 69) / 12)
        size = max(0.06, 4 / expected)
        a = max(n["from"] + 0.03, min(n["from"] + (n["to"] - n["from"]) / 3, b - 1.01 * size))
        starts = np.arange(a, b - size, max(size / 2, (b - a - size) / 12))
        found = [pitch_near(x[int(t * rate): int((t + size) * rate)], rate, expected) for t in starts if t >= 0 and (t + size) * rate <= len(x)]
        out.append([1200 * np.log2(f / expected) for f in found if f] or None)
    return out


def transposition(x, rate, notes):
    """Semitones between MIDI and sound: the octave switch, or an oscillator set to a fifth or fourth.

    From high to low: a sound also repeats at twice its period, so a lower guess fits it too.
    """
    sample = notes[:: max(1, len(notes) // 12)]
    best, most = 0, 0.0
    for shift in (24, 12, 7, 5, 0, -5, -7, -12, -24):
        share = sum(c is not None for c in cents_of(x, rate, sample, shift)) / len(sample)
        if share > most + 0.2:
            best, most = shift, share
    return best


def growth(when, delays):
    """How much the delay (ms) changes from the first note to the last, and the error of that."""
    line = np.polyfit(when, delays, 1)
    for _ in range(3):
        rest = delays - np.polyval(line, when)
        scale = 1.4826 * np.median(np.abs(rest)) + 0.05
        keep = np.abs(rest) < 4 * scale
        line = np.polyfit(when[keep], delays[keep], 1)
    length = np.ptp(when)
    return line[0] * length, scale * length / (np.std(when[keep]) * np.sqrt(keep.sum()))


def misfit(peaks, loud, notes, found):
    """Why audio and MIDI do not belong together, or None. peaks: of every 50 ms; found: which notes gave their pitch."""
    sound = 0.05 * np.flatnonzero(peaks > 0.05 * loud)
    if sound[0] < notes[0]["t"] - 0.25:
        return "there is sound before the first MIDI note"
    if sound[0] > notes[0]["t"] + 0.25:
        return "the first MIDI note has no sound (if it was only skipped, record it again)"
    if sound[-1] < notes[-1]["t"] - 0.1:
        return "the last MIDI note has no sound"
    late = peaks[int((max(n["end"] for n in notes) + 0.3) / 0.05):]
    if len(late) and np.any((late > 0.1 * loud) & (late > 3 * np.minimum.accumulate(late))):  # a release only fades
        return "a new sound starts after the last MIDI note"
    heard = [f for n, f in zip(notes, found) if n["end"] - n["t"] > 0.12]
    if len(heard) >= 8 and np.mean(heard) < 0.5:
        return "most notes have another pitch than the MIDI"
    return None


def check_notes(x, rate, midi, seconds, metre, start):
    def place(beat):
        bar, step = divmod(round(beat * 4), round(metre * 4))
        return f"bar {bar + 1} beat {step // 4 + 1}.{step % 4 + 1}"

    notes = []
    for i, (a, b, pitch, velocity) in enumerate(midi):
        following = min([m[0] for m in midi[i + 1:] if m[0] > a], default=np.inf)
        t = seconds(a) + start
        notes.append({"t": t, "end": seconds(min(b, following)) + start, "pitch": pitch, "where": place(a),
                      "room": seconds(following) + start - t if following < np.inf else 1.0,
                      "room_before": t - notes[-1]["t"] if notes else 1.0})
    if notes[0]["t"] > len(x) / rate:
        raise SystemExit("the MIDI notes lie after the end of the audio: do both start at bar 1?")

    # delay
    size = int(0.05 * rate)
    peaks = np.abs(x[: len(x) // size * size]).reshape(-1, size).max(axis=1)
    loud = peaks.max()
    noise = min(float(np.percentile(peaks, 5)), 0.02 * loud)
    starts, reasons = [], {}
    for n in notes:
        got, why = start_of(x, rate, n["t"], n["room_before"], n["room"], loud, noise)
        n["delay"] = got[0] if got else None
        n["attack"], n["before"] = got[1:] if got else (None, None)
        if why:
            reasons.setdefault(why, []).append(n["where"])
        else:
            starts.append(n)
    used = [1000 * n["delay"] for n in starts]
    delay = {"used": len(used), "skipped": {k: len(v) for k, v in reasons.items()}, "median_ms": None}
    edits, warnings, fits = [], [], False
    missing = reasons.get("missing", [])
    slow = len(used) >= 4 and float(np.median([n["attack"] for n in starts])) > 30
    if slow:  # a slow start drowns in the tail before it: only notes out of silence count
        for n in [n for n in starts if n["before"] > 0.01]:
            reasons.setdefault("slow, in the tail of the one before", []).append(n["where"])
        starts = [n for n in starts if n["before"] <= 0.01]
        used = [1000 * n["delay"] for n in starts]
        delay |= {"used": len(used), "skipped": {k: len(v) for k, v in reasons.items()}}
    clean = sorted(starts, key=lambda n: n["before"])  # a tail hides the first ms of the next note
    clean = clean[: max(8, sum(n["before"] < 0.02 for n in starts))]
    buried = bool(clean) and clean[len(clean) // 2]["before"] > 0.03
    if len(used) >= 4 and not buried:
        middle = 1000 * float(np.median([n["delay"] for n in clean]))
        spread = 1.4826 * float(np.median(np.abs(np.array(used) - middle)))
        attack = float(np.median([n["attack"] for n in starts]))
        delay |= {"median_ms": round(middle, 1), "spread_ms": round(spread, 1), "attack_ms": round(attack, 1)}
        steady = float(np.mean(np.abs(np.array(used) - middle) < 25))
        fits = spread <= 15 and steady > 0.7
        grown, doubt = growth(np.array([n["t"] for n in starts]), np.array(used))
        grows = abs(grown) > max(5, (5 if len(used) >= 8 else 10) * doubt)
        if grows:
            warnings.append(f"the delay grows by {grown:.0f} ms over the take: another tempo or sample rate, not a delay. Do not shift the take")
        elif not fits:
            warnings.append("the delay jumps from note to note: do audio and MIDI both start at bar 1, and is this the right MIDI?")
        elif abs(middle) >= LIMITS["delay_ms"]:
            edits.append({"kind": "delay", "where": "whole take", "amount": round(-middle, 1), "unit": "ms",
                          "why": f"the audio is {abs(middle):.1f} ms {'late' if middle > 0 else 'early'} against the MIDI", "by": "hand"})
        if fits and not grows:
            for n in starts:
                away = 1000 * n["delay"] - middle
                if abs(away) >= max(LIMITS["late_note_ms"], 4 * spread) and n["before"] < 0.02:
                    edits.append({"kind": "timing", "where": n["where"], "amount": round(float(-away), 1), "unit": "ms",
                                  "why": f"{'late' if away > 0 else 'early'} against the rest of the take", "by": "hand"})
        if slow:
            warnings.append(f"slow attack ({attack:.0f} ms): the delay is good to about 5 ms, not 1")
    else:
        warnings.append("the delay was not measured: " + ("every note starts in the tail of the one before. " if buried else
                        f"only {len(used)} of {len(notes)} notes stand clear of the one before. ") +
                        "Record a short test: single notes with rests, fast attack")

    # tuning
    shift = delay["median_ms"] / 1000 if fits else 0
    for n in notes:
        n["from"], n["to"] = n["t"] + shift, n["end"] + shift
    transposed = transposition(x, rate, notes)
    cents = cents_of(x, rate, notes, transposed)
    edits += [{"kind": "missing", "where": n["where"], "amount": 0, "unit": "", "why": "a MIDI note with no sound: listen", "by": "record again"}
              for n, c in zip(notes, cents) if n["where"] in missing and not c]
    known = [(n, float(np.median(c)), float(np.ptp(c)) if len(c) > 2 else None) for n, c in zip(notes, cents) if c]
    tuning = {"used": len(known), "skipped": len(notes) - len(known), "transposed_semitones": transposed, "offset_cents": None}
    if len(known) >= 8:
        when = np.array([n["t"] for n, _, _ in known])
        octave = np.array([(n["pitch"] - 60) / 12 for n, _, _ in known])
        c = np.array([v for _, v, _ in known])
        length = max(np.ptp(when), 1e-9)
        columns = [np.ones(len(c)), (when - when.mean()) / length]
        if np.ptp(octave) > 0.4:
            columns.append(octave - octave.mean())
        if len(c) >= 20:  # warming up is fast first and slow later
            columns += [columns[1] ** 2, columns[1] ** 3]
        before = {id(b): a["pitch"] - b["pitch"] for a, b in zip(notes, notes[1:])}
        leap = np.array([before.get(id(n), 0) for n, _, _ in known], float)
        if np.ptp(leap) > 0:  # a glide leaves each note a little on the side it came from
            columns.append(leap)
        m, keep = np.stack(columns, 1), np.ones(len(c), bool)
        for _ in range(3):  # loose notes out
            fit = np.linalg.lstsq(m[keep], c[keep], rcond=None)[0]
            rest = c - m @ fit
            scale = 1.4826 * np.median(np.abs(rest[keep])) + 0.3
            keep = np.abs(rest) < 4 * scale
        change = m[np.argmax(when)] - m[np.argmin(when)]
        change[0] = 0
        if np.ptp(leap) > 0:
            change[-1] = 0
        if np.ptp(octave) > 0.4:
            change[2] = 0
        drift = float(change @ fit)
        error = scale * np.sqrt(change @ np.linalg.pinv(m[keep].T @ m[keep]) @ change)
        slide = fit[-1] / (scale * np.sqrt(np.linalg.pinv(m[keep].T @ m[keep])[-1, -1])) if np.ptp(leap) > 0 else 0
        glides = bool(slide > 3 and fit[-1] > 0.15)
        wobble = [w for _, _, w in known if w is not None]
        if wobble:  # vibrato in step with the notes looks like drift, and more notes do not help
            error = max(error, np.median(wobble) / 5)
        if glides:
            error = max(error, LIMITS["drift_cents"])  # a glide bends the pitch the way a drift does
        judged = error <= LIMITS["drift_cents"] / 3 or error <= LIMITS["drift_cents"] / 2 and abs(drift) > 3 * error
        tuning |= {"offset_cents": round(float(fit[0]), 1), "drift_cents": round(drift, 1) if judged else None,
                   "drift_error": round(float(error), 1), "drifts": bool(judged and abs(drift) >= max(LIMITS["drift_cents"], 3 * error)),
                   "spread_cents": round(float(scale), 1), "glides": glides,
                   "tracking_cents_per_octave": round(float(fit[2]), 1) if np.ptp(octave) > 0.4 else None,
                   "movement_in_notes_cents": round(float(np.median(wobble)), 1) if wobble else None}
        if not judged:
            warnings.append(f"drift was not judged: vibrato, detune or glide move the pitch too much (it could be {drift:.0f}, give or take {2 * error:.0f} cents)")
        if glides:
            warnings.append("the synth glides between notes: single notes were not checked for tuning")
        elif scale < 5:
            loose = [{"kind": "tuning", "where": n["where"], "amount": round(float(-r), 1), "unit": "cents",
                       "why": f"{note_name(440 * 2 ** ((n['pitch'] - 69) / 12))} against the rest of the take", "by": "hand"}
                      for (n, _, moves), r in zip(known, rest) if abs(r) > max(15, 5 * scale) and (moves is None or moves < 5)]
            if len(loose) > max(2, 0.05 * len(notes)):
                warnings.append(f"{len(loose)} notes read out of tune: more likely glide or modulation than loose notes, so none is listed")
            else:
                edits += loose
    else:
        warnings.append(f"the tuning was not judged: only {len(known)} of {len(notes)} notes gave a pitch")

    why = misfit(peaks, loud, notes, [bool(c) for c in cents])
    if why:
        warnings.insert(0, f"audio and MIDI do not fit: {why}. Do both start at bar 1, is it the right MIDI? Delay, edits and tuning mean nothing until then")
        edits = []

    # quiet ends
    level = np.abs(x).max()
    sound = np.flatnonzero(np.abs(x) > 0.01 * level)
    trim = {"first_note_s": round(notes[0]["t"] + shift, 3), "sound_ends_s": round(float(sound[-1] / rate), 3),
            "last_note_ends_s": round(max(n["end"] for n in notes) + shift, 3)}
    spans = [(n["from"], n["to"], n["pitch"] + transposed) for n in notes]
    return {"notes": len(notes), "delay": delay, "tuning": tuning, "trim": trim, "echo": echo(x, rate, spans)}, edits, warnings


def without_empty_bar(notes, seconds, metre):
    """Logic 13 puts one empty bar in front when several regions are exported as one MIDI file (live, 2026-12-27)."""
    if notes[0][0] < metre:
        raise SystemExit("--empty-bar: this MIDI file has notes in its first bar")
    return [(a - metre, b - metre, p, v) for a, b, p, v in notes], lambda beat: seconds(beat + metre) - seconds(metre), metre


def check(audio, midi=None, start=0.0, empty_bar=False):
    rate, x = load(audio)
    report, mono = check_input(x, rate)
    out = {"audio": Path(audio).name, "input": report, "warnings": [], "edits": []}
    if report["peak_dbfs"] < LIMITS["silent_dbfs"]:
        return out
    size = int(0.05 * rate)
    steps = db((mono[: len(mono) // size * size].reshape(-1, size) ** 2).mean(axis=1))
    noise = float(np.percentile(steps, 5) - np.percentile(steps, 95))
    judged, mains = hum(mono, rate)
    report |= {"noise_db": round(noise, 1), "hum": mains}
    if not judged:
        out["warnings"].append("noise and hum were not judged: no gap of 0.4 s to listen in")
    elif noise > LIMITS["noise_db"]:
        report["problems"].append(f"the gaps are only {-noise:.0f} dB under the notes: noise, or a sound that does not stop")
    if not midi:
        out["warnings"].append("without MIDI: delay, tuning and a doubled signal were not looked for")
    else:
        notes, edits, warnings = check_notes(mono, rate, *(without_empty_bar(*read_midi(midi)) if empty_bar else read_midi(midi)), start)
        out |= {"midi": Path(midi).name, "bar_1_at_s": start, **notes, "edits": edits}
        out["warnings"] += warnings
        copy = notes["echo"]
        if copy is None:
            out["warnings"].append("a doubled signal could not be looked for: fewer than 3 different long notes, or too pure a sound")
        elif LIMITS["echo_unsure"] < copy["height"] <= LIMITS["echo" if copy["pitches"] >= LIMITS["echo_pitches"] else "echo_strong"]:
            out["warnings"].append(f"perhaps the same sound comes twice, {copy['lag_ms']} ms apart: not sure, listen with the patch track muted")
        elif copy["height"] > LIMITS["echo_unsure"]:
            report["problems"].append(f"the same sound comes twice, {copy['lag_ms']} ms apart: is the synth heard through the patch "
                                      "track as well as the audio track, or is an effect on?")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("audio")
    parser.add_argument("--midi")
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--empty-bar", action="store_true", help="the MIDI file has one empty bar in front of bar 1: take it off")
    parser.add_argument("--json")
    args = parser.parse_args()
    if args.json and Path(args.json).exists():
        raise SystemExit(f"already there, not replaced: {args.json}")
    text = json.dumps(check(args.audio, args.midi, args.start, args.empty_bar), indent=1)
    if args.json:
        with Path(args.json).open("x") as handle:
            handle.write(text)
    print(text)


if __name__ == "__main__":
    main()
