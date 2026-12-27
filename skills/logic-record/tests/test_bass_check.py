"""bass_check.py on made-up audio: every planted fault is counted before the check runs, and clean takes stay clean."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import butter, sosfiltfilt

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "scripts"), str(HERE)]

import bass_check  # noqa: E402
import make_bass as make  # noqa: E402

SEEDS = range(5)


def check(tmp_path, bass, kick=None, **more):
    paths = [make.write(tmp_path / "bass.wav", bass)]
    if kick is not None:
        paths.append(make.write(tmp_path / "kick.wav", kick))
    return bass_check.check(*paths, **more)


def found(report, kind):
    return [e for e in report["take"]["edits"] if e["kind"] == kind]


def matched(planted, times, edits, unit_error):
    """Planted {note: value} that an edit names at the right note with the right amount; and edits that name others."""
    hit = {i for i, v in planted.items() for e in edits
           if abs(e["time_s"] - times[i]) < 0.03 and abs(e["amount"] - v) <= unit_error}
    extra = [e for e in edits if not any(abs(e["time_s"] - times[i]) < 0.03 for i in planted)]
    return len(hit), extra


@pytest.mark.parametrize("seed", SEEDS)
def test_a_clean_take_gives_no_edits(tmp_path, seed):
    x, times = make.line(seed)
    report = check(tmp_path, x, make.kick()[0], bpm=100, start=0.5)
    take = report["take"]
    assert take["edits"] == [] and take["booming"] == [] and take["hum"] is None and not take["dull"]
    assert take["notes"] == take["with_pitch"] == len(times)  # nothing skipped in silence
    kick = report["kick"]
    assert take["starts_sure"]
    assert not (kick["same_band"] or kick["kick_long"] or kick["kick_covered"] or kick["cancel"]["flag"])


def test_note_starts_within_five_ms():
    for seed in SEEDS:
        x, times = make.line(seed)
        starts = bass_check.onsets(x, make.RATE)
        assert len(starts) == len(times) and np.abs(starts - times).max() < 0.005


@pytest.mark.parametrize("phase", [0.0, np.pi / 2])
@pytest.mark.parametrize("pitches", [[make.A1], [make.E1], make.LINE])
def test_a_spiky_string_gives_no_invented_notes(phase, pitches):
    """Harmonics in step make one sharp pulse per period, as a plucked string does; each once counted as a note."""
    x, times = make.line(4, bars=4, phase=phase, pitches=pitches)
    starts = bass_check.onsets(x, make.RATE)
    assert len(starts) == len(times) and np.abs(starts - times).max() < 0.005


def test_planted_faults_are_found():
    """Timing 15 to 60 ms, pitch 20 to 45 cents (at 50 it is the next note), level 6 to 9 dB: at least 9 in 10, and nothing else named."""
    total = {"timing": [0, 0], "tuning": [0, 0], "level": [0, 0]}
    import tempfile
    for seed in SEEDS:
        rng = np.random.default_rng(100 + seed)
        spots = rng.permutation(np.arange(2, 62))[:15]
        sign = rng.choice([-1, 1], 15)
        late = {int(i): s * v for i, s, v in zip(spots[:5], sign, (15, 20, 30, 45, 60))}
        cents = {int(i): s * v for i, s, v in zip(spots[5:10], sign[5:], (20, 25, 30, 40, 45))}
        gain = {int(i): s * v for i, s, v in zip(spots[10:], sign[10:], (6, 6, 7, 8, 9))}
        x, times = make.line(seed, late=late, cents=cents, gain=gain)
        late = {i: 1000 * (times[i] - 0.5 - i * 0.3) for i in late}  # with the player's jitter: what is really in the file
        late = {i: v for i, v in late.items() if abs(v) >= 12}  # under the limit it is no fault
        with tempfile.TemporaryDirectory() as folder:
            report = check(Path(folder), x, make.kick()[0], bpm=100, start=0.5)
        for kind, planted, error in (("timing", late, 5), ("tuning", cents, 10), ("level", gain, 2.5)):
            hits, extra = matched(planted, times, found(report, kind), error)
            total[kind][0] += hits
            total[kind][1] += len(planted)
            assert not extra, (seed, kind, extra)
    print(total)
    assert all(hits >= 0.9 * planted for hits, planted in total.values()), total


@pytest.mark.parametrize("behind", [-15, 15])
def test_an_even_lag_is_feel_and_not_an_edit(tmp_path, behind):
    x, _ = make.line(3, behind=behind)
    take = check(tmp_path, x, make.kick()[0], bpm=100, start=0.5)["take"]
    assert not found({"take": take}, "timing") and abs(take["feel"]["median_ms"] - behind) < 3


def test_timing_needs_a_reference(tmp_path):
    x, _ = make.line(1, late={5: 40})
    assert check(tmp_path, x)["take"]["timed"] == {"kick": 0, "grid": 0}


def test_clipping_and_hum(tmp_path):
    x, times = make.line(2)
    loud = np.argsort(-np.abs(x))[0]
    x = np.clip(x, -np.abs(x[loud]) * 0.8, np.abs(x[loud]) * 0.8)
    for mains in (50, 60):
        t = np.arange(len(x)) / make.RATE
        take = check(tmp_path, x + 0.001 * np.sin(2 * np.pi * mains * t))["take"]
        assert take["hum"]["hz"] == mains and abs(take["hum"]["level_db"] + 63) < 3
    assert check(tmp_path, x)["take"]["clipped_spots"] > 0


@pytest.mark.parametrize("seed", SEEDS)
def test_a_booming_note_is_named_once_and_not_as_level_edits(tmp_path, seed):
    x, _ = make.line(seed, bars=4, boom=(make.A1, 7))
    take = check(tmp_path, x)["take"]
    assert [b["note"] for b in take["booming"]] == ["A0"] and not found({"take": take}, "level")


@pytest.mark.parametrize("cutoff", [90, 200, 400])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_a_dull_bass_still_has_its_notes(tmp_path, seed, cutoff):
    """Flat strings or a closed tone knob: about the right count, but no timing or level edits that cannot be trusted."""
    x, times = make.line(seed, bars=4, bright=0.1, late={9: 45})
    x = sosfiltfilt(butter(2, cutoff, fs=make.RATE, output="sos"), x)
    take = check(tmp_path, x, make.kick(bars=4)[0], bpm=100, start=0.5)["take"]
    assert abs(take["notes"] - len(times)) <= 0.15 * len(times)
    assert not take["starts_sure"] and not found({"take": take}, "timing") and not found({"take": take}, "level")
    assert take["dull"] or cutoff > 90


def test_files_are_not_changed_and_results_not_overwritten(tmp_path):
    x, _ = make.line(0, bars=2)
    bass, kick = make.write(tmp_path / "b.wav", x), make.write(tmp_path / "k.wav", make.kick(bars=2)[0])
    before = [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in (bass, kick)]
    command = [sys.executable, "-B", str(HERE.parent / "scripts/bass_check.py"), bass, "--kick", kick, "--json", str(tmp_path / "o.json")]
    assert subprocess.run(command, capture_output=True).returncode == 0
    assert json.loads((tmp_path / "o.json").read_text())["take"]["notes"] == 16
    assert subprocess.run(command, capture_output=True).returncode != 0
    assert before == [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in (bass, kick)]


def test_silence_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="silent"):
        check(tmp_path, np.zeros(make.RATE))


def test_without_timing_the_planted_late_note_is_missed(tmp_path, monkeypatch):
    """The check above can fail: with timing switched off nothing is found."""
    x, _ = make.line(1, late={8: 40})
    kick = make.kick()[0]
    assert [round(e["amount"] / 10) for e in found(check(tmp_path, x, kick, bpm=100, start=0.5), "timing")] == [4]
    monkeypatch.setitem(bass_check.LIMITS, "timing_ms", 1e9)
    assert not found(check(tmp_path, x, kick, bpm=100, start=0.5), "timing")


@pytest.mark.parametrize("every, listed", [(2, False), (10, True)])
def test_no_edits_when_the_note_count_is_not_to_be_trusted(tmp_path, monkeypatch, every, listed):
    """Real audio 2026-12-27: 612 of 1367 starts unclear, about 440 notes not real, and 154 edits listed all the same."""
    x, times = make.line(0)
    n = len(times) // 2 * 2 + 1 if len(times) % 2 else len(times) - 1
    at = int(times[n - 1] * make.RATE)
    x[at:at + int(0.1 * make.RATE)] *= 0.3  # one planted soft note
    real = bass_check.find_starts

    def vague(*args, **more):
        starts, unclear, *rest = real(*args, **more)
        unclear = unclear.copy()
        unclear[::every] = True
        unclear[n - 1] = False
        return (starts, unclear, *rest)

    monkeypatch.setattr(bass_check, "find_starts", vague)
    take = check(tmp_path, x, bpm=100, start=0.5)["take"]
    assert bool(take["edits"]) == listed
    assert any("not to be trusted" in w for w in take["warnings"]) != listed


# --- from the first real song, 2026-12-27: 312 edits on a take the player was happy with, none of ten flagged notes heard ---

def test_a_quieter_section_is_not_a_row_of_level_edits(tmp_path):
    x, times = make.line(0, gain={**{i: -6 for i in range(32, 64)}, 10: 8, 50: 2})  # 50 is 8 dB over its neighbours
    edits = found(check(tmp_path, x), "level")
    assert [int(np.abs(times - e["time_s"]).argmin()) for e in edits] == [10, 50], edits
    assert all(abs(e["amount"] - 8) < 2.5 for e in edits)


@pytest.mark.parametrize("seed", SEEDS)
def test_an_uneven_player_sets_the_limits(tmp_path, seed):
    """Levels and pitch that wander on every note are how it is played; what leaves that is still found."""
    rng = np.random.default_rng(200 + seed)
    gain = {i: float(v) for i, v in enumerate(np.clip(rng.normal(0, 2.2, 64), -4.8, 4.8))}
    cents = {i: float(v) for i, v in enumerate(np.clip(rng.normal(0, 8, 64), -17, 17))}
    x, times = make.line(seed, gain={**gain, 40: 10}, cents={**cents, 20: 42})
    report = check(tmp_path, x)
    level, tuning = found(report, "level"), found(report, "tuning")
    near = lambda edits, i: any(abs(e["time_s"] - times[i]) < 0.03 for e in edits)  # noqa: E731
    assert near(level, 40) and near(tuning, 20)
    assert len(level) <= 2 and len(tuning) <= 2, (level, tuning)


def test_a_looped_fault_is_one_edit(tmp_path):
    """A region looped four times has one place to repair, not four."""
    x, times = make.line(0, bars=2, bpm=120, gain={5: 8})
    head, loop = x[: make.RATE // 2], x[make.RATE // 2: make.RATE // 2 + 4 * make.RATE]
    x = np.concatenate([head] + [loop] * 4 + [np.zeros(make.RATE)])
    edits = found(check(tmp_path, x, bpm=120, start=0.5), "level")
    assert len(edits) == 1 and edits[0]["repeats"] == 3 and abs(edits[0]["time_s"] - times[5]) < 0.03


def test_a_string_that_is_sharp_is_said_once(tmp_path):
    """Real take, 2026-12-27: all 100 low E notes sat 19 cents sharp, and a third of the tuning edits were only that."""
    x, times = make.line(0, cents={**{i: 22 for i in range(64) if make.LINE[i % 8] == make.E1}, 4: 48, 11: 40})
    take = check(tmp_path, x)["take"]
    assert [(n["note"], n["times"]) for n in take["off_notes"]] == [("E0", 24)] and abs(take["off_notes"][0]["cents"] - 22) < 5
    assert [int(np.abs(times - e["time_s"]).argmin()) for e in take["edits"]] == [4, 11], take["edits"]


def test_a_note_that_moves_to_another_is_not_out_of_tune(tmp_path):
    """The same take: "G#2, 37 cents sharp" was a note that fell 274 cents halfway."""
    x, times = make.line(1, bars=4, bpm=60, cents={25: 38})
    a, size = round(times[20] * make.RATE), round(0.45 * make.RATE)
    first, then = (make.pluck(f, 0.45, np.random.default_rng(9), 38, phase=0.0) for f in (make.G1, make.G1 * 2 ** (-274 / 1200)))
    later = np.interp(np.arange(size) / make.RATE, (0.27, 0.28), (0, 1))
    x[a: a + size] = first[:size] * (1 - later) + then[:size] * later
    take = check(tmp_path, x)["take"]
    assert [int(np.abs(times - e["time_s"]).argmin()) for e in found({"take": take}, "tuning")] == [25], take["edits"]
    assert any("move in pitch" in w for w in take["warnings"])
