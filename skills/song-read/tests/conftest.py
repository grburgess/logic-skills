"""Synthetic drum tracks written to tmp WAVs: no real songs in the tests."""
import numpy as np
import pytest
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 44100


def _kick(sr=SR):
    t = np.arange(int(0.25 * sr)) / sr
    f = 45 + 75 * np.exp(-t / 0.03)
    return 0.9 * np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t / 0.12)


def _snare(rng, sr=SR):
    t = np.arange(int(0.2 * sr)) / sr
    return (0.45 * rng.standard_normal(len(t)) + 0.3 * np.sin(2 * np.pi * 190 * t)) * np.exp(-t / 0.06)


def _hat(rng, sr=SR):
    t = np.arange(int(0.05 * sr)) / sr
    return 0.15 * sosfilt(butter(4, 7000, btype="high", fs=sr, output="sos"), rng.standard_normal(len(t))) * np.exp(-t / 0.012)


def make_track(bpm, bars, kick, snare, hats_per_beat=2, t0=0.25, tail=1.0, bass_from=None, snare_from=1, seed=0, sr=SR):
    """A drum loop: kick/snare at the given sixteenth positions of a 4/4 bar, hats on every 1/hats_per_beat beat.
    Bar 1 starts at t0. Snares enter at bar snare_from, a soft 55 Hz pad at bar bass_from (energy changes on phrase starts)."""
    rng = np.random.default_rng(seed)
    P = 60.0 / bpm
    n = int((t0 + bars * 4 * P + tail) * sr)
    y = np.zeros(n)
    k, s = _kick(sr), _snare(rng, sr)

    def put(sig, t):
        i = int(round(t * sr))
        m = min(len(sig), n - i)
        if m > 0:
            y[i:i + m] += sig[:m]

    for b in range(bars):
        bar0 = t0 + b * 4 * P
        for q in kick:
            put(k, bar0 + q * P / 4)
        if b + 1 >= snare_from:
            for q in snare:
                put(s, bar0 + q * P / 4)
        for h in range(4 * hats_per_beat):
            put(_hat(rng, sr), bar0 + h * P / hats_per_beat)
        if bass_from and b + 1 >= bass_from:
            tt = np.arange(int(4 * P * sr)) / sr
            put(0.15 * np.sin(2 * np.pi * 55 * tt) * np.minimum(1, np.minimum(tt, tt[-1] - tt) / 0.05), bar0)
    return (y / np.abs(y).max() * 0.8).astype(np.float32)


@pytest.fixture(autouse=True)
def tmp_bank(tmp_path, monkeypatch):
    """Every test gets an empty song bank of its own: no test reads the user's bank (its learned words included)."""
    monkeypatch.setenv("SONG_READ_BANK", str(tmp_path / "bank"))


def write(path, y, sr=SR):
    sf.write(str(path), y, sr)
    return path


@pytest.fixture(scope="session")
def four_floor(tmp_path_factory):
    """128 BPM, 32 bars: kick every beat, snare on 2 and 4 from bar 9, eighth hats, bass from bar 17; bar 1 at 0.25 s."""
    y = make_track(128, 32, kick=(0, 4, 8, 12), snare=(4, 12), snare_from=9, bass_from=17)
    return write(tmp_path_factory.mktemp("ff") / "four_floor.wav", y)


@pytest.fixture(scope="session")
def four_floor_song(four_floor, tmp_path_factory):
    from songread.song import analyze
    return analyze(four_floor)


@pytest.fixture(scope="session")
def half_time(tmp_path_factory):
    """140 BPM half-time feel: kick every 2 beats (1 and 3), snare on beat 3, eighth hats; 16 bars."""
    y = make_track(140, 16, kick=(0, 8), snare=(8,), bass_from=9)
    return write(tmp_path_factory.mktemp("ht") / "half_time.wav", y)


@pytest.fixture(scope="session")
def too_fast(tmp_path_factory):
    """230 BPM (outside 60-200): kick on every beat, eighth hats, no snare; 48 bars."""
    y = make_track(230, 48, kick=(0, 4, 8, 12), snare=(), bass_from=17)
    return write(tmp_path_factory.mktemp("tf") / "too_fast.wav", y)
