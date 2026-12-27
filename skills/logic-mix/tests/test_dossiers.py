"""The advisers read their dossiers by line number, so every contents line must point at its section."""
import re
from pathlib import Path

import pytest

PRODUCERS = Path(__file__).resolve().parents[3] / "producers"
ROW = re.compile(r"^(?:- (?P<a>.+): offset (?P<b>\d+), limit (?P<c>\d+)|\| (?P<d>.+?) \| (?P<e>\d+) \| (?P<f>\d+) \|)$")


@pytest.mark.parametrize("name", ["rick-rubin", "brendan-obrien", "trent-reznor", "mastering-engineer", "bass-engineer", "synth-engineer",
                                  "drum-designer", "alan-moulder", "atticus-ross", "keith-hillebrandt"])
def test_contents_point_at_every_section(name):
    lines = (PRODUCERS / f"{name}.md").read_text().splitlines()
    rows = [m for m in map(ROW.match, lines[:32]) if m]
    assert len(rows) >= 10
    for m in rows:
        title, start, count = m["a"] or m["d"], int(m["b"] or m["e"]), int(m["c"] or m["f"])
        assert lines[start - 1] == f"## {title}"
        body = lines[start : start - 1 + count]
        assert not any(l.startswith("## ") for l in body)
    last = rows[-1]
    assert int(last["b"] or last["e"]) + int(last["c"] or last["f"]) - 1 == len(lines)
