"""Known-answer tests for low_end.py on made-up kicks and basses."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile

sys.dont_write_bytecode = True
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "low_end.py"
sys.path.insert(0, str(SCRIPT.parent))

from low_end import analyse, summary  # noqa: E402

R = 44100
HITS = np.arange(0.5, 12, 0.5)
N = R * 12


def place(hit, times=HITS, late=0.0):
    x = np.zeros(N + R)
    for t in times:
        i = int(round((t + late) * R))
        x[i: i + len(hit)] += hit
    return x[:N]


def kick_hit(hz=60, start=0.0):
    t = np.arange(int(0.25 * R)) / R
    click = np.random.default_rng(0).standard_normal(len(t)) * np.exp(-t / 0.002) * 0.3
    return 0.5 * np.sin(2 * np.pi * hz * t + start) * np.exp(-t / 0.08) + click


def bass(hz, phase=0.0):
    """A held note that starts again with every kick, at a phase given per hit."""
    t = np.arange(int(0.4 * R)) / R
    x = np.zeros(N + R)
    for k, at in enumerate(HITS):
        p = phase[k] if np.ndim(phase) else phase
        i = int(round(at * R))
        x[i: i + len(t)] += 0.3 * np.sin(2 * np.pi * hz * t + p) * np.exp(-t / 0.4)
    return x[:N]


def files(folder, **parts):
    out = {}
    for name, x in parts.items():
        out[name] = str(folder / f"{name}.wav")
        wavfile.write(out[name], R, np.column_stack([x, x]).astype(np.float32))
    return out


def one(result, a, b):
    return next(p for p in result["pairs"] if (p["a"], p["b"]) == (a, b))


def test_bass_with_the_kick_is_fine(tmp_path):
    f = files(tmp_path, kick=place(kick_hit()), bass=bass(60))
    assert one(analyse(f["kick"], [f["bass"]]), "kick", "bass")["verdict"] == "fine"


def test_opposite_bass_is_a_polarity_problem_and_flip_is_better(tmp_path):
    f = files(tmp_path, kick=place(kick_hit()), bass=bass(60, np.pi))
    p = one(analyse(f["kick"], [f["bass"]]), "kick", "bass")
    assert p["verdict"] == "try polarity"
    assert p["change_db"] < -3 and p["flipped_db"] > 1.5


def test_bass_that_lands_differently_each_time_is_not_a_polarity_problem(tmp_path):
    """Half the hits cancel and half add: a flip only swaps which half."""
    f = files(tmp_path, kick=place(kick_hit()), bass=bass(60, np.where(np.arange(len(HITS)) % 2, np.pi, 0.0)))
    assert one(analyse(f["kick"], [f["bass"]]), "kick", "bass")["verdict"] == "varies"


def test_quiet_bass_is_not_judged(tmp_path):
    f = files(tmp_path, kick=place(kick_hit()), bass=0.02 * bass(60, np.pi))
    assert one(analyse(f["kick"], [f["bass"]]), "kick", "bass")["verdict"] == "not comparable"


@pytest.mark.parametrize("ms", [6, -6])
def test_late_layer_gives_the_shift_that_lines_it_up(tmp_path, ms):
    """8.3 ms is half a cycle at 60 Hz, so 6 ms apart costs level; the shift must undo it."""
    f = files(tmp_path, kick=place(kick_hit()), sample=place(kick_hit(), late=ms / 1000))
    p = one(analyse(f["kick"], [], [[f["kick"], f["sample"]]]), "kick", "sample")
    assert p["verdict"] in ("try a shift", "try polarity")
    assert p["best_shift_ms"] == pytest.approx(-ms, abs=0.5)
    assert p["shifted_db"] > 2.5


def test_kick_lift_falls_when_a_held_bass_fills_the_gaps(tmp_path):
    k = place(kick_hit())
    held = 0.4 * np.sin(2 * np.pi * 70 * np.arange(N) / R)
    f = files(tmp_path, kick=k, held=held, clear=k, full=k + held)
    clear, full = (analyse(f["kick"], [f["held"]], mix=f[m])["kick_lift_db"] for m in ("clear", "full"))
    assert clear > full + 6


def test_command_line_writes_both_files_and_never_overwrites(tmp_path):
    f = files(tmp_path, kick=place(kick_hit()), bass=bass(60, np.pi))
    out = tmp_path / "low.json"
    go = lambda: subprocess.run([sys.executable, "-B", str(SCRIPT), "--kick", f["kick"], "--low", f["bass"], "--out", str(out)],
                                capture_output=True, text=True)
    first = go()
    assert first.returncode == 0, first.stderr
    assert "polarity" in out.with_suffix(".md").read_text()
    assert json.loads(out.read_text())["hits"] == len(HITS)
    assert go().returncode != 0


def test_too_few_hits_says_so(tmp_path):
    f = files(tmp_path, kick=place(kick_hit(), HITS[:2]), bass=bass(60))
    with pytest.raises(SystemExit, match="kick hits"):
        analyse(f["kick"], [f["bass"]])


def test_summary_names_what_was_not_checked(tmp_path):
    f = files(tmp_path, kick=place(kick_hit()), bass=bass(60))
    assert "Not checked" in summary(analyse(f["kick"], [f["bass"]]))
