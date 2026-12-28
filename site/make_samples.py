# /// script
# dependencies = ["numpy", "scipy"]
# ///
"""The sample pages of the website: one of each kind a skill makes, with made-up songs. uv run site/make_samples.py

Every sound and number is computed here (no Logic, no Logic samples, no song of anybody's) and each page is built by the
builder a session uses. Writes site/public/samples/<kind>/, replacing what this script made before.
"""
import contextlib
import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE.parent / "skills" / s / "scripts") for s in ("logic-mix", "logic-drums")] + [str(HERE)]

import build_review  # noqa: E402
import kits  # noqa: E402
import pages  # noqa: E402
import preview  # noqa: E402
from make_clips import band, hat, high, hz, kick, low, saw, shape, snare  # noqa: E402

OUT = HERE / "public/samples"
RATE = 48000                                                         # make_clips' rate, which its drums are made at
rng = np.random.default_rng(7)


def lay(seconds, hits):
    """hits: (second, sound)."""
    out = np.zeros(round(seconds * RATE))
    for at, sound in hits:
        i = round(at * RATE)
        out[i:i + len(sound)] += sound[:max(0, len(out) - i)]
    return out


def note(n, length, cut=1500, fall=2.0):
    t, e = shape(length, .005, fall)
    return low(saw(hz(n), t), cut) * e


ROOTS = [0, -4, 3, -2]


def parts(bars, bpm):
    """A small band, one mono track each, `bars` long."""
    beat, seconds = 60 / bpm, bars * 4 * 60 / bpm
    every = lambda per_bar, make: lay(seconds, [(bar * 4 * beat + p * beat, make(bar, p)) for bar in range(bars) for p in per_bar])
    return {
        "kick": every((0, 2, 2.5), lambda b, p: kick(.8)),
        "snare": every((1, 3), lambda b, p: snare(.7)),
        "hat": every([i / 2 for i in range(8)], lambda b, p: hat(.6 if p % 1 else .9)),
        "bass": every([i / 2 for i in range(8)], lambda b, p: note(ROOTS[b % 4] - 12, beat * .48, 700, 4)),
        "guitar": every((0, 1.5, 3), lambda b, p: note(ROOTS[b % 4] + 12, beat * 1.2, 3000) + note(ROOTS[b % 4] + 19, beat * 1.2, 3000)),
        "pad": every((0,), lambda b, p: sum(note(ROOTS[b % 4] + k, beat * 4, 1200, .2) for k in (0, 3, 7)) * .5),
        "lead": every((0, .75, 2, 3), lambda b, p: note(ROOTS[b % 4] + [24, 27, 31, 26][int(p)], beat * .7, 3500, 3)),
    }


def stereo(left, right=None):
    return np.stack([left, left if right is None else right], 1)


def write(path, x):
    """16 bit at 48 kHz; x is mono or (frames, 2)."""
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1 if x.ndim == 1 else 2), w.setsampwidth(2), w.setframerate(RATE)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return path


def level(x, peak=.8):
    return x * peak / np.abs(x).max()


def as_json(path, doc):
    path.write_text(json.dumps(doc))
    return path


def off_this_mac(text):
    """The sample is on a website, so the line saying the page stays on your Mac goes."""
    claim = "This page and its audio stay on this Mac. "
    assert claim in text
    return text.replace(claim, "")


# ---------------------------------------------------------------- song read: "Paper Lanterns"

