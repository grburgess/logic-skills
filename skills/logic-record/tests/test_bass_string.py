"""bass_check.py on the second generator, and the faults the independent check found (2026-12-24)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "scripts"), str(HERE)]

import bass_check  # noqa: E402
import make_bass as make  # noqa: E402
import make_string  # noqa: E402


def test_a_quiet_note_under_a_ringing_one_is_not_called_late(tmp_path):
    for seed in range(40000, 40012):
        spots = np.random.default_rng(seed).permutation(np.arange(1, 31))[:6]
        x, _ = make.line(seed, bars=4, gain=dict(zip(spots, (6, -6, 7, -8, 8, -9))), phase=[None, 0.0, 1.57][seed % 3])
        assert not [e for e in take(tmp_path, x, bpm=100, start=0.5)["edits"] if e["kind"] == "timing"], seed


def take(folder, x, **more):
    return bass_check.check(make.write(folder / "b.wav", x), **more)["take"]


@pytest.mark.parametrize("style", ["eighth", "mixed", "rests", "16th", "quarter"])
def test_planted_faults_on_a_string(tmp_path, style):
    """Four faults of each kind per take, three tempos: at least 9 in 10, none invented."""
    count = {"timing": [0, 0], "tuning": [0, 0], "level": [0, 0]}
    for seed, bpm in ((41, 80), (42, 104), (43, 124)):
        clean = make_string.song(seed, bpm, style=style)[1]
        spots = np.random.default_rng(seed).permutation(np.arange(2, len(clean) - 2))[:12]
        late = dict(zip(spots[:4], (18, -20, 30, 25)))
        cents = dict(zip(spots[4:8], (22, -28, 35, -40)))
        gain = dict(zip(spots[8:], (7, -7, 8, -8)))
        x, times, _, _ = make_string.song(seed, bpm, style=style, late=late, cents=cents, gain=gain)
        report = take(tmp_path, x, bpm=bpm, start=0.5)
        for kind, planted, error in (("timing", late, 5), ("tuning", cents, 10), ("level", gain, 2.5)):
            edits = [e for e in report["edits"] if e["kind"] == kind]
            count[kind][0] += sum(any(abs(e["time_s"] - times[i]) < 0.03 and abs(e["amount"] - v) <= error for e in edits)
                                  for i, v in planted.items())
            count[kind][1] += len(planted)
            strange = [e for e in edits if min(abs(e["time_s"] - times[i]) for i in planted) > 0.03]
            assert not strange, (style, bpm, strange)
    print(style, count)
    assert all(hit >= 0.9 * n for hit, n in count.values()), (style, count)


@pytest.mark.parametrize("off", [-40, -20, -13, 20, 40])
def test_an_early_note_keeps_its_own_beat(tmp_path, off):
    x, _ = make.line(7, late={9: off, 18: off})
    edits = take(tmp_path, x, bpm=100, start=0.5)["edits"]
    assert [e["where"] for e in edits] == ["bar 2 beat 1.3", "bar 3 beat 2.1"]
    assert all(e["by"] == "hand" for e in edits)
    assert bass_check.place(0.2, 100, 0.5) == "pickup beat 4.3"


@pytest.mark.parametrize("mains", [50, 60])
@pytest.mark.parametrize("level", [-60, -46, -36, -30])
def test_loud_hum_is_still_hum(tmp_path, mains, level):
    x = make_string.song(51, 100, style="rests")[0]
    tone = 10 ** (level / 20) * np.sqrt(2) * np.sin(2 * np.pi * mains * np.arange(len(x)) / make.RATE)
    found = take(tmp_path, x + tone)["hum"]
    assert found and found["hz"] == mains and abs(found["level_db"] - level) < 3


@pytest.mark.parametrize("pitches", [[make.G1], [48.999, 61.735]])
def test_a_low_g_or_b_is_not_hum(tmp_path, pitches):
    x, _ = make.line(3, bars=4, pitches=pitches)
    assert take(tmp_path, x)["hum"] is None


def test_files_that_do_not_start_together_are_doubted(tmp_path):
    x, _ = make.line(7, bars=4)
    kick = make.write(tmp_path / "k.wav", make.kick(bars=4)[0][int(0.06 * make.RATE):])
    report = bass_check.check(make.write(tmp_path / "b.wav", x), kick, bpm=100, start=0.5)
    assert any("both files start" in w for w in report["take"]["warnings"]) and report["bpm"] == 100


def test_odd_files_are_refused_in_words(tmp_path):
    with pytest.raises(SystemExit, match="shorter"):
        take(tmp_path, np.ones(1000) * 0.1)
    with pytest.raises(SystemExit, match="no such file"):
        bass_check.check(str(tmp_path / "none.wav"))


@pytest.mark.parametrize("seed, bpm, late", [(41, 84, {48: 37}), (42, 100, {8: 52})])
def test_a_flat_spot_in_a_ringing_note_is_not_silence(seed, bpm, late):
    """The old note's wave rests for 3 to 5 ms in each cycle; that once put the next note 17 ms early."""
    early = []
    for shift in range(-6, 7, 2):
        x, times = make.line(seed, bpm=bpm, late={i: v + shift for i, v in late.items()})
        starts = bass_check.onsets(x, make.RATE)
        early += [times[np.argmin(np.abs(times - s))] - s for s in starts]
    assert max(early) < 0.005
