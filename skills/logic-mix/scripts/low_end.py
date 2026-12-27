#!/usr/bin/env python3
"""Do the lows add up when the kick hits? Reads only.

  low_end.py --kick KICK.wav [--low BASS.wav]... [--layers "A.wav,B.wav"]... [--mix MIX.wav] --out OUT.json

--kick    the kick alone. Its hits are the moments that are checked. A whole drum stem gives wrong moments.
--low     a part with low notes: bass, synth bass, tuned percussion.
--layers  tracks of one drum (kick mic and kick sample, snare top and bottom, snare and overheads), the main one first.
          They are checked at the first one's hits.
--mix     the stereo mix, for the kick's lift: how far 40-120 Hz jumps when the kick hits.

All files start at the same time. phase.py compares whole seconds of every pair; this looks only at the hits, where punch
is won or lost. The verdicts:
  fine            the lows add up, or are unrelated (0 dB)
  try polarity    they cancel at most hits, and flipping one would mend it
  try a shift     they cancel at most hits, a flip does not mend it, moving the second track does
  varies          some hits cancel and some do not: neither a flip nor a shift helps. Notes, length, EQ or ducking
  cancels         most hits cancel and nothing tried here helps
  not comparable  one is much quieter than the other, or they rarely play together
A verdict is a thing to try and listen to, not a fault. Also writes a short .md beside OUT.json. Never overwrites.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "logic-record" / "scripts"))
from bass_check import band, db, load, onsets, pair as kick_and_bass  # noqa: E402

LOW = (40, 120)
LAYER_BANDS = [(40, 120), (120, 500), (500, 2000)]
WINDOW_S = 0.12
MAX_SHIFT_MS = 10
LIMITS = {
    "min_hits": 4,
    "level_gap_db": 12,   # further apart than this at a hit, cancelling hardly matters
    "cancel_db": -1.5,    # power of the sum against both powers added
    "agree": 0.7,         # share of the hits that must cancel for one cure to be worth trying
    "some": 0.25,         # share that makes it "varies"
    "mended_db": 0.0,     # a cure must bring the median at least here
    "band_counts_db": -15,  # a band of a drum this far under its strongest is left out
}
NOT_CHECKED = ["Bus effects and anything on the stereo bus, unless they are in the files given.",
               "Sections: all hits of the song count together. Give shorter files to check one section.",
               "Whether it sounds better. Only a level-matched comparison by ear settles that."]


def at_hits(a, b, rate, hits, edges):
    """a and b in one band at every hit: the median change of the sum, flipped, and with b moved."""
    reach, size = int(MAX_SHIFT_MS / 1000 * rate), int(WINDOW_S * rate)
    fa, fb = band(a, rate, *edges), band(b, rate, *edges)
    starts = [int(h * rate) for h in hits if h * rate >= reach and (h + WINDOW_S) * rate + reach < len(a)]
    wa = np.array([fa[s: s + size] for s in starts]).reshape(-1, size)
    wide = np.array([fb[s - reach: s + size + reach] for s in starts]).reshape(-1, size + 2 * reach)
    wb = wide[:, reach: reach + size]
    pa, pb = (wa ** 2).mean(1), (wb ** 2).mean(1)
    near = np.abs(db(pa) - db(pb)) < LIMITS["level_gap_db"]
    out = {"hz": f"{edges[0]}-{edges[1]}", "hits": len(starts), "hits_compared": int(near.sum()),
           "power_db": float(db(np.median(pa + pb))) if starts else -200.0}
    if near.sum() < LIMITS["min_hits"]:
        return {**out, "verdict": "not comparable"}
    wa, wide, pa, pb = wa[near], wide[near], pa[near], pb[near]
    cross = (wa * wb[near]).mean(1)
    change, flipped = db((pa + pb + 2 * cross) / (pa + pb)), db((pa + pb - 2 * cross) / (pa + pb))
    steps = np.arange(-reach, reach + 1, max(1, rate // 10000))  # 0.1 ms; positive: b is moved later
    moved = []
    for s in steps:
        w = wide[:, reach - s: reach - s + size]
        p = (w ** 2).mean(1)
        moved.append(float(np.median(db((pa + p + 2 * (wa * w).mean(1)) / (pa + p)))))
    best = max(range(len(steps)), key=lambda i: (round(moved[i], 2), -abs(steps[i])))
    share = float(np.mean(change <= LIMITS["cancel_db"]))
    out |= {"change_db": round(float(np.median(change)), 1), "flipped_db": round(float(np.median(flipped)), 1),
            "share_cancelling": round(share, 2), "best_shift_ms": round(1000 * float(steps[best]) / rate, 1),
            "shifted_db": round(moved[best], 1)}
    if out["change_db"] <= LIMITS["cancel_db"] and share >= LIMITS["agree"]:
        verdict = ("try polarity" if out["flipped_db"] >= LIMITS["mended_db"] else
                   "try a shift" if out["shifted_db"] >= LIMITS["mended_db"] else "cancels")
    else:
        verdict = "varies" if share >= LIMITS["some"] else "fine"
    return {**out, "verdict": verdict}


def same_length(*tracks):
    n = min(map(len, tracks))
    return [t[:n] for t in tracks]


def analyse(kick_path, lows, layers=(), mix=None):
    paths = [kick_path, *lows, *(p for group in layers for p in group), *([mix] if mix else [])]
    audio = {p: load(p) for p in dict.fromkeys(paths)}
    rates = {rate for rate, _ in audio.values()}
    if len(rates) != 1:
        raise SystemExit("the files have different sample rates")
    rate, name = rates.pop(), lambda p: Path(p).stem
    kick = audio[kick_path][1]
    hits = onsets(kick, rate, gap=0.09)
    if len(hits) < LIMITS["min_hits"]:
        raise SystemExit(f"only {len(hits)} kick hits found in {name(kick_path)}: is it the kick alone?")
    pairs = []
    for path in lows:
        a, b = same_length(kick, audio[path][1])
        found = {"a": name(kick_path), "b": name(path), "kind": "kick and low part", **at_hits(a, b, rate, hits, LOW)}
        if np.abs(b).max() > 1e-4:
            more = kick_and_bass(b, a, rate, hits)
            found |= {k: more[k] for k in ("kick_strongest_hz", "bass_strongest_hz", "same_band", "kick_rings_ms",
                                           "bass_over_kick_at_hits_db") if k in more}
        pairs.append(found)
    for main, *others in layers:
        own = onsets(audio[main][1], rate, gap=0.09)
        for path in others:
            a, b = same_length(audio[main][1], audio[path][1])
            results = [at_hits(a, b, rate, own, edges) for edges in LAYER_BANDS]
            top = max(r["power_db"] for r in results)
            pairs += [{"a": name(main), "b": name(path), "kind": "layers of one drum", **r} for r in results
                      if r["power_db"] >= top + LIMITS["band_counts_db"]]
    out = {"kick": name(kick_path), "hits": len(hits), "pairs": pairs, "kick_lift_db": None, "limits": LIMITS,
           "not_checked": NOT_CHECKED}
    if mix:
        low = band(audio[mix][1], rate, *LOW)
        lift = [db(np.mean(low[int(h * rate): int((h + 0.06) * rate)] ** 2)) -
                db(np.mean(low[int((h - 0.07) * rate): int((h - 0.01) * rate)] ** 2))
                for h in hits if h > 0.08 and (h + 0.06) * rate < len(low)]
        out["kick_lift_db"] = round(float(np.median(lift)), 1) if lift else None
    return out


def summary(result):
    out = ["# Low end at the kick hits", "", f"{result['hits']} hits of {result['kick']}. 0 dB: unrelated, normal. +3: they "
           "help each other. Below -1.5: they cancel.", ""]
    for p in result["pairs"]:
        line = f"- {p['a']} + {p['b']}, {p['hz']} Hz: **{p['verdict']}**"
        if "change_db" in p:
            line += (f". Now {p['change_db']:+.1f} dB, flipped {p['flipped_db']:+.1f}, best with {p['b']} moved "
                     f"{p['best_shift_ms']:+.1f} ms: {p['shifted_db']:+.1f}. {p['share_cancelling']:.0%} of "
                     f"{p['hits_compared']} hits cancel")
        else:
            line += f" ({p['hits_compared']} of {p['hits']} hits have both at a similar level)"
        if "kick_strongest_hz" in p:
            line += (f". Strongest: kick {p['kick_strongest_hz']} Hz, {p['b']} {p['bass_strongest_hz']} Hz"
                     f"{' (same place)' if p['same_band'] else ''}. Kick rings {p['kick_rings_ms']} ms. {p['b']} is "
                     f"{p['bass_over_kick_at_hits_db']:+.1f} dB against the kick at the hits")
        out.append(line + ".")
    if result["kick_lift_db"] is not None:
        out += ["", f"Kick lift in the mix, 40-120 Hz: {result['kick_lift_db']:+.1f} dB. No right value: compare it with the "
                "last round and with your references."]
    return "\n".join(out + ["", "Not checked:", *(f"- {t}" for t in result["not_checked"])]) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kick", required=True)
    parser.add_argument("--low", action="append", default=[])
    parser.add_argument("--layers", action="append", default=[])
    parser.add_argument("--mix")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out = Path(args.out)
    for path in (out, out.with_suffix(".md")):
        if path.exists():
            raise SystemExit(f"already there, not replaced: {path}")
    result = analyse(args.kick, args.low, [[p.strip() for p in g.split(",")] for g in args.layers], args.mix)
    out.write_text(json.dumps(result, indent=1))
    out.with_suffix(".md").write_text(summary(result))
    print(summary(result))


if __name__ == "__main__":
    main()
