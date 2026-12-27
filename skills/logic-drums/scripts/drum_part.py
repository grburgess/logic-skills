#!/usr/bin/env python3
"""Turn a drum part written as text into MIDI files for Logic. agents/drum-designer.md explains the text.

  drum_part.py PART.txt                      check it and say what is in it
  drum_part.py PART.txt --map song-map.json  also: how it meets the other parts
  drum_part.py PART.txt --out FOLDER         write one MIDI file per track; never overwrites

Every file starts at bar 1. It holds no tempo, so that Logic keeps the project's own; the metre is in it.
"""
import argparse
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kits  # noqa: E402

LOUD = {"g": 30, "s": 60, "x": 90, "X": 118}  # ghost, soft, normal, accent
TICKS = 960  # per quarter note, as in Logic
FEET = {"kick", "kick2", "hat_foot"}
LIMITS = {"swing": (50, 75), "late": (-60, 60), "vary": (0, 25), "level": (-24, 12), "tune": (-24, 24), "grit": (0, 10),
          "loose": (0, 20)}
RUSH = 40  # ms, the most a pattern's timing line may push or pull


class Bad(SystemExit):
    """The part cannot be used as written. Nothing is made."""


class Part:
    def __init__(self):
        self.idea = self.about = ""
        self.bpm = self.bars = None
        self.metre, self.without = (4, 4), []
        self.kits, self.patterns, self.play, self.sounds = {}, {}, [], []
        self.settings = defaultdict(dict)  # {"swing": {"drums.hat": 56}}
        self.hits = defaultdict(list)      # {track: [(beat, lane, velocity, bar, place in the bar 0..1)]}

    @property
    def bar_beats(self):
        return self.metre[0] * 4 / self.metre[1]

    def setting(self, kind, track, lane, default):
        found = self.settings[kind]
        return found.get(f"{track}.{lane}", found.get(track, default))


def number(text, line, what, low, high):
    try:
        value = float(text)
    except ValueError:
        value = None
    if value is None or not low <= value <= high:
        raise Bad(f"line {line}: {what} must be a number from {low:g} to {high:g}, not {text!r}")
    return value


def target(part, name, line):
    track, _, lane = name.partition(".")
    if track not in part.kits:
        raise Bad(f"line {line}: no track {track!r}. Tracks: {', '.join(part.kits) or 'none yet'}")
    if lane and lane not in part.kits[track].lanes:
        raise Bad(f"line {line}: {part.kits[track].name} has no lane {lane!r}. It has: {', '.join(part.kits[track].lanes)}")
    return name


