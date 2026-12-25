#!/usr/bin/env python3
"""Show where every part of a song plays, bar by bar, as text a drum designer can read. Reads only.

  song_map.py --bpm 96 --metre 4/4 --bars 64 --sections "verse:1-16,chorus:17-32" \\
      --part "bass=bass.mid" --part "guitars=guitars.wav" --drums "loop=loop.wav" --out FOLDER

--part: anything that is not drums. --drums: percussion the song already has. Each is a MIDI file or a WAV stem that
starts at bar 1; a MIDI file that starts later gets its bar: "bass=bass.mid@17". For drums as MIDI say which kit plays
them, --kit "beat=motown", or notes that differ between kits stay numbers. Writes song-map.json and song-map.md, and
never overwrites.

A step is a sixteenth, or a third of a beat if the part clearly plays triplets. X is a loud hit, x a normal one.
Audio drums are split by pitch range, not by instrument: low (most kicks), mid (most snares), high (most cymbals).
The hits in audio are found by detectors set on Logic's own drum samples and on made-up synths, 2026-12-25; no real
stem yet. Soft hits and fast notes in a large room can be missing, and a room can add false ones. A stem that starts a
whole step, beat or bar off cannot be noticed here: export all stems together, from bar 1.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter1d, median_filter
from scipy.signal import stft

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "logic-record/scripts")]
from drum_part import spans  # noqa: E402
import kits  # noqa: E402
from synth_check import load, read_midi  # noqa: E402

BANDS = {"low": (30, 150), "mid": (180, 3000), "high": (6000, 16000)}
NAMES = "C C# D D# E F F# G G# A A# B".split()
BY_NOTE = [{row[0]: lane for lane, row in table.items()} for table in (kits.ACOUSTIC_LANES, kits.MACHINE_LANES)]
SURE_NAMES = {note: lane for note, lane in BY_NOTE[0].items() if BY_NOTE[1].get(note) == lane}  # the same on every kit
SOFT, TAIL = 0.4, 0.985  # lower SOFT hears softer hits; TAIL is what is left of a low sound after 4 ms
TH = 0.06
SOFT_ATTACK = 0.2  # below this, notes of strings, distorted chords or a part in a large room were missed or made up
NOTE = 0.06  # how much of a pitched part's sound must be new at once to count as a note
STEADY = 0.35  # how alike the distances to the grid must be; 1 is a machine, 0 is no relation at all


def find_hits(x, rate):
    """[(seconds, strength 0..1, bands)] of the attacks in an audio part."""
    hop, size = round(rate * 0.004), round(rate * 0.023)
    lead = size + 8 * hop  # silence first, so that a hit at the very start is a rise too
    f, _, spectrum = stft(np.pad(x, (lead, size)), rate, nperseg=size, noverlap=size - hop, boundary=None)
    power = np.abs(spectrum) ** 2
    rises, plain = {}, {}
    for band, (low, high) in BANDS.items():
        level = power[(f >= low) & (f < high)].sum(0)
        if level.max() <= 1e-9:
            continue
        level = (level / level.max()) ** SOFT
        before = np.minimum.reduce([np.roll(level, k) for k in range(2, 6)])
        plain[band] = np.clip(level - before, 0, None)
        plain[band][:6] = 0
        if band == "low":  # a rumbling tail swells and sinks: only what rises above it is a new hit
            held = level.copy()
            for i in range(1, len(held)):
                held[i] = max(held[i], held[i - 1] * TAIL)
            before = np.maximum(before, np.roll(held, 5))
        rises[band] = np.clip(level - before, 0, None)
        rises[band][:6] = 0
    if not rises:
        return []
    joined = np.maximum.reduce(list(rises.values()))
    floor = median_filter(joined, round(0.5 * rate / hop))
    peak = (joined == maximum_filter1d(joined, round(0.045 * rate / hop) * 2 + 1)) & (joined > TH + 2 * floor)
    out = []
    for i in np.flatnonzero(peak):
        if out and (i - out[-1][3]) * hop / rate < 0.04:
            continue
        sizes = {band: rise[max(0, i - 3): i + (9 if band == "low" else 4)].max() for band, rise in plain.items()}  # deep notes build slowly
        rise = joined[max(0, i - 8): i + 1]
        begin = i - (len(rise) - 1) + np.flatnonzero(rise >= rise[-1] * 0.3)[0]
        bands = [b for b, s in sizes.items() if s > max(0.12, 0.3 * max(sizes.values()))]
        out.append(((begin * hop - lead + size / 2) / rate, float(joined[i]), bands, i))
    return [(max(0.0, t), s, b) for t, s, b, _ in out]


def find_notes(x, rate):
    """The same for pitched parts, frequency by frequency: overtones that beat against each other are not new notes."""
    hop, size = round(rate * 0.004), round(rate * 0.046)
    f, _, spectrum = stft(np.pad(x, (size, size)), rate, nperseg=size, noverlap=size - hop, boundary=None)
    level = np.abs(spectrum[(f >= 30) & (f < 6000)])
    if level.max() <= 1e-7:
        return []
    level = np.log1p(300 * level / level.max())
    widest = maximum_filter1d(level, 3, axis=0)  # a note that wavers in pitch stays the same note
    lag = 6
    rise = np.zeros(level.shape[1])
    rise[lag:] = np.clip(level[:, lag:] - widest[:, :-lag], 0, None).sum(0)
    rise /= np.percentile(level.sum(0), 95)
    floor = median_filter(rise, round(0.6 * rate / hop))
    peak = (rise == maximum_filter1d(rise, round(0.05 * rate / hop) * 2 + 1)) & (rise > NOTE + floor)
    out = []
    for i in np.flatnonzero(peak):
        climb = rise[max(0, i - 10): i + 1]
        begin = i - (len(climb) - 1) + np.flatnonzero(climb >= climb[-1] * 0.3)[0]
        out.append((max(0.0, (begin * hop - size / 2) / rate + 0.01), float(rise[i]), ["notes"]))
    usual = np.median([strength for _, strength, _ in out]) if out else 0
    return [hit for hit in out if hit[1] > 0.3 * usual]  # weaker: a click at a note's end, or two oscillators beating


def steadiness(beats, per_beat):
    """(how well the hits keep to a grid of per_beat steps, their common distance from it in steps)"""
    turn = np.exp(2j * np.pi * np.asarray(beats) * per_beat).mean()
    return abs(turn), float(np.angle(turn) / (2 * np.pi))


def unswing(beats, percent):
    """Where the hits would be without swing: the opposite of drum_part.warp"""
    eighth, inside = np.divmod(beats * 2, 1)
    first = percent / 100
    return (eighth + np.where(inside < first, inside / first / 2, 0.5 + (inside - first) / (1 - first) / 2)) / 2


def fit(beats, bpm):
    """(steps in a beat, the hits with swing and common shift taken out, notes for the reader), or None if they do not fit
    the tempo."""
    beats = np.asarray(beats, float)
    if not len(beats):
        return 4, beats, []
    scores = {n: steadiness(beats, n) for n in (4, 3)}
    per_beat = 3 if scores[3][0] > scores[4][0] + 0.15 else 4
    if len(beats) < 8:  # too few to judge the tempo; triplets only if they are exact
        return (per_beat if scores[3][0] > 0.95 else 4), beats, []
    if max(scores[3][0], scores[4][0]) < 0.6:  # a swing so strong that the off sixteenths lie half a step late
        percent = max(range(64, 76), key=lambda p: steadiness(unswing(beats, p), 4)[0])
        straight = unswing(beats, percent)
        halves = [steadiness(half, 4)[0] for half in np.array_split(np.sort(straight), 2)]
        if min(halves) > 0.8:
            return 4, straight - steadiness(straight, 4)[1] / 4, [f"swing about {percent} %, or a tempo that is slightly off"]
    steady, shift = scores[per_beat]
    halves = [steadiness(half, per_beat) for half in np.array_split(np.sort(beats), 2)]
    wander = abs((halves[1][1] - halves[0][1] + 0.5) % 1 - 0.5)
    if steady < STEADY or (wander > 0.25 and min(h[0] for h in halves) > STEADY):
        return None
    notes, shift, swing = [], shift / per_beat, 50
    if per_beat == 4:
        swung = beats * 4 - np.round(beats * 4)
        odd = np.round(beats * 4) % 2 == 1
        if odd.sum() >= 4 and (~odd).sum() >= 4:
            late = float(np.median(swung[odd]) - np.median(swung[~odd]))
            if late > 0.06:
                swing = 50 + 50 * late
                notes.append(f"swing about {swing:.0f} %")
                shift = float(np.median(swung[~odd])) / 4
    ms = shift * 60000 / bpm
    if abs(ms) >= 8:
        notes.append(f"{abs(ms):.0f} ms {'late' if ms > 0 else 'early'} against the grid")
    return per_beat, unswing(beats - shift, swing) if swing > 50 else beats - shift, notes


def rows_of(hits, per_beat, bar_beats, bars):
    """(steps in a bar, {lane: [one string per bar]}). hits: (beat, strength 0..1, lanes)"""
    steps, lanes = round(per_beat * bar_beats), {}
    for beat, strength, names in hits:
        bar, step = divmod(int(np.floor(beat * per_beat + 0.5)), steps)
        if 0 <= bar < bars:
            for lane in names:
                row = lanes.setdefault(lane, [[0.0] * steps for _ in range(bars)])
                row[bar][step] = max(row[bar][step], strength)
    out = {}
    for lane, rows in lanes.items():
        heard = [v for row in rows for v in row if v]
        loud = 1.25 * np.median(heard)
        out[lane] = ["".join("." if not v else "X" if v > loud else "x" for v in row) for row in rows]
    return steps, out


def midi_part(path, start_bar, drums, bar_beats, kit):
    notes, _, _ = read_midi(path)
    offset = (start_bar - 1) * bar_beats
    names = {note: lane for lane, (note, _) in kit.lanes.items()} if kit else SURE_NAMES
    hits = [(a + offset, v / 127, [names.get(p, f"note {p}")] if drums else ["notes"]) for a, _, p, v in notes]
    low, high = min(n[2] for n in notes), max(n[2] for n in notes)
    span = "" if drums else f"{NAMES[low % 12]}{low // 12 - 2} to {NAMES[high % 12]}{high // 12 - 2}"  # C3 is 60, as in Logic
    doubts = ["the kit is not known, so some drums are only note numbers"] if drums and not kit else []
    return hits, span, None, doubts


def audio_part(path, bpm, bar_beats, bars, drums):
    rate, channels = load(path)
    x, bar = channels.mean(0), bar_beats * 60 / bpm
    if np.abs(channels).max() < 1e-4:
        return [], "silent file", "0" * bars, []
    if np.abs(x).max() < 0.1 * np.abs(channels).max():  # the two sides cancel
        x = channels[0]
    hits = [(t * bpm / 60, s, b) for t, s, b in (find_hits if drums else find_notes)(x, rate) if b]
    soft = not drums and hits and np.median([h[1] for h in hits]) < SOFT_ATTACK
    level = [float(np.sqrt(np.mean(channels[:, round(b * bar * rate): round((b + 1) * bar * rate)] ** 2)))
             if round(b * bar * rate) < channels.shape[1] else 0.0 for b in range(bars)]
    top = max(level) or 1
    loud = "".join(str(max(0, round(9 + 20 * np.log10(v / top) / 4))) if v > 0 else "0" for v in level)
    return hits, f"{channels.shape[1] / rate:.1f} s", loud, ["SOFT ATTACKS: this row is a guess, notes can be missing or wrong. "
                                                             "Export the part as MIDI if it is MIDI"] if soft else []


def describe(part, bars):
    """The part as text: every different bar once, then the order they come in."""
    lines = [f"## {part['name']} ({'drums already in the song, ' if part['drums'] else ''}{part['source']}"
             f"{', ' + part['span'] if part['span'] else ''})"]
    lines += [f"{note}" for note in part["notes"]]
    if part["drums"] and part["source"] == "audio" and part["lanes"]:
        lines.append("low, mid and high are pitch ranges, not drums. A kick often marks all three, and so do some snares. "
                     "Soft hits can be missing; a room can add false ones")
    lanes = part["lanes"]
    if not lanes:
        return lines + ([] if part["notes"] else ["No clear attacks: silent, or a held sound."]) + ([f"loudness by bar, 9 is the loudest: {part['loud']}"] if part["loud"] else [])
    whole = [tuple(lanes[lane][b] for lane in lanes) for b in range(bars)]
    empty = tuple("." * part["steps"] for _ in lanes)
    letters, order = {}, []
    for bar, count in Counter(w for w in whole if w != empty).most_common(18):
        letters[bar] = chr(65 + len(letters))
    for bar in whole:
        order.append("-" if bar == empty else letters.get(bar, "?"))
    for bar, letter in letters.items():
        for i, (lane, row) in enumerate(zip(lanes, bar)):
            lines.append(f"{letter if not i else ' '} {lane:<9} {row}")
    lines.append("order: " + " ".join(f"{b + 1}:{''.join(order[b: b + 4])}" for b in range(0, bars, 4)))
    lines.append("(- nobody plays" + (", ? a bar unlike all the others)" if "?" in order else ")"))
    if part["loud"]:
        lines.append(f"loudness by bar, 9 is the loudest: {part['loud']}")
    return lines


def quiet_places(parts, bars):
    """Where nobody starts a note for half a bar or more, in twelfths of a bar's half."""
    out = []
    for bar in range(bars):
        for half in (0, 1):
            if all(set(row[bar][len(row[bar]) * half // 2: len(row[bar]) * (half + 1) // 2]) <= {"."}
                   for p in parts for row in p["lanes"].values()):
                out.append((bar + 1, half))
    both = [b for b, h in out if h == 0 and (b, 1) in out]
    halves = [f"{b} {'first' if h == 0 else 'second'} half" for b, h in out if b not in both]
    unseen = [p["name"] for p in parts if not p["lanes"]]
    return (f"whole bars: {spans(both)}" + (f"; bar {', '.join(halves)}" if halves else "")
            + (f". Not counted, because nothing of it is shown above: {', '.join(unseen)}" if unseen else ""))


def build(bpm, metre, bars, sections, wanted, played_by=None):
    """wanted: [(name, path, start bar, drums)]; played_by: {name: kit} for drums as MIDI"""
    bar_beats, parts, lengths = metre[0] * 4 / metre[1], [], {}
    for name, path, start_bar, drums in wanted:
        is_midi = Path(path).suffix.lower() in (".mid", ".midi")
        hits, span, loud, doubts = (midi_part(path, start_bar, drums, bar_beats, (played_by or {}).get(name)) if is_midi
                                    else audio_part(path, bpm, bar_beats, bars, drums))
        if not is_midi:
            lengths[name] = span
        found = fit([h[0] for h in hits], bpm)
        if found is None:
            steps, lanes, notes = 16, {}, [f"DOES NOT FIT {bpm:g} bpm from bar 1, so its hits are not shown. Wrong tempo, wrong "
                                           "start, or free playing. Check before writing drums to it."]
        else:
            per_beat, straight, notes = found
            steps, lanes = rows_of([(b, *h[1:]) for b, h in zip(straight, hits)], per_beat, bar_beats, bars)
            if per_beat == 3:
                notes = ["triplets: three steps to a beat", *notes]
            off = int((np.abs(straight * per_beat - np.round(straight * per_beat)) > 0.2).sum())
            if is_midi and off:
                notes.append(f"{off} of {len(hits)} notes lie between these steps and are shown on the nearest one")
            over = int((np.round(straight * per_beat) >= bars * steps).sum())
            if over > (0 if is_midi else 1):  # one is the end of the file, cut while something still rings
                notes.append(f"{over} of {len(hits)} come after bar {bars} and are left out: is the number of bars right?")
        parts.append({"name": name, "source": "MIDI" if is_midi else "audio", "drums": drums, "span": span, "steps": steps,
                      "notes": doubts + notes, "lanes": lanes, "loud": loud})
    warnings = []
    if len(set(lengths.values())) > 1:
        warnings.append("The stems differ in length (" + ", ".join(f"{n} {s}" for n, s in lengths.items())
                        + "): were they all exported together, from bar 1?")
    return {"bpm": bpm, "metre": list(metre), "bars": bars, "sections": sections, "parts": parts, "warnings": warnings}


def as_text(song):
    top = [f"# Song map: {song['bars']} bars, {song['metre'][0]}/{song['metre'][1]}, {song['bpm']:g} bpm",
           "Sections: " + (", ".join(f"{s['name']} {s['from']}-{s['to']}" for s in song["sections"]) or "unknown"),
           *(f"WARNING: {w}" for w in song["warnings"]),
           "One character is one step of the bar. X loud, x normal, . nothing.", ""]
    for part in song["parts"]:
        top += [*describe(part, song["bars"]), ""]
    if any(p["lanes"] for p in song["parts"]):
        top.append("No new note or hit starts in " + quiet_places(song["parts"], song["bars"]))
    return "\n".join(top) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bpm", type=float, required=True)
    parser.add_argument("--metre", default="4/4")
    parser.add_argument("--bars", type=int, required=True)
    parser.add_argument("--sections", default="", help='"verse:1-8,chorus:9-16"')
    parser.add_argument("--part", action="append", default=[])
    parser.add_argument("--drums", action="append", default=[])
    parser.add_argument("--kit", action="append", default=[], help='which kit plays drums given as MIDI: "beat=motown"')
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    wanted, played_by = [], {}
    for text in args.kit:
        name, _, kit = text.partition("=")
        if name not in {given.partition("=")[0].strip() for given in args.drums}:
            raise SystemExit(f'--kit {text!r}: write NAME=KIT with a name from --drums')
        played_by[name] = kits.load(kit)
    for drums, given in ((False, args.part), (True, args.drums)):
        for text in given:
            made = re.fullmatch(r"([^=]+)=(.+?)(?:@(\d+))?", text)
            if not made or not Path(made[2]).is_file():
                raise SystemExit(f"no such file, or not NAME=FILE: {text}")
            if made[3] and Path(made[2]).suffix.lower() not in (".mid", ".midi"):
                raise SystemExit(f"{text}: a start bar is only for MIDI. Export audio from bar 1")
            wanted.append((made[1].strip(), made[2], int(made[3] or 1), drums))
    if not wanted or len({w[0] for w in wanted}) != len(wanted):
        raise SystemExit("give at least one --part or --drums, each with its own name")
    sections = []
    for text in filter(None, args.sections.split(",")):
        made = re.fullmatch(r"\s*(.+):(\d+)-(\d+)\s*", text)
        if not made or not 1 <= int(made[2]) <= int(made[3]) <= args.bars:
            raise SystemExit(f"section {text!r} must look like verse:1-8, inside bars 1-{args.bars}")
        sections.append({"name": made[1], "from": int(made[2]), "to": int(made[3])})
    files = [Path(args.out) / n for n in ("song-map.json", "song-map.md")]
    if any(f.exists() for f in files):
        raise SystemExit(f"already there, nothing written: {files[0].parent}")
    song = build(args.bpm, tuple(map(int, args.metre.split("/"))), args.bars, sections, wanted, played_by)
    Path(args.out).mkdir(parents=True, exist_ok=True)
    files[0].write_text(json.dumps(song, indent=1))
    files[1].write_text(as_text(song))
    print(as_text(song))


if __name__ == "__main__":
    main()
