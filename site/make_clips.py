# /// script
# dependencies = ["numpy", "scipy"]
# ///
"""The listening examples of the website: a made-up song and three comparisons. uv run site/make_clips.py

Everything is computed here. No Logic, no samples, no song of anybody's. Each before/after pair is brought to the same
loudness, so that louder does not win; in the drum example the song itself keeps its level.
"""
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, sosfilt

OUT = Path(__file__).parent / "public/listen"
RATE, BPM, BARS = 48000, 104, 8
STEP = 60 / BPM / 4
N = int((BARS * 16 * STEP + 1.2) * RATE)
rng = np.random.default_rng(4)


def low(x, hz, order=2): return sosfilt(butter(order, hz, "low", fs=RATE, output="sos"), x)
def high(x, hz, order=2): return sosfilt(butter(order, hz, "high", fs=RATE, output="sos"), x)
def band(x, a, b): return sosfilt(butter(2, [a, b], "band", fs=RATE, output="sos"), x)
def hz(n): return 110 * 2 ** (n / 12)


def saw(f, t):
    """A band-limited saw: only partials below 16 kHz, so nothing folds back."""
    return sum(np.sin(2 * np.pi * f * k * t + k) / k for k in range(1, int(min(60, 16000 / f)) + 1)) * 0.6


def lay(hits):
    out = np.zeros(N)
    for step, sound in hits:
        at = int(step * STEP * RATE)
        part = sound[: max(0, N - at)]
        out[at: at + len(part)] += part
    return out


def shape(length, attack=.004, fall=6.0):
    t = np.arange(int(length * RATE)) / RATE
    return t, np.minimum(1, t / attack) * np.exp(-t * fall) * np.minimum(1, (length - t) / .015)


def kick(v=1.0):
    t, e = shape(.42, .001, 9)
    return v * np.tanh(1.6 * np.sin(2 * np.pi * (47 * t + 5.2 * (1 - np.exp(-t * 32)))) * e)


def snare(v=1.0):
    t, e = shape(.32, .001, 15)
    return v * (band(rng.normal(size=len(t)), 500, 8500) * .55 + .5 * np.sin(2 * np.pi * 188 * t) * np.exp(-t * 14)) * e


def hat(v=1.0, long=False):
    t, e = shape(.3 if long else .09, .001, 11 if long else 55)
    return v * high(rng.normal(size=len(t)), 7500, 4) * e * .5


def metal(v=1.0):
    t, e = shape(.5, .001, 8)
    return v * sum(np.sin(2 * np.pi * f * t) for f in (311, 517, 893, 1327, 2210)) * e * .22


ROOTS = [0, 0, -4, -2]  # one per bar: A, A, F, G


def song():
    bass, synth, pad, lead = [], [], [], []
    for bar in range(BARS):
        root, at = ROOTS[bar % 4], bar * 16
        for s in (0, 2, 5, 6, 8, 10, 13, 14):
            t, e = shape(.24, .004, 5)
            bass.append((at + s, low(saw(hz(root - 12), t), 750) * e + .5 * np.sin(2 * np.pi * hz(root - 12) * t) * e))
        for s in range(16):
            t, e = shape(.17, .003, 12)
            f = hz(root + [12, 19, 24, 27 if root in (0, -4) else 28, 24, 19, 22, 19][s % 8])
            synth.append((at + s, low(saw(f, t) + .7 * saw(f * 1.007, t), 3800) * e))
        t = np.arange(int(16 * STEP * RATE * 1.05)) / RATE
        swell = np.minimum(1, t / .5) * np.minimum(1, (t[-1] - t) / .25)
        third = 3 if root == 0 else 4
        pad.append((at, low(sum(saw(hz(root + k) * d, t) for k in (0, third, 7, 12) for d in (.997, 1.003)), 1300) * swell * .25))
    tune = [(0, 12, 6), (6, 15, 2), (8, 14, 4), (12, 10, 4), (16, 8, 6), (22, 12, 2), (24, 10, 8)]
    for start in (32, 64, 96):  # bars 3-8
        for s, n, length in tune:
            if start + s < BARS * 16:
                t, e = shape(length * STEP, .015, 1.6)
                wobble = 1 + .004 * np.sin(2 * np.pi * 5.2 * t) * np.minimum(1, t / .3)
                phase = 2 * np.pi * np.cumsum(hz(n + 12) * wobble) / RATE
                lead.append((start + s, low(sum(np.sin(phase * k) / k for k in (1, 3, 5, 7, 9)), 3200) * e))
    return {"bass": lay(bass), "synth": lay(synth), "pad": lay(pad), "lead": lay(lead)}


def beat(rows, bars=range(BARS)):
    """rows: {sound: 32 steps, a digit is how hard}"""
    out = {}
    for name, row in rows.items():
        make = {"kick": kick, "snare": snare, "hat": hat, "open": lambda v: hat(v, True), "metal": metal}[name]
        out[name] = lay([(bar * 16 + s, make(int(c) / 9)) for bar in bars for s in range(16)
                         if (c := row.replace(" ", "")[(bar % 2) * 16 + s]) != "."])
    return out