def read(text):
    part, pattern, playing, seen = Part(), None, False, set()
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        head = re.match(r"(idea|about|bpm|metre|bars|without):\s*(.+)$", line)
        above = " ".join(line.split()[:2]) if line.split()[0] in {"track", *LIMITS} else head[1] if head else None
        if above and (part.patterns or above.lower() in seen):
            raise Bad(f"line {n}: {above!r} " + ("is there twice" if above.lower() in seen else "belongs above the first pattern"))
        seen.add((above or "").lower())  # "Kit" and "kit" would be one file on a Mac
        if head:
            key, value = head.groups()
            if key == "bpm":
                part.bpm = number(value, n, "bpm", 30, 300)
            elif key == "bars":
                if not value.isdigit():
                    raise Bad(f"line {n}: bars must be a whole number, not {value!r}")
                part.bars = int(number(value, n, "bars", 1, 2000))
            elif key == "metre":
                if not re.fullmatch(r"([1-9]|[1-3]\d)/(2|4|8|16)", value):
                    raise Bad(f"line {n}: metre must look like 4/4 or 7/8, not {value!r}")
                part.metre = tuple(map(int, value.split("/")))
            elif key == "without":
                part.without = [v.strip() for v in value.split(",") if v.strip().lower() not in ("", "nothing")]
            else:
                setattr(part, key, value)
        elif line.startswith("track "):
            made = re.fullmatch(r"track (\w+) = (.+)", line)
            if not made:
                raise Bad(f'line {n}: write "track NAME = KIT"')
            part.kits[made[1]] = kits.load(made[2])
        elif line.startswith("sound "):
            name, _, words = line[6:].partition(":")
            part.sounds.append((target(part, name.strip(), n), words.strip()))
        elif line.split()[0] in LIMITS:
            words = line.split()
            if len(words) != 3:
                raise Bad(f'line {n}: write "{words[0]} TRACK.LANE NUMBER" or "{words[0]} TRACK NUMBER"')
            part.settings[words[0]][target(part, words[1], n)] = number(words[2], n, words[0], *LIMITS[words[0]])
        elif line.startswith("["):
            made = re.fullmatch(r"\[([\w ]+)\]\s*(\d+) bars?,\s*(\d+) steps?", line)
            if not made:
                raise Bad(f'line {n}: write "[name] 2 bars, 16 steps"; steps are counted per bar')
            pattern, playing = {"bars": int(made[2]), "steps": int(made[3]), "rows": [], "timing": None}, False
            if made[1] in part.patterns or not pattern["bars"] or not 1 <= pattern["steps"] <= 96:
                raise Bad(f"line {n}: pattern {made[1]!r} is there twice, or its bars or steps make no sense")
            if pattern["steps"] % part.metre[0] and part.metre[0] % pattern["steps"]:
                raise Bad(f"line {n}: {pattern['steps']} steps do not fit a bar of {part.metre[0]}/{part.metre[1]}: "
                          f"use a multiple of {part.metre[0]}")
            part.patterns[made[1]] = pattern
        elif line == "play":
            playing = True
        elif playing:
            made = re.fullmatch(r"(\d+)(?:-(\d+))?\s+(\+?)([\w ]+)", line)
            if not made or made[4] not in part.patterns:
                raise Bad(f'line {n}: write "1-8 verse" or "9 +crash" with one of: {", ".join(part.patterns)}')
            first, last = int(made[1]), int(made[2] or made[1])
            if not part.bars:
                raise Bad("the part has no bars")
            if not 1 <= first <= last <= part.bars:
                raise Bad(f"line {n}: bars {first}-{last} are not inside the song's bars 1-{part.bars}")
            part.play.append((first, last, bool(made[3]), made[4]))
        elif pattern and line.split()[0] == "timing":
            words, beats = line.split()[1:], pattern["bars"] * part.metre[0]
            if len(words) != beats:
                raise Bad(f"line {n}: timing needs {beats} numbers, one per beat of the pattern, not {len(words)}")
            pattern["timing"] = [number(w, n, "timing", -RUSH, RUSH) for w in words]
        elif pattern:
            name, row = (line.split(None, 1) + [""])[:2]
            target(part, name, n)
            if "." not in name:
                raise Bad(f"line {n}: name the track and the lane, such as {name}.kick")
            own = row.strip().startswith("~")
            row = re.sub(r"[\s|~]", "", row)
            wrong = set(row) - set(LOUD) - {"."}
            if wrong or not row:
                raise Bad(f"line {n}: a row uses . g s x X, not {' '.join(sorted(wrong)) or 'nothing'}")
            full = pattern["bars"] * pattern["steps"]
            if not own and len(row) != full:
                raise Bad(f"line {n}: {name} has {len(row)} steps, the pattern needs {full}. "
                          "A row that should repeat at its own length starts with ~")
            if name in dict(pattern["rows"]):
                raise Bad(f"line {n}: {name} is there twice in this pattern")
            pattern["rows"].append((name, row))
        else:
            raise Bad(f"line {n}: not understood: {line!r}")
    for what in ("idea", "bpm", "bars", "kits", "play"):
        if not getattr(part, what):
            raise Bad(f"the part has no {'track' if what == 'kits' else what}")
    lay_out(part)
    return part


def warp(beat, percent):
    """Swing: the second sixteenth of each eighth comes late. beat and result in quarter notes."""
    eighth, inside = divmod(round(beat * 8) / 4, 1)
    first = percent / 50
    moved = inside * first if inside < 0.5 else percent / 100 + (inside - 0.5) * (2 - first)
    return (eighth + moved) / 2


