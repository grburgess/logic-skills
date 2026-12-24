"""bass_check.py leaves clean takes of the second generator alone."""
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "scripts"), str(HERE)]

import bass_check  # noqa: E402
import make_bass as make  # noqa: E402
import make_string  # noqa: E402


def take(folder, x, **more):
    return bass_check.check(make.write(folder / "b.wav", x), **more)["take"]


@pytest.mark.parametrize("more", [{"bright": 220}, {"bright": 6000}, {"ghost": True}, {"slide": True},
                                  {"notes": (23, 25, 26, 28, 30)}, {"style": "16th"}, {"style": "rests"}])
def test_clean_strings_give_no_edits(tmp_path, more):
    for seed, bpm in ((61, 108), (62, 84), (63, 128)):
        x = make_string.song(seed, bpm, bars=6, **more)[0]
        report = take(tmp_path, x, bpm=bpm, start=0.5)
        assert report["edits"] == [], (seed, report["edits"])
        if more.get("ghost"):  # 70 ms long and 10 dB down: named as ghosts or as unclear, never silently passed
            assert any("far quieter" in w or "unclear" in w for w in report["warnings"])
        else:
            assert report["ghost_notes"] == 0
