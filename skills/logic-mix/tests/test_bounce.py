"""Logic shows a project's window with or without ".logicx": found live 2026-12-27, when the mix scripts knew only one form."""
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.mark.parametrize("name", ["bounce.applescript", "group_bounce.applescript"])
def test_both_window_titles_are_accepted(name):
    text = (SCRIPTS / name).read_text()
    assert ('if item 1 of trackWindows is not (projectName & " - Tracks") and item 1 of trackWindows is not '
            '(projectName & ".logicx - Tracks") then') in text


@pytest.mark.parametrize("path", [SCRIPTS / "bounce.applescript", SCRIPTS / "group_bounce.applescript",
                                  SCRIPTS.parents[1] / "logic-master" / "scripts" / "bounce_master.applescript"])
def test_a_metronome_that_is_on_stops_the_bounce(path):
    """Live 2026-12-27: Logic bounced its click into the file, 25 dB under the music, and nothing said so."""
    lines = [line.strip() for line in path.read_text().splitlines()]
    check = lines.index("set metronome to my metronomeState()")
    assert lines[check + 1].startswith('if metronome is "on" then error')
    assert check < next(i for i, line in enumerate(lines) if 'menu item "Bounce"' in line)


@pytest.mark.parametrize("name", ["bounce.applescript", "group_bounce.applescript"])
def test_a_throwaway_test_copy_may_be_bounced(name):
    """Live 2026-12-27: live.py accepts "throwaway - NAME", the bounce refused it, so a patched copy was used."""
    guard = next(line for line in (SCRIPTS / name).read_text().splitlines() if "not marked as a copy" in line)
    assert 'projectName does not start with "throwaway - "' in guard