def shift(pattern, beat):
    """ms early (-) or late (+) at this beat of the pattern, in a straight line from one given number to the next."""
    line = pattern["timing"]
    if not line:
        return 0.0
    at = int(beat)
    after = line[min(at + 1, len(line) - 1)]
    return line[at] + (after - line[at]) * (beat - at)


def heard(part, bar):
    """[(first bar, pattern)] that play in this bar: the last plain one, and everything added with +."""
    here = [p for p in part.play if p[0] <= bar <= p[1]]
    return [(p[0], p[3]) for p in [p for p in here if not p[2]][-1:] + [p for p in here if p[2]]]


def lay_out(part):
    """Fill part.hits from the patterns, bar by bar."""
    length = part.bar_beats
    for bar in range(1, part.bars + 1):
        found = {}  # {(track, lane, place): (velocity, ms)}
        for first, name in heard(part, bar):
            pattern = part.patterns[name]
            for label, row in pattern["rows"]:
                track, lane = label.split(".")
                for step in range(pattern["steps"]):
                    mark = row[((bar - first) * pattern["steps"] + step) % len(row)]
                    if mark != ".":
                        key = (track, lane, step / pattern["steps"])
                        ms = shift(pattern, ((bar - first) % pattern["bars"] + step / pattern["steps"]) * part.metre[0])
                        found[key] = max(found.get(key, (0, 0.0)), (LOUD[mark], ms), key=lambda hit: hit[0])
        for (track, lane, place), (velocity, ms) in sorted(found.items()):
            swing, beat = part.setting("swing", track, lane, 50), place * length
            if swing != 50 and abs(beat * 8 - round(beat * 8)) > 1e-6:
                raise Bad(f"{track}.{lane}, bar {bar}: swing moves sixteenths, but this pattern counts in triplets. "
                          "Take the swing away, or write the triplets out")
            beat = (bar - 1) * length + (warp(beat, swing) if swing != 50 else beat)
            loose = part.setting("loose", track, lane, 0)
            hand = random.Random(f"loose.{track}.{lane}.{bar}.{place:.5f}").gauss(0, loose)
            ms += part.setting("late", track, lane, 0) + min(2 * loose, max(-2 * loose, hand))
            beat += ms / 60000 * part.bpm
            spread = int(part.setting("vary", track, lane, 0))
            velocity += random.Random(f"{track}.{lane}.{bar}.{place:.5f}").randint(-spread, spread)
            part.hits[track].append((max(0.0, beat), lane, min(127, max(1, velocity)), bar, place))
    for track in part.kits:
        if not part.hits[track]:
            raise Bad(f"track {track!r} plays nothing")
        part.hits[track].sort()
        if part.kits[track].acoustic:
            playable(track, part.hits[track])


def playable(track, hits):
    moments = defaultdict(set)
    for _, lane, _, bar, place in hits:
        moments[bar, place].add(lane)
    for (bar, place), lanes in moments.items():
        hands = lanes - FEET
        if len(hands) > 2 or {"hat", "hat_open"} <= lanes:
            raise Bad(f"{track}, bar {bar}, {place * 100:.0f} % through: one drummer cannot play {' + '.join(sorted(lanes))} "
                      "together. Take one away, or give it to a second track")


