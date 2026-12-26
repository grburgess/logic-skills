"""The grid check against raw kick onsets."""
import numpy as np

from songread.check import grid_check, lock_share

P = 60 / 128


def grid(n_bars=32, shift=0.0):
    beats = 0.5 + shift + P * np.arange(4 * n_bars)
    return beats, beats[::4]


def kicks_at(sixteenths, n_bars=32, jitter=0.003, seed=0):
    rng = np.random.default_rng(seed)
    t = [0.5 + b * 4 * P + q * P / 4 for b in range(n_bars) for q in sixteenths]
    return np.array(t) + rng.uniform(-jitter, jitter, len(t))


def test_four_floor_on_right_grid_ok():
    assert grid_check(*grid(), kicks_at((0, 4, 8, 12)))["verdict"] == "ok"


def test_half_beat_shift_is_suspect():
    r = grid_check(*grid(shift=P / 2), kicks_at((0, 4, 8, 12)))
    assert r["verdict"] == "suspect" and r["lock"] < 0.1


def test_syncopated_kicks_ok_through_phase_histogram():
    k = kicks_at((0, 3, 6, 10))
    beats, db = grid()
    assert lock_share(k, beats) < 0.6                 # the on-beat rule alone would call this grid wrong
    r = grid_check(beats, db, k)
    assert r["verdict"] == "ok" and "syncopated" in r["reason"]
    assert r["phase_sharp"] > 0.9 and len(r["phase_hist"]) == 16


def test_wrong_tempo_smears_phases():
    beats = 0.5 + (60 / 126) * np.arange(128)
    r = grid_check(beats, beats[::4], kicks_at((0, 3, 6, 10)))
    assert r["verdict"] == "suspect" and r["phase_sharp"] < 0.8


def test_half_time_kick_ok():
    assert grid_check(*grid(), kicks_at((0, 8)))["verdict"] == "ok"   # IOI peak at 2 beats


def test_too_few_kicks():
    assert grid_check(*grid(), kicks_at((0,), n_bars=4))["verdict"] == "suspect"
