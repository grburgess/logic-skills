"""lr_check.py, null_check.py and tone_level.py on made-up audio with known answers."""
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

SR = 48000
T = np.arange(10 * SR) / SR
NOISE = 0.1 * np.random.default_rng(1).standard_normal(len(T))
HIGH_PASS = butter(1, 20, "highpass", fs=SR, output="sos")  # like one side's Remove DC


def write(path, left, right=None):
    wavfile.write(path, SR, np.column_stack([left, left if right is None else right]).astype(np.float32))
    return str(path)


def run(script, *args):
    return subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *args], capture_output=True, text=True)


def lr(tmp_path, left, right, *extra, ref=(NOISE, None)):
    before = write(tmp_path / "before.wav", *ref)
    return run("lr_check.py", "--ref", before, *extra, write(tmp_path / "after.wav", left, right))


def test_one_sided_high_pass_is_flagged(tmp_path):
    out = lr(tmp_path, NOISE, sosfilt(HIGH_PASS, NOISE))
    assert out.returncode == 1, out.stdout
    # a first-order 20 Hz high-pass leads by atan(20 / f): about 34 degrees at 30 Hz, 13 at 85 Hz
    assert "20-40 Hz: right moved +" in out.stdout and "60-120 Hz: right moved +" in out.stdout
    assert "check both sides of this plug-in" in out.stdout


def test_same_high_pass_on_both_sides_is_not_flagged(tmp_path):
    filtered = sosfilt(HIGH_PASS, NOISE)
    out = lr(tmp_path, filtered, filtered)
    assert out.returncode == 0, out.stdout
    assert "L/R OK" in out.stdout and "FLAG" not in out.stdout


def test_level_change_on_one_side(tmp_path):
    # 0.5 dB down on the right is over 0.3; 0.2 dB is not
    big = lr(tmp_path, NOISE, NOISE * 10 ** (-0.5 / 20))
    assert big.returncode == 1 and "left minus right moved +0.50 dB" in big.stdout
    small = lr(tmp_path, NOISE, NOISE * 10 ** (-0.2 / 20))
    assert small.returncode == 0, small.stdout


def test_a_difference_the_mix_already_had_is_not_flagged(tmp_path):
    wide = (NOISE, NOISE * 0.5)
    out = lr(tmp_path, *wide, ref=wide)
    assert out.returncode == 0, out.stdout


def test_unrelated_sides_have_no_phase(tmp_path):
    other = 0.1 * np.random.default_rng(2).standard_normal(len(T))
    out = lr(tmp_path, NOISE, other, ref=(NOISE, other))
    assert out.returncode == 0, out.stdout
    assert "no meaningful phase" in out.stdout


def test_ceiling_and_missing_reference(tmp_path):
    path = write(tmp_path / "loud.wav", 0.99 * np.sin(2 * np.pi * 100 * T))
    out = run("lr_check.py", "--ceiling", "-1", path)
    assert out.returncode == 1 and "over the ceiling" in out.stdout
    assert "balance not judged" in run("lr_check.py", path).stdout


def test_null_check(tmp_path):
    tone = 0.5 * np.sin(2 * np.pi * 100 * T)
    approved = write(tmp_path / "a.wav", tone)
    dithered = write(tmp_path / "b.wav", tone + 1e-6)  # -120 dBFS
    out = run("null_check.py", approved, dithered)
    assert out.returncode == 0 and "SAME SOUND" in out.stdout, out.stdout
    for name, audio in (("louder", tone * 1.01), ("short", tone[:-SR])):
        out = run("null_check.py", approved, write(tmp_path / f"{name}.wav", audio))
        assert out.returncode == 1 and "DIFFERENT" in out.stdout, out.stdout


def test_tone_level(tmp_path):
    keep, cut = 0.1 * np.sin(2 * np.pi * 75 * T), 0.1 * np.sin(2 * np.pi * 33 * T)
    out = run("tone_level.py", write(tmp_path / "a.wav", keep + cut),
              write(tmp_path / "b.wav", keep + cut * 10 ** (-2 / 20)), "--hz", "33", "75")
    assert out.returncode == 0, out.stderr
    moved = [float(line.split(":")[1].split()[0]) for line in out.stdout.splitlines()]
    assert moved == [-2.0, 0.0]


def test_silent_reference_and_short_file_are_refused(tmp_path):
    silent = write(tmp_path / "silent.wav", 0 * T)
    out = run("lr_check.py", "--ref", silent, silent)
    assert out.returncode == 1 and "reference is silent" in out.stderr and "L/R OK" not in out.stdout
    short = write(tmp_path / "short.wav", NOISE[:480])
    out = run("lr_check.py", "--ref", short, short)
    assert out.returncode == 1 and "too short" in out.stderr


def test_null_check_says_when_the_approved_file_is_over_full_scale(tmp_path):
    loud = np.zeros(44100, np.float32)
    loud[::100] = 1.5
    loud[50::100] = -0.5
    approved = write(tmp_path / "over.wav", loud)
    clipped = write(tmp_path / "clipped.wav", np.clip(loud, -1, 1))
    out = run("null_check.py", approved, clipped)
    lines = out.stdout.splitlines()
    assert out.returncode == 1 and "DIFFERENT" in lines[0]
    assert "882 samples over 0 dBFS (highest +3.52)" in lines[1] and "24-bit file must clip" in lines[1]
    assert lines[2].startswith("against it clipped at 0 dBFS") and lines[2].endswith("SAME SOUND")
    other = write(tmp_path / "other.wav", np.clip(loud, -1, 1) * 0.5)
    assert run("null_check.py", approved, other).stdout.splitlines()[2].endswith("DIFFERENT")
    assert "WARNING" not in run("null_check.py", clipped, clipped).stdout