def song_read(work, out):
    bpm = 100
    bar = 4 * 60 / bpm
    plan = [("intro", 4, ["pad"]), ("groove", 6, ["kick", "snare", "hat", "bass", "guitar", "pad"]),
            ("build", 4, ["snare", "hat", "guitar", "pad", "lead"]), ("drop", 6, ["kick", "snare", "hat", "bass", "guitar", "pad", "lead"]),
            ("break", 4, ["bass", "pad"]), ("outro", 4, ["pad", "guitar"])]
    total = sum(n for _, n, _ in plan)
    band_ = parts(total, bpm)
    gain = {"kick": .8, "snare": .5, "hat": .25, "bass": .45, "guitar": .22, "pad": .16, "lead": .25}
    mix, first, spans = np.zeros((len(band_["kick"]), 2)), 0, []
    for role, count, playing in plan:
        i, j = round(first * bar * RATE), round((first + count) * bar * RATE)
        for name in playing:
            x = band_[name][i:j] * gain[name]
            late = np.r_[np.zeros(round(.013 * RATE)), x[:-round(.013 * RATE)]]
            if name == "guitar":                                     # wide: the right side a little late
                mix[i:j] += stereo(x * 1.2, late * .8)
            elif name == "pad" and role in ("break", "build"):       # the two sides against each other: cancels in mono
                mix[i:j] += stereo(x * 1.6, -x * 1.1 if role == "break" else late * 1.4)
            elif name == "pad":
                mix[i:j] += stereo(x, late)
            elif name == "lead":
                mix[i:j] += stereo(x * .5, x * 1.3)                  # off to the right
            else:
                mix[i:j] += stereo(x)
        spans.append((role, first, count))
        first += count
    audio = write(work / "paper-lanterns.wav", level(mix, .9))
    x = level(mix, .9)
    rms = lambda y: float(np.sqrt(np.mean(y ** 2)))
    cut = lambda f, n: x[round(f * bar * RATE):round((f + n) * bar * RATE)]
    loud = max(rms(cut(f, n)) for _, f, n in spans)
    typical = np.median([rms(high(cut(b, 1).mean(1), 4000)) / max(rms(cut(b, 1)), 1e-9) for b in range(total)])
    sections = [{"index": i, "start_s": f * bar, "end_s": (f + n) * bar, "start_bar": f + 1, "end_bar": f + n, "role": role,
                 "loudness_rel": round(rms(cut(f, n)) / loud, 3),
                 "density": float({"intro": 1, "groove": 11, "build": 10, "drop": 14, "break": 4, "outro": 3}[role]),
                 "brightness": round(float(20 * np.log10(max(rms(high(cut(f, n).mean(1), 4000)) / rms(cut(f, n)), 1e-4) / typical)), 1),
                 "low_end": round((rms(low(cut(f, n).mean(1), 150)) / max(rms(cut(f, n).mean(1)), 1e-9)) ** 2, 2) % 1,
                 "vocal": None, "direction": {"build": "rising", "outro": "falling"}.get(role, "holding"),
                 "power_change": 0.0, "repeats_section": None} for i, (role, f, n) in enumerate(spans)]
    powers = [rms(cut(b, 1)) for b in range(total)]
    song = {"input": {"path": audio.name, "sha256": hashlib.sha256(audio.read_bytes()).hexdigest(), "duration_s": total * bar},
            "grid": {"bpm": float(bpm), "bar1_s": 0.0, "meter": 4, "ambiguous": False, "downbeat_flagged": False,
                     "check": {"verdict": "ok"}, "phrase_check": {"verdict": "ok", "offset_bars": 0}},
            "sections": sections, "bars": [{"bar": b + 1, "start": b * bar} for b in range(total)],
            "strength": [{"bar": b + 1, "power": round(p / max(powers), 3)} for b, p in enumerate(powers)], "unknowns": []}
    pages.main(["song-read", "--song", str(as_json(work / "song.json", song)), "--audio", str(audio), "--out", str(out),
                "--title", "Paper Lanterns (demo)"])


# ---------------------------------------------------------------- mix review: "Cold Harbor Radio"