def midi(part, track):
    def size(value):
        out = [value & 127]
        while value > 127:
            value >>= 7
            out.insert(0, value & 127 | 128)
        return bytes(out)

    kit, events = part.kits[track], []
    starts = defaultdict(list)
    for beat, lane, velocity, _, _ in part.hits[track]:
        starts[kit.note(lane)].append((round(beat * TICKS), velocity))
    for note, hits in starts.items():
        for (at, velocity), (after, _) in zip(hits, hits[1:] + [(10 ** 9, 0)]):
            if at < after:  # a sixteenth long, or up to the next hit of the same drum
                events += [(at, 1, note, velocity), (min(at + TICKS // 4, after), 0, note, 0)]
    top, bottom = part.metre
    label = f"{part.idea} - {track}".encode("ascii", "replace")
    body = b"\x00\xff\x03" + size(len(label)) + label + b"\x00\xff\x58\x04" + bytes([top, bottom.bit_length() - 1, 24, 8])
    body += b"\x00\xb0\x03\x00"  # an unused controller at bar 1: Logic drops empty time before the first event
    now = 0
    for at, on, note, velocity in sorted(events):
        body += size(at - now) + bytes([0x90 if on else 0x80, note, velocity])
        now = at
    body += size(max(0, round(part.bars * part.bar_beats * TICKS) - now)) + b"\xff\x2f\x00"
    return b"MThd\x00\x00\x00\x06\x00\x00\x00\x01" + TICKS.to_bytes(2, "big") + b"MTrk" + len(body).to_bytes(4, "big") + body


def report(part, song=None):
    lines = [f"{part.idea}: {part.bars} bars, {part.metre[0]}/{part.metre[1]}, {part.bpm:g} bpm"]
    for track, hits in part.hits.items():
        count = defaultdict(int)
        for hit in hits:
            count[hit[1]] += 1
        lines.append(f"  {track} ({part.kits[track].name}): " + ", ".join(f"{lane} {c}" for lane, c in count.items()))
    playing = {hit[3] for hits in part.hits.values() for hit in hits}
    silent = [b for b in range(1, part.bars + 1) if b not in playing]
    lines.append(f"  bars without drums: {spans(silent)}")
    unused = set(part.patterns) - {name for bar in range(1, part.bars + 1) for _, name in heard(part, bar)}
    if unused:
        lines.append(f"  NOTE: never played: {', '.join(sorted(unused))}")
    if not song:
        return lines
    if (song["bars"], song["bpm"], tuple(song["metre"])) != (part.bars, part.bpm, part.metre):
        raise Bad(f"the song map says {song['bars']} bars, {song['bpm']:g} bpm, {song['metre'][0]}/{song['metre'][1]}; "
                  "the part says otherwise")
    missing = set(part.without) - {p["name"] for p in song["parts"]}
    if missing:
        raise Bad(f'"without" names parts the song map does not have: {", ".join(sorted(missing))}')
    for other in song["parts"]:
        if other["name"] in part.without:
            continue
        place = lambda bar, share: (bar, round(share * part.bar_beats * 48))  # sixteenths and triplets stay apart
        taken = {place(b + 1, s / other["steps"]) for rows in other["lanes"].values() for b, row in enumerate(rows)
                 for s, mark in enumerate(row) if mark != "."}
        if not taken:
            continue
        shares = []
        for drum in ("kick", "snare"):
            at = {place(h[3], h[4]) for hits in part.hits.values() for h in hits
                  if h[1].startswith(drum) and h[2] > 45 and h[3] in {b for b, _ in taken}}
            if at:
                shares.append(f"{len(at & taken)} of {len(at)} {drum} hits")
        if shares:
            lines.append(f"  together with {other['name']}, in the bars where it plays: {', '.join(shares)}")
    return lines


def spans(bars):
    out = []
    for bar in bars:
        if out and out[-1][1] == bar - 1:
            out[-1][1] = bar
        else:
            out.append([bar, bar])
    return ", ".join(f"{a}-{b}" if a != b else str(a) for a, b in out) or "none"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("part")
    parser.add_argument("--map", help="song-map.json from song_map.py")
    parser.add_argument("--out", help="folder for the MIDI files")
    args = parser.parse_args(argv)
    part = read(Path(args.part).read_text())
    lines = report(part, json.loads(Path(args.map).read_text()) if args.map else None)
    print("\n".join(lines))
    if args.out:
        safe = re.sub(r"[^\w -]", "", part.idea).strip() or "idea"
        files = {Path(args.out) / f"{safe} - {track}.mid": midi(part, track) for track in part.kits}
        there = [str(f) for f in files if f.exists()]
        if there:
            raise SystemExit(f"already there, nothing written: {', '.join(there)}")
        Path(args.out).mkdir(parents=True, exist_ok=True)
        for file, data in files.items():
            file.write_bytes(data)
            print(f"wrote {file}")


if __name__ == "__main__":
    main()
