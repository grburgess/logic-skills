#!/usr/bin/env python3
"""Build a skill's local page from a stored template and data. Nothing is written by hand; nothing overwrites.

    pages.py song-read --song song.json --audio "<the WAV song-read read>" --out DIR [--title T]

Writes DIR/index.html (opens by double-click, loads nothing from the network) and DIR/audio/song.m4a.
Templates are in ../assets/pages: shell.html, theme.css and player.js are shared by every page kind; a kind adds
<kind>.html, <kind>.js and a function here that turns its input into the page's data. Needs ffmpeg.
"""
import argparse
import base64
import hashlib
import html
import json
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

from build_review import SR, ffmpeg

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "pages"
FPS = 10                                                               # energy values per second
BANDS = {"low": (150, "lowpass"), "mid": ((150, 2000), "bandpass"), "high": (4000, "highpass")}   # song-read's
ROLES = {"intro": "Intro", "groove": "Groove", "build": "Build", "drop": "Drop", "peak": "Peak", "break": "Break",
         "breath": "Breather", "outro": "Outro", "section": "Section"}
MOVES = {"rising": "Getting stronger", "falling": "Easing off", "holding": "Holding steady"}


def clock(seconds):
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def unsure(song):
    """True when song-read asks before its grid may be believed (song-read SKILL.md, "Flagged means ask")."""
    grid = song["grid"]
    return bool(song["unknowns"] or grid.get("ambiguous") or grid.get("downbeat_flagged")
                or (grid.get("check") or {}).get("verdict") == "suspect"
                or (grid.get("phrase_check") or {}).get("verdict") == "flagged")


def section(s, flagged, barred):
    first, last = s["start_bar"], s["end_bar"]
    bars = "" if not barred else f"pickup to bar {last}" if first < 1 else f"bars {first} to {last}"
    if bars and flagged:
        bars += " (not confirmed)"
    loud, tone = s["loudness_rel"], s["brightness"]
    facts = ["The loudest section" if loud >= 0.999 else "Almost silent next to the loudest section" if loud < 0.05
             else f"{loud:.0%} of the loudest section’s level",
             f"{s['low_end']:.0%} of its energy is low end (under 150 Hz)",
             "Too little high end to judge its brightness" if tone is None
             else "About as bright as the song’s typical bar" if abs(tone) < 1.5
             else f"{abs(tone):.0f} dB {'brighter' if tone > 0 else 'darker'} than the song’s typical bar",
             f"About {s['density']:.0f} hits per {'bar' if barred else '2 seconds'}",
             MOVES[s["direction"]]]
    if s["vocal"] is not None:
        facts.append(f"Vocal in {s['vocal']:.0%} of it")
    if s["repeats_section"] is not None:
        facts.append(f"Sounds like section {s['repeats_section'] + 1} again")
    return {"n": s["index"] + 1, "role": s["role"], "name": ROLES[s["role"]], "start": s["start_s"], "end": s["end_s"],
            "loud": loud, "bars": bars, "time": f"{clock(s['start_s'])} to {clock(s['end_s'])}", "facts": facts}


def summary(sections):
    top = max(sections, key=lambda s: s["loud"])
    count = f"{len(sections)} section{'s' if len(sections) > 1 else ''}."
    return (f"{count} The loudest is section {top['n']}, the {top['name'].lower()}, from {top['time']}.")


def song_read_data(song):
    grid, flagged = song["grid"], unsure(song)
    barred = grid.get("bar1_s") is not None and grid.get("bpm") is not None
    bpm = grid.get("bpm")
    tempo = "no steady tempo found" if bpm is None else f"about {bpm:g} BPM, not confirmed" if flagged else f"{bpm:g} BPM"
    sections = [section(s, flagged, barred) for s in song["sections"]]
    start = {row["bar"]: row["start"] for row in song["bars"]}
    return {"duration": song["input"]["duration_s"], "length": clock(song["input"]["duration_s"]), "tempo": tempo,
            "unsure": flagged, "questions": song["unknowns"], "summary": summary(sections), "sections": sections,
            "power": [[start[row["bar"]], row["power"]] for row in song["strength"]]}


def energy(audio):
    """Level of each band, FPS times a second, 0-100 against that band's own loud moments."""
    mono = np.frombuffer(ffmpeg("-i", str(audio), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"), "<f4")
    hop = SR // FPS
    edges = np.arange(0, len(mono), hop)
    levels = {}
    for name, (hz, kind) in BANDS.items():
        band = sosfilt(butter(4, hz, kind, fs=SR, output="sos"), mono)
        levels[name] = np.sqrt(np.add.reduceat(band ** 2, edges) / hop)
    loud = {name: np.percentile(v, 99) for name, v in levels.items()}
    floor = max(max(loud.values()) * 0.03, 1e-9)                      # an empty band stays empty
    return {"fps": FPS, **{name: np.minimum(100, v / max(loud[name], floor) * 100).round().astype(int).tolist()
                           for name, v in levels.items()}}


def render(kind, title, data, audio, out):
    """shell.html with the theme, the shared parts and this kind's body and script, all in one file."""
    page, song = out / "index.html", out / "audio" / "song.m4a"
    for target in (page, song):
        if target.exists():
            raise SystemExit(f"already exists, nothing made: {target}")
    read = lambda name: (ASSETS / name).read_text()
    font = base64.b64encode((ASSETS / "michroma.woff2").read_bytes()).decode()
    parts = {"title": html.escape(title),
             "css": read("theme.css").replace("MICHROMA", font),
             "body": read(f"{kind}.html"),
             "data": json.dumps({**data, "title": title}).replace("<", "\\u003c"),
             "js": "\n".join(read(name) for name in ("player.js", "record.js", f"{kind}.js"))}
    text = read("shell.html")
    before, *rest = text.split("{{")                # one pass, so nothing in the data is filled in again
    text = before + "".join(parts[name] + tail for name, tail in (piece.split("}}", 1) for piece in rest))
    song.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg("-i", str(audio), "-vn", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(song))
    with page.open("x") as handle:
        handle.write(text)
    return page


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    kinds = parser.add_subparsers(dest="kind", required=True)
    p = kinds.add_parser("song-read")
    p.add_argument("--song", required=True, type=Path)
    p.add_argument("--audio", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--title", help="shown on the page; default: the audio file's name")
    args = parser.parse_args(argv)
    song = json.loads(args.song.read_text())
    with args.audio.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != song["input"]["sha256"]:
            raise SystemExit(f"{args.audio} is not the audio that {args.song} was read from")
    data = {**song_read_data(song), "env": energy(args.audio)}
    print(render(args.kind, args.title or args.audio.stem, data, args.audio, args.out))


if __name__ == "__main__":
    main()
