"""bass_check.py, bass against kick: one planted fault each, over several kicks and seeds."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "scripts"), str(HERE)]

import bass_check  # noqa: E402
import make_bass as make  # noqa: E402


def check(folder, bass, kick):
    return bass_check.check(make.write(folder / "bass.wav", bass), make.write(folder / "kick.wav", kick))


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("kick, flag", [
    ({"hz": 50}, "same_band"), ({"hz": 75, "ring": 0.25}, "kick_long"), ({"hz": 75, "level": 0.12}, "kick_covered")])
def test_a_pair_fault_is_named(tmp_path, seed, kick, flag):
    x, _ = make.line(seed, bars=4)
    pair = check(tmp_path, x, make.kick(bars=4, **kick)[0])["kick"]
    assert pair[flag], pair


@pytest.mark.parametrize("phase, bad", [(np.pi, True), (0.0, False)])
def test_cancelling_lows(tmp_path, phase, bad):
    x, _ = make.line(1, pitches=[55.0], phase=0.0, jitter=0.0)
    rate, n = make.RATE, len(x)
    hit = make.kick(hz=55, ring=0.12, level=0.25)[0][:n]
    low = bass_check.band(x, rate, 40, 70)  # a kick whose lows move with, or against, this bass
    env = np.convolve(np.abs(hit), np.ones(480) / 480, "same")
    pair = check(tmp_path, x, hit * 0.2 + np.cos(phase) * low * env / env.max() * 1.2)["kick"]
    assert pair["cancel"]["flag"] is bad, pair


@pytest.mark.parametrize("hz", [45, 55])
def test_a_soft_kick_without_a_click_is_still_counted(tmp_path, hz):
    x, _ = make.line(2, bars=4)
    report = check(tmp_path, x, make.kick(bars=4, hz=hz, ring=0.2, click=0)[0])
    assert 14 <= report["kick"]["hits"] <= 16 and report["kick"]["kick_long"]