def review(work, out):
    bars = 10
    band_ = parts(bars, 120)
    drums = band_["kick"] * .8 + band_["snare"] * .5 + band_["hat"] * .25
    stems = {"drums": stereo(drums), "bass": stereo(band_["bass"] * .6), "guitar": stereo(band_["guitar"] * .35, band_["guitar"] * .15),
             "pad": stereo(band_["pad"] * .12, band_["pad"] * .2), "lead": stereo(band_["lead"] * .2)}
    stems["lead"][:4 * 2 * RATE] = 0
    scale = .7 / np.abs(sum(stems.values())).max()
    (work / "stems").mkdir()
    for name, x in stems.items():
        write(work / "stems" / f"{name}.wav", x * scale)
    write(work / "round-0.wav", sum(x * scale for x in stems.values()))
    chorus = [{"bars": [5, 11], "label": "Where the lead plays"}]
    content = {
        "song": "Cold Harbor Radio", "subtitle": "A made-up song, to show the page", "feeling": "Cold, but it should still move",
        "status": "A sample: nothing here is a real mix, and nobody is waiting for an answer.",
        "sections_note": "The sections are invented too.", "tempo": 120, "beats_per_bar": 4, "end_bar": bars, "output_gain_db": 0,
        "sections": [{"id": "1", "name": "Verse", "bars": [1, 5]}, {"id": "2", "name": "Chorus", "bars": [5, 11]}],
        "people": [
            {"name": "Producer", "role": "Feel and arrangement", "notes": [
                {"title": "The lead has to arrive", "md": "When it enters at bar 5 the guitar is still in its way. **Make room** and it will feel like a new place.", "plays": chorus, "tracks": ["lead", "guitar"]}]},
            {"name": "Mix engineer", "role": "Levels and placement", "notes": [
                {"title": "Guitar down, bass steady", "md": "- Guitar down 3 dB.\n- Leave the bass where it is until the guitar has moved.", "plays": chorus, "tracks": ["guitar", "bass"]}]}],
        "plan": [{"id": "1", "track": "guitar", "current": "0 dB", "new": "-3 dB", "reason": "It covers the lead from bar 5.",
                  "check": "The lead's first note is clear without turning it up.", "plays": chorus, "tracks": ["guitar", "lead"], "versions": []},
                 {"id": "2", "track": "pad", "current": "0 dB", "new": "out until bar 5", "reason": "The verse has more room without it.",
                  "check": "The chorus feels wider than the verse.", "plays": [{"bars": [1, 5], "label": "The verse"}], "tracks": ["pad"], "versions": []}],
        "questions": [{"id": "q1", "who": "Producer", "text": "Should the verse feel small on purpose?", "plays": [{"bars": [1, 5], "label": "The verse"}], "tracks": []}],
        "path": {"stages": [{"id": "a", "title": "Make room", "note": "In this order"}],
                 "steps": [
                     {"id": "A", "num": "1", "stage": "a", "title": "Turn the guitar down", "do": "Compare as is with the change.", "where": "page",
                      "decides": "Whether the lead has room.", "bars": [[5, 11]], "plays": [{"bars": [5, 11], "label": "The chorus", "preview": "guitar"}],
                      "tracks": ["guitar"], "answers": [{"value": "yes", "label": "Yes", "change": True}, {"value": "no", "label": "No"}, {"value": "unsure", "label": "Unsure"}], "links": [{"row": "1", "label": "The change"}]},
                     {"id": "B", "num": "2", "stage": "a", "title": "Leave the pad out of the verse", "do": "Listen to the verse both ways.", "where": "page",
                      "decides": "How big the chorus feels.", "bars": [[1, 5]], "plays": [{"bars": [1, 5], "label": "The verse", "preview": "pad"}],
                      "tracks": ["pad"], "answers": [{"value": "yes", "label": "Yes", "change": True}, {"value": "no", "label": "No"}, {"value": "unsure", "label": "Unsure"}], "links": [{"row": "2", "label": "The change"}]}],
                 "relations": [], "pressure": [{"bar": 5, "label": "Lead enters"}]},
        "previews": [{"id": "guitar", "label": "Guitar down 3 dB", "bars": [5, 11], "changes": [{"track": "guitar", "gain_db": -3}]},
                     {"id": "pad", "label": "No pad in the verse", "bars": [1, 5], "changes": [{"track": "pad", "remove": True}]}]}
    as_json(work / "review-0.json", content)
    argv, sys.argv = sys.argv, ["build_review.py", str(work)]
    try:
        build_review.main()
    finally:
        sys.argv = argv
    shutil.copytree(work / "review-0", out)
    (out / "preview-checks.json").unlink()
    page = out / "index.html"                                         # no export button: the zip is not on the site
    text, found = re.subn(r'"export":\{[^{}]*\}', '"export":null', page.read_text())
    assert found == 1
    page.write_text(off_this_mac(text))


