"""bass_check.py on the third generator, and the faults of the second independent check (2026-12-24)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "scripts"), str(HERE)]

import bass_check  # noqa: E402
import make_bass as make  # noqa: E402
import make_click  # noqa: E402


def take(folder, x, **more):
    return bass_check.check(make.write(folder / "b.wav", x), **more)["take"]


@pytest.mark.parametrize("kind", ["click", "legato", "noisy"])
def test_clean_takes_stay_clean(tmp_path, kind):
    """Finger noise before a note once moved good notes 40 to 60 ms."""
    for seed, bpm in ((901, 72), (902, 97), (903, 118), (904, 141)):
        x, times, _ = make_click.make(seed, bpm, kind)
        report = take(tmp_path, x, bpm=bpm, start=0.5)
        assert report["edits"] == [] and abs(report["notes"] - len(times)) <= 1, (seed, report["edits"])


@pytest.mark.parametrize("kind", ["click", "legato", "noisy"])
def test_planted_faults(tmp_path, kind):
    hits = 0
    for seed, bpm in ((911, 80), (912, 110)):
        spots = np.random.default_rng(seed).permutation(np.arange(2, 62))[:12]
        late, cents, gain = (dict(zip(spots[i: i + 4], v)) for i, v in ((0, (22, -25, 34, -48)), (4, (20, -30, 38, -45)), (8, (6, -7, 8, -9))))
        x, times, slots = make_click.make(seed, bpm, kind, late=late, cents=cents, gain=gain)
        real = 1000 * (times - slots)
        want = [("timing", i, real[i] - np.median(real), 5) for i in late] + [("tuning", i, v, 10) for i, v in cents.items()]
        want += [("level", i, v, 3) for i, v in gain.items()]
        edits = take(tmp_path, x, bpm=bpm, start=0.5)["edits"]
        hits += sum(any(e["kind"] == k and abs(e["time_s"] - times[i]) < 0.04 and abs(e["amount"] - v) <= d for e in edits)
                    for k, i, v, d in want)
        strange = [e for e in edits if not any(e["kind"] == k and abs(e["time_s"] - times[i]) < 0.04 for k, i, _, _ in want)]
        assert not strange
    assert hits >= 22, hits


@pytest.mark.parametrize("kind, level", [("click", -18), ("click", -30), ("click", -42), ("legato", -24), ("legato", -36)])
@pytest.mark.parametrize("ahead", [0.045, 0.065, 0.085])
def test_a_squeak_before_a_note_gives_no_edit(tmp_path, kind, level, ahead):
    """Placed right, or named as unclear; never an edit on a good note."""
    x, times, _ = make_click.make(921, 100, kind, bars=4)
    rng, size = np.random.default_rng(1), int(0.05 * make.RATE)
    for t in times[1::3]:
        noise = make_click.hp(rng.normal(size=size + 400), 900, 3000)[200: 200 + size] * np.hanning(size)
        at = int((t - ahead) * make.RATE)
        x[at: at + size] += noise / np.sqrt(np.mean(noise ** 2)) * 0.09 * 10 ** (level / 20)
    report = take(tmp_path, x, bpm=100, start=0.5)
    unclear = int(bass_check.find_starts(x, make.RATE)[1].sum())
    assert not report["edits"] and 0.9 * len(times) <= report["notes"] <= len(times) + unclear
    assert not unclear or any(f"{unclear} starts are unclear" in w for w in report["warnings"])


def test_quiet_late_notes_are_reported_or_named(tmp_path):
    """17 ms late and 6 dB quieter: an edit where the start can be heard, else a warning, never silence."""
    late = {i: 17 for i in (9, 19, 29, 39, 49, 59)}
    for kind in ("click", "legato"):
        x, _, _ = make_click.make(601, 96, kind, late=late, gain=dict.fromkeys(late, -6), jit=1.0)
        report = take(tmp_path, x, bpm=96, start=0.5)
        edits = [e for e in report["edits"] if e["kind"] == "timing"]
        assert len(edits) >= (5 if kind == "click" else 0)
        assert len(edits) >= 5 or any("hidden" in w for w in report["warnings"])


@pytest.mark.parametrize("midi", [28, 31, 32, 33, 34, 35, 43, 47])
def test_a_held_note_is_not_hum(tmp_path, midi):
    t = np.arange(2 * make.RATE) / make.RATE
    f = 440 * 2 ** ((midi - 69) / 12)
    note = sum(a * np.sin(2 * np.pi * f * k * t + k) for k, a in ((1, 1), (2, 0.8), (3, 0.35))) * np.exp(-t / 60)
    note[:96] *= np.linspace(0, 1, 96)
    note[-240:] *= np.linspace(1, 0, 240)
    assert take(tmp_path, 0.08 * np.tile(note, 6))["hum"] is None


def test_far_quieter_notes_are_named(tmp_path):
    spots = (5, 13, 22, 31, 40, 51)
    x, _, _ = make_click.make(502, 100, "click", gain=dict(zip(spots, (-13, -13, -14, -15, -16, -18))))
    report = take(tmp_path, x, bpm=100, start=0.5)
    assert report["ghost_notes"] == 6 and any("bar 1 beat 3.3" in w for w in report["warnings"])
    x, _, _ = make_click.make(503, 100, "click", gain={i: -14.0 for i in range(1, 64, 2)})
    report = take(tmp_path, x, bpm=100, start=0.5)
    assert report["ghost_notes"] == 32 and not [e for e in report["edits"] if e["kind"] == "level"]


def test_a_late_note_in_fast_16ths_is_judged(tmp_path):
    """The next note follows soon after a late one; that is no reason to call its start unclear."""
    late = {i: v for i, v in zip((9, 26, 43, 60, 77, 94), (20, 30, 45, 20, 30, 45))}
    for bpm in (110, 126):
        x, times, slots = make_click.make(931, bpm, "click", bars=8, late=late, pattern=[k / 4 for k in range(16)], jit=1.0)
        edits = [e for e in take(tmp_path, x, bpm=bpm, start=0.5)["edits"] if e["kind"] == "timing"]
        found = sum(any(abs(e["time_s"] - times[i]) < 0.01 and abs(e["amount"] - v) < 5 for e in edits) for i, v in late.items())
        assert found == len(late) == len(edits), (bpm, edits)


@pytest.mark.parametrize("bpm, length", [(84, 0.1), (100, 0.08), (120, 0.08)])
def test_short_notes_are_not_called_quiet(tmp_path, bpm, length):
    """Played evenly, every third note short: the silence after a short note once counted as part of its level."""
    rng = np.random.default_rng(5)
    x = np.zeros(int((0.5 + 32 * 30 / bpm + 1) * make.RATE))
    for i in range(32):
        note = make_click.note(41.2 if i % 4 else 55.0, length if i % 3 == 1 else 0.8 * 30 / bpm, rng)
        note[-480:] *= np.linspace(1, 0, 480)
        at = int((0.5 + i * 30 / bpm) * make.RATE)
        x[at: at + len(note)] += note * (0.09 / np.sqrt(np.mean(note[: int(0.06 * make.RATE)] ** 2)))
    assert not take(tmp_path, x, bpm=bpm, start=0.5)["edits"]


def test_every_unjudged_note_is_counted(tmp_path):
    x, times, _ = make_click.make(502, 100, "click", gain={i: -14.0 for i in range(1, 64, 4)})
    warning = next(w for w in take(tmp_path, x, bpm=100, start=0.5)["warnings"] if "far quieter" in w)
    assert warning.startswith("16 notes") and "and 8 more" in warning


def test_level_faults_in_overlapping_notes(tmp_path):
    """The tail of a louder note once hid that the next one was too quiet."""
    gain = dict(zip((4, 11, 18, 25, 32, 39, 46, 53), (-6, -7, -8, -9, 6, 7, 8, 9)))
    hits = 0
    for seed in (941, 950, 951, 952):  # in 941 two of the quiet notes are not found at all: a known limit
        x, times, _ = make_click.make(seed, 100, "legato", gain=gain)
        edits = [e for e in take(tmp_path, x, bpm=100, start=0.5)["edits"] if e["kind"] == "level"]
        hits += sum(any(abs(e["time_s"] - times[i]) < 0.03 and abs(e["amount"] - v) <= 3 for e in edits) for i, v in gain.items())
        assert len(edits) <= 8
    assert hits >= 29, hits
