"""Per-bar table, strength curve, section energy, strongest onset."""
import numpy as np

from songread.shape import bar_spans, section_energy, section_peak, strength_curve, strength_per_bar


def test_bar_numbers_before_bar_one():
    g = dict(downbeats=[0.5, 2.5, 4.5, 6.5], bar1_index=2)
    spans = bar_spans(g, 8.0)
    assert [s[0] for s in spans] == [-2, -1, 0, 1, 2]
    assert spans[0][1:] == (0.0, 0.5) and spans[-1][1:] == (6.5, 8.0)


def test_no_grid_blocks():
    assert bar_spans(dict(downbeats=[]), 5.0) == [(1, 0.0, 2.0), (2, 2.0, 4.0), (3, 4.0, 5.0)]


def test_four_floor_table(four_floor_song):
    bars = four_floor_song["bars"]
    b = {r["bar"]: r for r in bars}
    assert abs(b[1]["start"] - four_floor_song["grid"]["bar1_s"]) < 1e-3 and 0 in b   # 0.25 s pre-roll is bar 0
    assert b[2]["kick"] == 4 and b[2]["hat"] >= 7
    assert b[20]["low_db"] > b[2]["low_db"]           # the pad enters at bar 17
    assert {"rms_db", "mid_db", "high_db", "snare"} <= set(b[2])
    assert len(four_floor_song["strength"]) == len(bars)


def test_strength_curve_rises_into_loud_part():
    sr = 8000
    t = np.arange(40 * sr) / sr
    x = np.sin(2 * np.pi * 220 * t) * np.where(t < 20, 0.02, 0.5)
    c = strength_curve(x, sr, lag_s=8.0, sr=sr, fps=24)
    per = strength_per_bar(c, [(1, 0, 10), (2, 18, 24), (3, 30, 40)])
    assert per[0]["power"] < 0.1 and per[2]["power"] > 0.9
    assert per[1]["crescendo"] > per[0]["crescendo"]
    assert per[2]["repetition"] > 0.5 and per[1]["novelty"] > per[2]["novelty"]


def test_section_energy_loudest_is_one():
    env = np.r_[np.full(100, 0.1), np.full(100, 0.4)]
    assert section_energy(env, [(0, 1), (1, 2)]) == [0.25, 1.0]


def test_section_peak_accepts_ties():
    ons = {"kick": [[1.0, 1.0], [2.0, 0.5]], "snare": [[1.5, 1.0 - 1e-12]], "hat": [[0.5, 0.9]]}
    p = section_peak(ons, 0.0, 3.0)
    assert p == dict(t=1.0, kind="kick", strength=1.0, ties=2)
    assert section_peak(ons, 5, 6) is None


def test_section_peak_accepts_ties_within_1e9():
    top = 0.8
    onsets = {"kick": [[1.0, top - 5e-10], [3.0, top]], "snare": [[2.0, top - 2e-9], [4.0, top - 1e-9 + 1e-12]]}
    p = section_peak(onsets, 0.0, 10.0)
    assert p["ties"] == 3                                  # 1.0 (within 1e-9), 3.0 (the max), 4.0 (just inside); 2.0 is out
    assert p["t"] == 1.0 and p["kind"] == "kick"           # the earliest of the ties
    assert section_peak({"kick": [[1.0, 0.5]]}, 2.0, 3.0) is None
