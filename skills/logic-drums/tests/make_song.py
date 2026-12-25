"""A made-up song: bass and chords as MIDI and audio, and drums built from plain noise and sines. The truth is written
here as steps, never taken from the scripts under test."""
import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

HERE = Path(__file__).resolve()
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE.parents[1] / "scripts"), str(HERE.parents[2] / "logic-record/tests"), str(HERE.parents[2] / "logic-record/scripts")]

import kits  # noqa: E402
from make_synth import write_midi  # noqa: E402

RATE = 48000


def steps(row, per_beat=4):
    """The beats of a row such as "x...x..." """
    return [i / per_beat for i, mark in enumerate(row.replace(" ", "").replace("|", "")) if mark != "."]


def drum(kind, seed=0):
    rng, t = np.random.default_rng(seed), np.arange(int(0.4 * RATE)) / RATE
    noise = rng.normal(size=len(t))
    if kind == "kick":
        return np.sin(2 * np.pi * (52 * t + 4 * (1 - np.exp(-t * 35)))) * np.exp(-t * 11) + 0.1 * noise * np.exp(-t * 400)
    if kind == "snare":
        band = sosfilt(butter(2, [350, 7000], "band", fs=RATE, output="sos"), noise)
        return 0.6 * band * np.exp(-t * 22) + 0.4 * np.sin(2 * np.pi * 210 * t) * np.exp(-t * 30)
    return 0.5 * sosfilt(butter(4, 7500, "high", fs=RATE, output="sos"), noise) * np.exp(-t * 60)


def drums(rows, bpm, seconds, swing=0.0, late_ms=0.0, wobble_ms=0.0, seed=0):
    """rows: {kind: row of steps for the whole song}. swing: how late the off sixteenths are, in beats."""
    out, rng = np.zeros(int(seconds * RATE)), np.random.default_rng(seed)
    for kind, row in rows.items():
        for beat in steps(row):
            odd = round(beat * 4) % 2
            at = max(0, int(((beat + swing * odd) * 60 / bpm + (late_ms + rng.normal() * wobble_ms) / 1000) * RATE))
            hit = drum(kind, rng.integers(1000)) * rng.uniform(0.75, 1)
            if at < len(out):
                out[at: at + len(hit)] += hit[: len(out) - at]
    return 0.4 * out


def tone(notes, bpm, seconds, level=0.2):
    """notes: (start beat, end beat, pitch)"""
    out = np.zeros(int(seconds * RATE))
    for a, b, pitch in notes:
        t = np.arange(int((b - a) * 60 / bpm * RATE)) / RATE
        f = 440 * 2 ** ((pitch - 69) / 12)
        wave = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 6)) * np.minimum(1, t / 0.004) * np.exp(-t * 2)
        at = int(a * 60 / bpm * RATE)
        out[at: at + len(wave)] += (wave * np.minimum(1, (t[-1] - t) / 0.02))[: len(out) - at]
    return level * out


def write(path, x):
    wavfile.write(path, RATE, np.asarray(x, np.float32).T)
    return str(path)


def toy_kit(folder, name="toy", acoustic=False):
    """A kit made of the drums above, so that tests do not need Logic's library."""
    Path(folder).mkdir(exist_ok=True)
    table = kits.ACOUSTIC_LANES if acoustic else kits.MACHINE_LANES
    lanes = {}
    for lane, (note, _, _) in table.items():
        kind = "kick" if "kick" in lane else "hat" if lane.startswith(("hat", "crash", "ride")) else "snare"
        path = write(Path(folder) / f"{kind}.wav", drum(kind) * 0.5)
        lanes[lane] = (note, [(0, 127, 0, 0, int(0.4 * RATE), path)])
    return kits.Kit(name, lanes, acoustic)
