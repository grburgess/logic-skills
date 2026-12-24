import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile

sys.dont_write_bytecode = True
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "section_bands.py"
sys.path.insert(0, str(SCRIPT.parent))

from section_bands import BANDS, bands, punch  # noqa: E402

R = 44100
t = np.arange(R * 8) / R


def stereo(x):
    return np.stack([x, x], axis=1)


def test_known_level_and_change():
    a = bands(stereo(0.1 * np.sin(2 * np.pi * 75 * t)), R)
    b = bands(stereo(0.05 * np.sin(2 * np.pi * 75 * t)), R)
    i = BANDS.index((60, 90))
    assert abs(a[i] - 10 * np.log10(0.1 ** 2 / 2)) < 0.2
    assert abs((b[i] - a[i]) + 6.02) < 0.1


def test_opposite_phase_is_not_hidden():
    x = 0.1 * np.sin(2 * np.pi * 75 * t)
    assert abs(bands(np.stack([x, -x], axis=1), R)[1] - bands(stereo(x), R)[1]) < 0.01


def test_hits_have_more_punch_than_a_steady_tone():
    tone = np.sin(2 * np.pi * 80 * t)
    assert punch(stereo(tone * np.exp(-(t % 0.5) / 0.05)), R) > punch(stereo(tone), R) + 10


def run(*args):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True)


def test_command_line_shows_the_difference_between_sections(tmp_path):
    # 75 Hz at 0.1 for 4 s, then at 0.05: the second section is 6.0 dB down in 60-90
    x = np.concatenate([0.1 * np.sin(2 * np.pi * 75 * t[: 4 * R]), 0.05 * np.sin(2 * np.pi * 75 * t[: 4 * R])])
    path = tmp_path / "two.wav"
    wavfile.write(path, R, stereo(x).astype(np.float32))
    out = run(str(path), "--sections", "a=0-4,b=4-8")
    assert out.returncode == 0, out.stderr
    assert "( -6.0)" in next(line for line in out.stdout.splitlines() if line.strip().startswith("60-90"))
    bad = run(str(path), "--sections", "a=0-4,b=4-9")
    assert bad.returncode == 1 and "outside the file" in bad.stderr