PLAIN = {"kick": "9.....8...7..... 9.....8...78....", "snare": "....9.......9... ....9.......9..4", "hat": "5.3.5.3.5.3.5.33 5.3.5.3.5.3.5.33"}
IDEA_1 = {"kick": "9....98...9..... 9....98...9..97.", "snare": "....9.......9... ....9..3....9...", "hat": "6.4.6.4.6.4.6.4. 6.4.6.4.6.4.6...", "open": "................ ..............7."}
IDEA_2 = {"kick": "9.....7..9...... 9.....7..9....6.", "snare": "........9....... ........9.....45", "metal": "..5.......4..... ..5.......4..6..", "hat": "...3...3...3...3 ...3...3...3...3"}


def place(x, db, pan=0.0):
    """Equal-power pan, -1 left to 1 right."""
    a = (pan + 1) * np.pi / 4
    return 10 ** (db / 20) * np.sqrt(2) * np.stack([x * np.cos(a), x * np.sin(a)])


def room(x, seconds=1.1):
    t = np.arange(int(seconds * RATE)) / RATE
    tail = np.stack([low(high(rng.normal(size=len(t)), 300), 5000) for _ in range(2)]) * np.exp(-t * 6) * .03
    return np.stack([fftconvolve(x[c], tail[c])[:N] for c in range(2)])


def limit(x, ceiling=.84):
    """A look-ahead limiter: the gain falls before the peak arrives and recovers slowly."""
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    peak = maximum_filter1d(np.abs(x).max(axis=0), 480)
    gain = np.minimum(1, ceiling / np.maximum(peak, 1e-9))
    return x * uniform_filter1d(-maximum_filter1d(-gain, 1), 480)


def master(x):
    x = x - .22 * np.stack([band(c, 220, 420) for c in x])           # less mud
    x = x + .22 * np.stack([high(c, 7000) for c in x])               # air
    x = x + .18 * np.stack([low(c, 90) for c in x])                  # weight
    level = np.sqrt(np.maximum(low((x ** 2).mean(axis=0), 6, 1), 1e-9))
    x = x * np.minimum(1, (.13 / level) ** .25)                      # gentle compression
    x = np.tanh(.9 * x / np.abs(x).max()) / .9               # a little dirt
    return limit(x * 1.25)


def lufs(x):
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        wavfile.write(f.name, RATE, x.T.astype(np.float32))
        said = subprocess.run(["ffmpeg", "-nostdin", "-i", f.name, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", said)[-1])


def save(clips):
    """The clips of one example, all at the level given with them."""
    for name, x in clips.items():
        fade = np.ones(N); fade[-int(.6 * RATE):] = np.linspace(1, 0, int(.6 * RATE))
        with tempfile.NamedTemporaryFile(suffix=".wav") as f:
            wavfile.write(f.name, RATE, (x * fade).T.astype(np.float32))
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", f.name, "-map_metadata", "-1", "-b:a", "160k", OUT / f"{name}.mp3"], check=True)
        print(f"{name}: {lufs(x):.1f} LUFS, peak {20 * np.log10(np.abs(x).max()):.1f} dBFS")


def same_loudness(pair):
    levels = {k: lufs(x) for k, x in pair.items()}
    room_left = min(-1 - 20 * np.log10(np.abs(x).max()) + levels[k] for k, x in pair.items())
    target = min(-16.0, room_left)  # peaks stay below -1 dBFS in both
    return {k: x * 10 ** ((target - levels[k]) / 20) for k, x in pair.items()}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    parts, plain = song(), beat(PLAIN)
    rough = sum([place(parts["bass"], -10), place(parts["synth"], -7), place(parts["pad"], -11), place(parts["lead"], -24),
                 place(plain["kick"], -13), place(plain["snare"], -14), place(plain["hat"], -8)])
    lead = place(parts["lead"], -10)
    mixed = sum([place(parts["bass"], -12), place(parts["synth"], -20, -.55), place(high(parts["pad"], 180), -17, .35), lead,
                 room(lead + place(plain["snare"], -14)), place(plain["kick"], -6), place(plain["snare"], -8), place(plain["hat"], -16, .3)])
    save(same_loudness({"mix-before": rough, "mix-after": mixed}))

    without = sum([place(parts["bass"], -12), place(parts["synth"], -19, -.55), place(high(parts["pad"], 180), -16, .35), lead, room(lead)])
    versions = {"drums-without": without}
    for name, rows in (("drums-idea-1", IDEA_1), ("drums-idea-2", IDEA_2)):
        kit = beat(rows)
        hits = sum(place(x, {"kick": -6, "snare": -8, "metal": -13}.get(k, -16), {"hat": .3, "metal": -.4, "open": .3}.get(k, 0)) for k, x in kit.items())
        versions[name] = without + hits + room(place(kit["snare"], -12))
    gain = min(.88 / np.abs(x).max() for x in versions.values())
    save({k: x * gain for k, x in versions.items()})

    save(same_loudness({"master-before": mixed, "master-after": master(mixed / np.abs(mixed).max())}))


if __name__ == "__main__":
    main()
