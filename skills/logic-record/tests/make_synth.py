"""Made-up mono analog synth and the MIDI that plays it. Planted values come from here, never from the detector."""
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

RATE = 48000
RIFF = [36, 36, 48, 43, 39, 46, 41, 36]


def oscillator(phase, shape):
    p = phase % 1
    return {"saw": 2 * p - 1, "square": np.where(p < 0.5, 1.0, -1.0), "sine": np.sin(2 * np.pi * p)}[shape]


def part(pitches=RIFF, bars=8, length=0.5, step=0.5):
    """(start beat, end beat, pitch) of every note."""
    return [(i * step, i * step + step * length, pitches[i % len(pitches)]) for i in range(int(bars * 4 / step))]


def play(notes, bpm=100, delay=0.0, jitter=0.0, offset=0.0, drift=0.0, tracking=0.0, vibrato=0.0, detune=0.0, attack=0.002,
         release=0.03, shape="saw", cutoff=1500.0, transpose=0, loose=None, late=None, skip=(), hiss=1e-5, level=0.3, seed=0, tail=1.5):
    """Mono audio. delay, jitter, late in ms; offset, drift (over the take), tracking (per octave), vibrato, detune in cents."""
    rng, beat = np.random.default_rng(seed), 60 / bpm
    total = max(n[1] for n in notes) * beat
    out = np.zeros(int((total + tail) * RATE))
    for i, (a, b, pitch) in enumerate(notes):
        if i in skip:
            continue
        t0 = a * beat + (delay + rng.normal() * jitter + (late or {}).get(i, 0)) / 1000
        t = np.arange(int(((b - a) * beat + 5 * release) * RATE)) / RATE
        cents = offset + drift * (a * beat / total - 0.5) + tracking * (pitch - 60) / 12 + (loose or {}).get(i, 0)
        cents = cents + vibrato * np.sin(2 * np.pi * 5.5 * (t + t0))
        f = 440 * 2 ** ((pitch + transpose - 69 + cents / 100) / 12)
        phase = np.cumsum(np.broadcast_to(f, t.shape)) / RATE + rng.uniform()
        wave = oscillator(phase, shape)
        if detune:
            wave = (wave + oscillator(np.cumsum(np.broadcast_to(f * 2 ** (detune / 1200), t.shape)) / RATE + rng.uniform(), shape)) / 2
        held = (b - a) * beat
        envelope = np.minimum(1, t / attack) * np.where(t < held, 1, np.exp(-(t - held) / release))
        at = max(0, int(round(t0 * RATE)))
        note = (wave * envelope)[: len(out) - at]
        out[at: at + len(note)] += note
    out = sosfilt(butter(2, cutoff, fs=RATE, output="sos"), out)
    return level * out + rng.normal(size=len(out)) * hiss


def write(path, x):
    """x: samples, or two rows for stereo"""
    wavfile.write(path, RATE, np.asarray(x, np.float32).T)
    return str(path)


def write_midi(path, notes, bpm=100, metre=(4, 2)):
    def number(v):
        out = [v & 0x7F]
        while v > 0x7F:
            v >>= 7
            out.insert(0, v & 0x7F | 0x80)
        return bytes(out)

    events = sorted([(round(a * 480), 1, p) for a, _, p in notes] + [(round(b * 480), 0, p) for _, b, p in notes])
    body = b"\x00\xff\x51\x03" + round(6e7 / bpm).to_bytes(3, "big") + b"\x00\xff\x58\x04" + bytes([*metre, 24, 8])
    now = 0
    for tick, on, pitch in events:
        body += number(tick - now) + bytes([0x90 if on else 0x80, pitch, 100 if on else 0])
        now = tick
    body += b"\x00\xff\x2f\x00"
    with open(path, "wb") as handle:
        handle.write(b"MThd\x00\x00\x00\x06\x00\x00\x00\x01\x01\xe0MTrk" + len(body).to_bytes(4, "big") + body)
    return str(path)
