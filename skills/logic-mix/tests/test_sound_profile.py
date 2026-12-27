"""Known-answer tests for sound_profile.py."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile

sys.dont_write_bytecode = True
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sound_profile.py"
sys.path.insert(0, str(SCRIPT.parent))

from sound_profile import compare, profile, warnings  # noqa: E402

R = 44100


def noise(seed, low=20, high=20000):
    x = np.fft.rfft(np.random.default_rng(seed).standard_normal(R * 6))
    f = np.fft.rfftfreq(R * 6, 1 / R)
    return 0.1 * np.fft.irfft(x * ((f >= low) & (f < high)))


def write(path, left, right):
    wavfile.write(path, R, np.column_stack([left, right]).astype(np.float32))
    return str(path)


def test_width_is_0_for_mono_50_for_unrelated_100_for_opposite(tmp_path):
    a, b = noise(1), noise(2)
    for right, expected in ((a, 0), (b, 50), (-a, 100)):
        p = profile(write(tmp_path / "x.wav", a, right))["whole"]
        assert p["width_pct"]["500-2k"] == pytest.approx(expected, abs=3)


def test_wide_lows_are_reported_and_wide_highs_are_not(tmp_path):
    lows, highs = 5 * noise(1, 20, 120), noise(2, 2000, 10000)  # songs have far more energy per Hz down there
    wide_low = profile(write(tmp_path / "low.wav", lows + highs, 5 * noise(3, 20, 120) + highs))
    wide_high = profile(write(tmp_path / "high.wav", lows + highs, lows + noise(4, 2000, 10000)))
    assert any("below 120" in w for w in warnings(wide_low))
    assert not warnings(wide_high)


def test_opposite_sides_are_reported_as_lost_in_mono(tmp_path):
    a = noise(1, 500, 2000)
    assert any("mono" in w for w in warnings(profile(write(tmp_path / "x.wav", a, -a))))


def test_level_does_not_change_the_profile(tmp_path):
    a = noise(1)
    loud, quiet = (profile(write(tmp_path / f"{g}.wav", g * a, g * a))["whole"] for g in (1.0, 0.25))
    assert loud["balance_db"] == pytest.approx(quiet["balance_db"], abs=0.1)
    assert loud["crest_db"] == pytest.approx(quiet["crest_db"], abs=0.1)


def test_compare_only_speaks_of_a_range_with_three_references(tmp_path):
    dull = profile(write(tmp_path / "dull.wav", noise(1, 20, 2000), noise(1, 20, 2000)))
    refs = [profile(write(tmp_path / f"r{s}.wav", noise(s), noise(s))) for s in (2, 3, 4)]
    assert "outside" in compare(dull, refs)
    assert "outside" not in compare(dull, refs[:2])


def test_command_line_saves_sections_and_never_overwrites(tmp_path):
    wav = write(tmp_path / "x.wav", noise(1), noise(1))
    out = tmp_path / "refs" / "x.json"
    go = lambda: subprocess.run([sys.executable, "-B", str(SCRIPT), wav, "--sections", "verse=0-3,chorus=3-6", "--save", str(out)],
                                capture_output=True, text=True)
    first = go()
    assert first.returncode == 0, first.stderr
    assert set(json.loads(out.read_text())["sections"]) == {"verse", "chorus"}
    assert go().returncode != 0
