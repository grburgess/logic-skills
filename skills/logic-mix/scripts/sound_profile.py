#!/usr/bin/env python3
"""The sound of a finished stereo file in numbers: balance, width by band, punch, crest. Compare it with records. Reads only.

  sound_profile.py FILE [--sections "verse=10-40,chorus=40-70"] [--save REF.json] [--against REF.json]...

For the user's mix and for reference records alike (any format ffmpeg reads). Level is taken out, so a loud master and a
quiet mix can be compared. Per section, or for the whole file:
  balance_db  each band against the whole
  width_pct   how much of a band is in the sides: 0 mono, 50 left and right unrelated, above 50 it fades in mono
  punch_db    how far the 60-120 Hz hits stand above the usual level there
  crest_db    peak against average. A mastered record is lower than an unmastered mix: never a target for a mix
--save writes the numbers, never any audio. Reference profiles are the user's own and stay on this computer:
~/.claude/producers/references/<adviser>/<title>.json, never in the repo.
A difference from a record is a fact and not a fault: another song, other parts, another key.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from phase import width
from section_bands import load, punch

LOWS = ["20-60", "60-120"]
WIDE_LOW_PCT = 10   # sides in the lows above this are worth a question. Our own starting value, not from a source
FADES_PCT = 60      # a band this far into the sides loses 4 dB or more in mono
COUNTS_DB = -20     # bands quieter than this against the whole are not worth a warning
APART = {"balance_db": 3, "width_pct": 10, "punch_db": 3, "crest_db": 3}  # marked when this far outside three or more references


def numbers(x, rate):
    if np.abs(x).max(initial=0) < 1e-4:
        raise SystemExit("silent file or section")
    w = width(x[:, 0], x[:, 1], rate)
    crest = 20 * np.log10(np.abs(x).max() / np.sqrt(np.mean(x ** 2)))
    return {"balance_db": {b: v["share_db"] for b, v in w["bands"].items()},
            "width_pct": {b: None if v["mono_change_db"] is None else round(100 * (1 - 10 ** (v["mono_change_db"] / 10)))
                          for b, v in w["bands"].items()},
            "mono_change_db": w["mono_change_db"], "punch_db": round(float(punch(x, rate)), 1), "crest_db": round(float(crest), 1)}


def profile(path, sections=()):
    if not Path(path).is_file():
        raise SystemExit(f"no such file: {path}")
    rate, x = load(str(path))
    parts = {}
    for name, start, end in sections:
        if not 0 <= start < end <= len(x) / rate + 0.05:
            raise SystemExit(f"section {name!r} is outside the file ({len(x) / rate:.1f} s)")
        parts[name] = numbers(x[int(start * rate): int(end * rate)], rate)
    return {"file": Path(path).name, "seconds": round(len(x) / rate, 1), "whole": numbers(x, rate), "sections": parts}


def warnings(result):
    out = []
    for name, p in [("whole", result["whole"]), *result["sections"].items()]:
        for b, pct in p["width_pct"].items():
            if pct is None or p["balance_db"][b] < COUNTS_DB:
                continue
            if b in LOWS and pct > WIDE_LOW_PCT:
                out.append(f"{name}: {pct}% of {b} Hz is in the sides. Lows below 120 Hz are usually kept in the middle.")
            elif pct > FADES_PCT:
                out.append(f"{name}: {pct}% of {b} Hz is in the sides, so it fades in mono.")
    return out


def rows(p):
    return ([("balance_db", b, v) for b, v in p["balance_db"].items()] + [("width_pct", b, v) for b, v in p["width_pct"].items()]
            + [("punch_db", "", p["punch_db"]), ("crest_db", "", p["crest_db"])])


def compare(mine, references):
    """The whole file against the whole of each reference."""
    out = [f"{'':22}{'this':>8}" + "".join(f"{r['file'][:16]:>18}" for r in references)]
    theirs = [rows(r["whole"]) for r in references]
    for i, (kind, b, value) in enumerate(rows(mine["whole"])):
        others = [t[i][2] for t in theirs]
        known = [o for o in others if o is not None]
        mark = ""
        if value is not None and len(known) >= 3:
            mark = "   outside" if not min(known) - APART[kind] <= value <= max(known) + APART[kind] else ""
        out.append(f"{kind + ' ' + b:22}" + "".join(f"{'-' if v is None else format(v, '.1f'):>{w}}"
                                                   for v, w in [(value, 8), *((o, 18) for o in others)]) + mark)
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file")
    parser.add_argument("--sections", default="")
    parser.add_argument("--save")
    parser.add_argument("--against", action="append", default=[])
    args = parser.parse_args()
    if args.save and Path(args.save).exists():
        raise SystemExit(f"already there, not replaced: {args.save}")
    sections = []
    for part in filter(None, args.sections.split(",")):
        name, span = part.rsplit("=", 1)
        sections.append((name.strip(), *map(float, span.split("-"))))
    result = profile(args.file, sections)
    if args.save:
        Path(args.save).parent.mkdir(parents=True, exist_ok=True)
        Path(args.save).write_text(json.dumps(result, indent=1))
    if args.against:
        print(compare(result, [json.loads(Path(r).read_text()) for r in args.against]))
    else:
        print(json.dumps(result, indent=1))
    print("\n".join(["", *(warnings(result) or ["Lows in the middle, nothing fades in mono."])]))


if __name__ == "__main__":
    main()
