#!/usr/bin/env python3
"""Play drum ideas over the song, on one local page, with the samples of Logic's own kits.

  preview.py PART-A.txt PART-B.txt --map song-map.json --stem "bass=bass.wav" --stem "loop=loop.wav" --out FOLDER

--stem: the song without the new drums, as stems that start at bar 1 (or one bounce of it). A part that says
"without: loop" is played without that stem. Makes FOLDER/index.html, which opens by double-click. Never overwrites.

What the preview is not: Logic. It has the kits' samples and the notes, but no channel strips, room or buses.
How much softer a soft hit is, and grit (a plain overdrive in place of a saturation plug-in), are estimates.
"""
import argparse
import base64
import html
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from math import gcd
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "logic-mix/scripts")]
import drum_part  # noqa: E402
from measure import FFMPEG, loudness  # noqa: E402
from pages import record_levels, with_theme  # noqa: E402

RATE = 44100
TAIL = 3.0         # seconds after the last bar
UNDER = 3.0        # new drums start this many LU below the rest of the song,
PEAK = 1.4         # but never with peaks higher than this times the song's: a few short hits measure as very quiet
HATS = ("hat", "hat_foot", "hat_open")
PAGE = Path(__file__).resolve().parents[1] / "assets/preview_template.html"


def decode(path, *seek):
    """Samples as two rows at RATE."""
    raw = subprocess.run([FFMPEG, "-v", "error", "-nostdin", *seek, "-i", str(path), "-ac", "2", "-ar", str(RATE),
                          "-f", "f32le", "-"], capture_output=True)
    if raw.returncode or not raw.stdout:
        raise SystemExit(f"cannot read {path}: {raw.stderr.decode(errors='replace').strip()[-200:]}")
    return np.frombuffer(raw.stdout, np.float32).reshape(-1, 2).astype(float).T