# ---------------------------------------------------------------- drum preview: "Glass Orchard"

PART = """idea: {name}
about: {about}
without: {without}
bpm: 100
metre: 4/4
bars: 8
track m = toy
[verse] 1 bar, 16 steps
{verse}
[chorus] 1 bar, 16 steps
{chorus}
play
1-4 verse
5-8 chorus
"""
IDEAS = [
    ("Straight and dry", "Keeps the loop and adds weight under it.", "nothing",
     "m.kick X.......x.x.....\nm.snare ....X.......X...", "m.kick X.....x.x.x.....\nm.snare ....X.......X...\nm.hat x.x.x.x.x.x.x.x."),
    ("Half time, no loop", "Drops the loop and leaves air until the chorus.", "loop",
     "m.kick X..............x\nm.snare ........X.......\nm.hat x...x...x...x...", "m.kick X.....x...x.....\nm.snare ........X.......\nm.hat xxxxxxxxxxxxxxxx"),
]


def drum_preview(work, out):
    lanes = {}
    for lane, make in (("kick", kick), ("snare", snare), ("hat", hat)):
        x = make(.7)
        lanes[lane] = (36, [(0, 127, 0, 0, len(x), str(write(work / f"{lane}.wav", x)))])
    kits.load = lambda name: kits.Kit("synthesised for this sample", lanes, False)       # no Logic sample is published
    band_ = parts(8, 100)
    write(work / "bass.wav", band_["bass"] * .4)
    write(work / "guitar.wav", band_["guitar"] * .2 + band_["pad"] * .1)
    write(work / "loop.wav", band_["hat"] * .25)
    files = []
    for i, (name, about, without, verse, chorus) in enumerate(IDEAS):
        files.append(work / f"{i}.txt")
        files[-1].write_text(PART.format(name=name, about=about, without=without, verse=verse, chorus=chorus))
    song = {"bars": 8, "bpm": 100, "metre": [4, 4], "parts": [{"name": n, "steps": 16, "lanes": {}} for n in ("bass", "guitar", "loop")],
            "sections": [{"name": "Verse", "first": 1, "last": 4}, {"name": "Chorus", "first": 5, "last": 8}]}
    preview.main([*map(str, files), "--map", str(as_json(work / "map.json", song)), "--title", "Glass Orchard (demo)", "--out", str(out),
                  *[a for n in ("bass", "guitar", "loop") for a in ("--stem", f"{n}={work / n}.wav")]])
    page = out / "index.html"
    text, claim = page.read_text(), "It plays the real samples of Logic's kits, but without"
    assert claim in text
    page.write_text(off_this_mac(text.replace(claim, "This sample is made up and plays synthesised drums. On your song it plays the samples of Logic's own kits, but still without")))


# ---------------------------------------------------------------- the three listening pages

def blind_check(work, out):
    pitches, clips = [0, 0, -4, 3, -2, 0, -4, 3], []
    hits = []
    for i, n in enumerate(pitches):
        wrong = {2: ("level", 2.3), 5: ("tuning", 1.0)}.get(i)
        t, e = shape(.55, .004, 4)
        f = hz(n - 12) * (1.03 if wrong and wrong[0] == "tuning" else 1)
        hits.append((.6 * i, low(saw(f, t), 700) * e * (wrong[1] if wrong and wrong[0] == "level" else 1)))
        clips.append({"at": .6 * i + .001, "key": {"planted": wrong[0] if wrong else "nothing"}})
    write(work / "bass.wav", level(lay(.6 * len(pitches) + 1, hits), .8))
    doc = {"title": "Tin Satellite, bass", "intro": "A made-up bass line of a made-up song, Tin Satellite. Some notes were made wrong on purpose.",
           "audio": "bass.wav", "before": .6, "after": 1.15, "clips": clips}
    pages.main(["blind-check", "--data", str(as_json(work / "d.json", doc)), "--out", str(out)])
    (out / "key.json").unlink()                                      # the key stays with whoever asked


