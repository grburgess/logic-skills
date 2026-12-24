"""Made-up bass and kick with planted faults. The planted values come from here, never from the detector."""
import numpy as np
from scipy.io import wavfile

RATE = 48000
E1, G1, A1, D2 = 41.203, 48.999, 55.0, 73.416  # Hz
LINE = [E1, E1, G1, A1, E1, D2, A1, G1]


def pluck(f, length, rng, cents=0.0, bright=1.0, phase=None, lows=0.0):
    t = np.arange(int(length * RATE)) / RATE
    f = f * 2 ** (cents / 1200)
    out = np.zeros_like(t)
    for k in range(1, 25):
        a = (1.0 if k == 1 else 0.9 if k == 2 else 1.3 / k) * (1 if k <= 3 else bright)
        a *= 10 ** (lows / 20) if k <= 2 else 1
        p = rng.uniform(0, 2 * np.pi) if phase is None else phase
        out += a * np.sin(2 * np.pi * f * k * t + p) * np.exp(-t * (1.2 + 0.5 * k))
    pick = rng.normal(size=int(0.004 * RATE)) * np.linspace(1, 0, int(0.004 * RATE)) * 0.25 * bright
    out[: len(pick)] += pick
    fade = int(0.012 * RATE)
    out[:48] *= np.linspace(0, 1, 48)
    out[-fade:] *= np.linspace(1, 0, fade)
    return 0.2 * out


def line(seed=0, bars=8, bpm=100, behind=0.0, late=None, cents=None, gain=None, boom=None, bright=1.0, jitter=0.0025,
         pitches=LINE, phase=None, held=0.9):
    """Eighth notes. late, cents, gain: {note number: value}. boom: (pitch, dB). Returns samples and true start times."""
    rng = np.random.default_rng(seed)
    step, late, cents, gain = 30 / bpm, late or {}, cents or {}, gain or {}
    count = bars * 8
    out, times = np.zeros(int((count * step + 1.5) * RATE)), []
    for i in range(count):
        t = 0.5 + i * step + behind / 1000 + late.get(i, 0) / 1000 + rng.normal() * jitter
        f = pitches[i % len(pitches)]
        level = rng.normal() * 0.6 + gain.get(i, 0)
        lows = boom[1] if boom and abs(f - boom[0]) < 0.1 else 0.0
        note = pluck(f, step * held, rng, cents.get(i, 0) + rng.normal() * 2, bright, phase, lows)
        at = int(t * RATE)
        out[at: at + len(note)] += note * 10 ** (level / 20)
        times.append(at / RATE)
    return out, np.array(times)


def kick(bars=8, bpm=100, hz=60.0, ring=0.045, level=0.6, every=2, phase=0.0, click=0.5):
    """A hit on every `every`th eighth. ring: time constant in seconds (20 dB down after 2.3 of them)."""
    step = 30 / bpm
    t = np.arange(int(0.9 * RATE)) / RATE
    hit = np.sin(2 * np.pi * (hz * t + 0.6 * (1 - np.exp(-t / 0.008))) + phase) * np.exp(-t / ring)
    hit[:96] *= np.linspace(0, 1, 96)
    hit[-4800:] *= np.linspace(1, 0, 4800)  # a sample fades out; a cut would be a click of its own
    hit[:96] += np.random.default_rng(1).normal(size=96) * np.linspace(click, 0, 96)
    out, times = np.zeros(int((bars * 8 * step + 1.5) * RATE)), []
    for i in range(0, bars * 8, every):
        at = int((0.5 + i * step) * RATE)
        out[at: at + len(hit)] += level * hit[: len(out) - at]
        times.append(at / RATE)
    return out, np.array(times)


def write(path, x):
    wavfile.write(path, RATE, x.astype(np.float32))
    return str(path)