def one_shot(zone, tune):
    """The samples of one zone, with its own level, a short fade at its end, and tuned by semitones."""
    _, _, gain, first, end, file = zone
    if not Path(file).is_file():
        raise SystemExit(f"the kit's sample is not on this Mac: {file}. Download the kit in Logic's Sound Library first")
    rate = int(subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "stream=sample_rate",
                               "-of", "csv=p=0", file], capture_output=True, text=True, check=True).stdout.split()[0])
    x = decode(file, "-ss", f"{first / rate:.6f}", "-t", f"{(end - first) / rate:.6f}")
    if tune:
        up, down = round(1000 * 2 ** (-tune / 12)), 1000
        x = resample_poly(x, up // gcd(up, down), down // gcd(up, down), axis=1)
    fade = min(x.shape[1], round(0.005 * RATE))
    x[:, x.shape[1] - fade:] *= np.linspace(1, 0, fade)
    return x * 10 ** (gain / 20)


def render(part, seconds):
    """The new drums alone, two rows of `seconds`."""
    total = np.zeros((2, round(seconds * RATE)))
    wanted = {(track, lane, part.kits[track].zone(lane, velocity), part.setting("tune", track, lane, 0))
              for track, hits in part.hits.items() for _, lane, velocity, _, _ in hits}
    with ThreadPoolExecutor(6) as pool:
        shots = dict(zip(wanted, pool.map(lambda w: one_shot(w[2], w[3]), wanted)))
    for track, hits in part.hits.items():
        out, kit = {}, part.kits[track]
        hats = sorted({round(h[0] * 60 / part.bpm * RATE) for h in hits if h[1] in HATS})
        for beat, lane, velocity, _, _ in hits:
            shot = shots[track, lane, kit.zone(lane, velocity), part.setting("tune", track, lane, 0)]
            at = round(beat * 60 / part.bpm * RATE)
            shot = shot[:, : total.shape[1] - at]
            if lane in HATS:  # the next hat closes this one
                after = next((h for h in hats if h > at), None)
                if after and after - at < shot.shape[1]:
                    fade = min(round(0.03 * RATE), shot.shape[1] - (after - at))
                    shot = shot[:, : after - at + fade].copy()
                    shot[:, -fade:] *= np.linspace(1, 0, fade)
            row = out.setdefault(lane, np.zeros_like(total))
            row[:, at: at + shot.shape[1]] += shot * (velocity / 127) ** 2
        for lane, x in out.items():
            grit = part.setting("grit", track, lane, 0)
            if grit:
                before, push = np.sqrt(np.mean(x ** 2)), 10 ** (grit * 3 / 20) / max(np.abs(x).max(), 1e-9)
                x = np.tanh(x * push)
                x *= before / max(np.sqrt(np.mean(x ** 2)), 1e-9)
            total += x * 10 ** (part.setting("level", track, lane, 0) / 20)
    return total


def lufs(x):
    with tempfile.TemporaryDirectory() as folder:
        wavfile.write(f"{folder}/x.wav", RATE, x.T.astype(np.float32))
        return loudness(f"{folder}/x.wav")["integrated_lufs"]


def encode(x):
    with tempfile.TemporaryDirectory() as folder:
        wavfile.write(f"{folder}/x.wav", RATE, x.T.astype(np.float32))
        subprocess.run([FFMPEG, "-v", "error", "-nostdin", "-i", f"{folder}/x.wav", "-c:a", "aac", "-b:a", "192k",
                        f"{folder}/x.m4a"], check=True)
        return base64.b64encode(Path(f"{folder}/x.m4a").read_bytes()).decode()


def mix(parts, stems, seconds, under=UNDER):
    """({name: audio} for the page, notes). One gain for everything, so the song is equally loud with and without drums."""
    size = round(seconds * RATE)
    fitted = {n: np.pad(x[:, :size], ((0, 0), (0, max(0, size - x.shape[1])))) for n, x in stems.items()}
    unknown = {w for p in parts for w in p.without} - set(fitted)
    if unknown:
        raise SystemExit(f'"without" names stems that were not given: {", ".join(sorted(unknown))}')
    leaving = sorted({w for p in parts for w in p.without})
    out = {"song": sum((x for n, x in fitted.items() if n not in leaving), np.zeros((2, size)))}
    out |= {f"stem:{n}": fitted[n] for n in leaving}
    notes = []
    with ThreadPoolExecutor(4) as pool:
        drums = list(pool.map(lambda p: render(p, seconds), parts))
        rest = [out["song"] + sum(out[f"stem:{n}"] for n in leaving if n not in p.without) for p in parts]
        own, bed = list(pool.map(lufs, drums)), list(pool.map(lufs, rest))
    peak = max(np.abs(out["song"] + sum(out[f"stem:{n}"] for n in leaving)).max(), 1e-9)
    for i, part in enumerate(parts):
        if own[i] is None or bed[i] is None:
            notes.append(f"{part.idea}: too quiet to measure, so its level is not matched")
        else:
            loud, high = 10 ** ((bed[i] - under - own[i]) / 20), PEAK * np.abs(rest[i]).max() / np.abs(drums[i]).max()
            drums[i] = drums[i] * min(loud, high)
        out[f"drums:{i}"] = drums[i]
        peak = max(peak, np.abs(rest[i] + drums[i] * 10 ** (6 / 20)).max())  # the slider goes up to +6 dB
    return {name: x * min(1.0, 0.95 / peak) for name, x in out.items()}, notes


def levels(x):
    with tempfile.TemporaryDirectory() as folder:
        wavfile.write(f"{folder}/x.wav", RATE, x.T.astype(np.float32))
        return record_levels(f"{folder}/x.wav")


def picture(part):
    """For the page: each pattern as a grid, and where it is played."""
    grids = []
    for name, pattern in part.patterns.items():
        rows = [{"lane": label, "marks": (row * (pattern["bars"] * pattern["steps"] // len(row) + 1))
                 [: pattern["bars"] * pattern["steps"]], "own": pattern["bars"] * pattern["steps"] % len(row) != 0}
                for label, row in pattern["rows"]]
        where = drum_part.spans([b for b in range(1, part.bars + 1) if name in {n for _, n in drum_part.heard(part, b)}])
        grids.append({"name": name, "bars": pattern["bars"], "steps": pattern["steps"], "rows": rows, "where": where})
    return grids


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("parts", nargs="+")
    parser.add_argument("--map", required=True)
    parser.add_argument("--stem", action="append", required=True)
    parser.add_argument("--title", default="Drum ideas")
    parser.add_argument("--under", type=float, default=UNDER, help="LU the new drums start below the rest of the song")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    page = Path(args.out) / "index.html"
    if page.exists():
        raise SystemExit(f"already there, nothing written: {page}")
    song = json.loads(Path(args.map).read_text())
    parts = [drum_part.read(Path(p).read_text()) for p in args.parts]
    facts = [drum_part.report(p, song) for p in parts]
    names = [s.partition("=")[0] for s in args.stem]
    if any(not s.partition("=")[2] for s in args.stem) or len(set(names)) != len(names):
        raise SystemExit("each --stem needs its own name: --stem \"bass=bass.wav\"")
    files = dict(s.split("=", 1) for s in args.stem)
    with ThreadPoolExecutor(4) as pool:
        stems = dict(zip(files, pool.map(decode, files.values())))
    bar = song["metre"][0] * 4 / song["metre"][1] * 60 / song["bpm"]
    sounds, notes = mix(parts, stems, song["bars"] * bar + TAIL, args.under)
    absent = [p["name"] for p in song["parts"] if p["name"] not in files]
    if absent:
        notes.append(f"No stem is named {', '.join(absent)}. If it is not inside another stem, you do not hear it here")
    data = {"title": args.title, "bar": bar, "bars": song["bars"], "sections": song["sections"], "notes": notes,
            "ideas": [{"name": p.idea, "about": p.about, "without": p.without, "facts": f[1:], "grids": picture(p),
                       "sounds": [f"{t}: {w}" for t, w in p.sounds], "settings": {k: v for k, v in p.settings.items() if v},
                       "kits": {t: k.name for t, k in p.kits.items()}} for p, f in zip(parts, facts)]}
    with ThreadPoolExecutor(4) as pool:
        audio = dict(zip(sounds, pool.map(encode, sounds.values())))
    data["env"] = levels(sum(x for name, x in sounds.items() if not name.startswith("drums:")))  # the song as it is
    text = with_theme(PAGE.read_text()).replace("__TITLE__", html.escape(args.title))
    for mark, value in (("__DATA__", data), ("__AUDIO__", audio)):
        text = text.replace(mark, json.dumps(value).replace("</", "<\\/"))
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(text)
    print(f"page: {page} ({page.stat().st_size / 1e6:.0f} MB)")
    print("\n".join(notes))


if __name__ == "__main__":
    main()