def compare(work, out):
    band_ = parts(8, 120)
    rest = band_["kick"] * .7 + band_["snare"] * .4 + band_["hat"] * .2 + band_["guitar"] * .2 + band_["pad"] * .1
    bass = band_["bass"] * .5
    versions = []
    for name, key, x in (("as now", "now", bass), ("forward", "forward", bass + band(bass, 500, 1800) * 2.5),
                         ("driven", "driven", np.tanh(bass * 6) / 5)):
        files = {"in the song": f"{key}-song.wav", "bass alone": f"{key}-bass.wav"}
        write(work / files["in the song"], (rest + x) * .5)
        write(work / files["bass alone"], x * .9)
        versions.append({"name": name, "audio": files})
    doc = {"title": "Night Ferry, bass tone", "intro": "A made-up song. Three tones for one bass line; switch while it plays.",
           "bpm": 120, "bars": [1, 8], "loop": True, "views": ["in the song", "bass alone"], "jumps": {"Bar 1": 1, "Bar 5": 5},
           "questions": ["Most energy", "Keep", "Worst"], "versions": versions}
    pages.main(["compare", "--data", str(as_json(work / "d.json", doc)), "--out", str(out)])


def ideas(work, out):
    band_ = parts(12, 110)
    gain = {"kick": .7, "snare": .45, "hat": .2, "bass": .45, "guitar": .2, "pad": .12, "lead": .2}
    bar = 4 * 60 / 110
    now = sum(band_[n] * g for n, g in gain.items() if n != "lead")
    drop = now.copy()
    drop[round(4 * bar * RATE):round(8 * bar * RATE)] -= (band_["kick"] * .7 + band_["snare"] * .45)[round(4 * bar * RATE):round(8 * bar * RATE)]
    tune = now + band_["lead"] * gain["lead"]
    scale = .85 / max(np.abs(x).max() for x in (now, drop, tune))
    for name, x in (("now", now), ("drop", drop), ("tune", tune)):
        write(work / f"{name}.wav", x * scale)
    doc = {"title": "Salt Meadow, ideas", "intro": "A made-up song. Switch between as now and idea while it plays.", "bpm": 110, "now": "now.wav",
           "ideas": [{"title": "The drums stop for four bars", "who": "Arranger", "why": "Does the return at bar 9 feel like a floor coming back?", "bars": [3, 10], "audio": "drop.wav"},
                     {"title": "A tune over the last part", "who": "Consultant", "why": "Is something to sing missing, or is the space the point?", "bars": [7, 12], "audio": "tune.wav"}]}
    pages.main(["ideas", "--data", str(as_json(work / "d.json", doc)), "--out", str(out)])


SAMPLES = {"song-read": song_read, "review": review, "drum-preview": drum_preview, "blind-check": blind_check,
           "compare": compare, "ideas": ideas}


def main():
    for kind, make in SAMPLES.items():
        with tempfile.TemporaryDirectory() as folder:
            work, made = Path(folder) / "work", Path(folder) / "made"
            work.mkdir()
            with contextlib.redirect_stdout(io.StringIO()):
                make(work, made)
            shutil.rmtree(OUT / kind, ignore_errors=True)            # only what this script made before
            OUT.mkdir(parents=True, exist_ok=True)
            shutil.move(made, OUT / kind)
        print(f"{kind}: {sum(f.stat().st_size for f in (OUT / kind).rglob('*') if f.is_file()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
