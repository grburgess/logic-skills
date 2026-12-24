"""Known-answer tests for phase.py on generated signals."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from phase import PAIR_BANDS, analyse, main, summary, width  # noqa: E402

SR = 44100
SECONDS = 8


def noise(seed, rms=0.2):
    return np.random.default_rng(seed).standard_normal(SR * SECONDS) * rms


def run(tmp_path, a, b):
    for name, x in (("a", a), ("b", b)):
        wavfile.write(tmp_path / f"{name}.wav", SR, np.column_stack([x, x]).astype(np.float32))
    result = analyse(tmp_path, [("all", 0.0, float(SECONDS))])
    mono = {p["band"]: p for p in result["pairs"] if p["where"] == "mono"}
    assert set(mono) == set(PAIR_BANDS)
    return result, mono


def test_identical_copies_reinforce(tmp_path):
    result, mono = run(tmp_path, noise(1), noise(1))
    for p in mono.values():
        assert p["sum_change_db"] == pytest.approx(3.01, abs=0.05)
        assert p["corr"] == pytest.approx(1, abs=0.001)
        assert p["lag_ms"] == pytest.approx(0, abs=0.05)
    assert not result["flagged"]


def test_inverted_copy_cancels_and_flip_fixes(tmp_path):
    result, mono = run(tmp_path, noise(1), -noise(1))
    for p in mono.values():
        assert p["sum_change_db"] < -40
        assert p["sum_change_flipped_db"] == pytest.approx(3.01, abs=0.05)
        assert p["lag_strength"] == pytest.approx(-1, abs=0.01)
        assert p["lag_ms"] == pytest.approx(0, abs=0.05)
        assert p["flagged"]
    assert len(result["flagged"]) == 2 * len(PAIR_BANDS)  # stereo and mono


@pytest.mark.parametrize("delayed, sign", [("b", 1), ("a", -1)])
def test_delay_is_recovered_with_sign(tmp_path, delayed, sign):
    x = noise(1)
    late = np.concatenate([np.zeros(44), x[:-44]])  # 44 samples = 0.998 ms
    a, b = (x, late) if delayed == "b" else (late, x)
    _, mono = run(tmp_path, a, b)
    p = mono["500-2k"]
    assert p["lag_ms"] == pytest.approx(sign * 0.998, abs=0.05)
    assert p["lag_strength"] > 0.95
    assert p["lag_usable"]


def test_independent_noise_is_unrelated(tmp_path):
    result, mono = run(tmp_path, noise(1), noise(2))
    for p in mono.values():
        assert abs(p["sum_change_db"]) < 0.8
        assert not p["lag_usable"]
    assert not result["flagged"]


def test_quiet_inverted_copy_is_not_flagged(tmp_path):
    x = noise(1, rms=0.4)  # loud enough that the quiet copy still counts as playing in 20-60 Hz
    result, mono = run(tmp_path, x, -x * 10 ** (-30 / 20))
    for p in mono.values():
        assert p["level_diff_db"] == pytest.approx(30, abs=0.1)
        assert p["corr"] == pytest.approx(-1, abs=0.001)
    assert not result["flagged"]


def test_one_bar_of_cancellation_is_not_consistent(tmp_path):
    x, y = noise(1), noise(2)
    y[:SR] = -x[:SR] * 8  # one loud second out of eight drags the total down
    x[:SR] *= 8
    result, _ = run(tmp_path, x, y)
    assert not result["flagged"]


def test_mono_fold_down():
    x, y = noise(1), noise(2)
    assert width(x, x, SR)["mono_change_db"] == pytest.approx(0, abs=0.01)
    assert width(x, y, SR)["mono_change_db"] == pytest.approx(-3.01, abs=0.1)
    assert width(x, -x, SR)["mono_change_db"] < -100


def test_gain_and_bus(tmp_path):
    x = noise(1)
    for name, sig in (("a", x), ("b", -x)):
        wavfile.write(tmp_path / f"{name}.wav", SR, sig.astype(np.float32))
    spec = [("all", 0.0, float(SECONDS))]
    assert not analyse(tmp_path, spec, gains={"b": -30.0})["flagged"]
    assert analyse(tmp_path, spec, buses={"b": ["a"]})["pairs"] == []


def test_cli_writes_and_never_overwrites(tmp_path):
    stems = tmp_path / "stems"
    stems.mkdir()
    for name, sig in (("a", noise(1)), ("b", -noise(1))):
        wavfile.write(stems / f"{name}.wav", SR, sig.astype(np.float32))
    out = tmp_path / "phase.json"
    args = [str(stems), "--mix", str(stems / "a.wav"), "--sections", "all:0-8", "--out", str(out)]
    main(args)
    assert json.loads(out.read_text())["flagged"]
    assert len(out.with_suffix(".md").read_text().split()) < 500
    with pytest.raises(SystemExit):
        main(args)


def test_summary_reports_cancellation_but_not_panning_or_tails(tmp_path):
    x, y = noise(1), noise(2)
    half = len(x) // 2
    tail = np.column_stack([x, x])
    tail[half:] = np.column_stack([x[half:], -x[half:]]) * 0.01
    for name, sig in (("panned", np.column_stack([x, 0 * x])), ("tail", tail),
                      ("wide", np.column_stack([x, -x + 0.3 * y]))):
        wavfile.write(tmp_path / f"{name}.wav", SR, sig.astype(np.float32))
    text = summary(analyse(tmp_path, [("one", 0.0, 4.0), ("two", 4.0, 8.0)]))
    listed = text.split("## Stems that cancel themselves in mono")[1].split("## Not covered")[0]
    assert "- wide:" in listed
    assert "panned" not in listed and "tail" not in listed
