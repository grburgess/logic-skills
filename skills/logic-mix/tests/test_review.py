"""Checks of the review page's content file, the path in particular. No audio is read."""
import sys
import zipfile
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_review import validate, write_zip  # noqa: E402


def content():
    def step(sid, **extra):
        return {"id": sid, "num": sid, "stage": "a", "title": "t", "do": "d", "where": "page", "decides": "x",
                "bars": [[1, 5]], "answers": [{"value": "yes"}, {"value": "no"}], **extra}
    return {"song": "s", "tempo": 120, "beats_per_bar": 4, "end_bar": 8, "sections": [], "output_gain_db": 0,
            "people": [], "plan": [{"id": "1"}],
            "path": {"stages": [{"id": "a"}], "pressure": [{"bar": 3, "label": "p"}],
                     "steps": [step("A"), step("B", needs=[{"step": "A", "is": ["no"], "why": "w"}])],
                     "relations": [{"from": "A", "to": "B", "short": "s", "text": "t"}]}}


def test_good_path_and_no_path_pass():
    assert validate(content(), set()) == []
    bare = content()
    del bare["path"]
    assert validate(bare, set()) == []


def broken(change):
    data = content()
    change(data["path"])
    return "\n".join(validate(data, set()))


@pytest.mark.parametrize("change, message", [
    (lambda p: p["steps"][1]["needs"][0].update(step="Z"), 'unknown step id "Z"'),
    (lambda p: p["relations"][0].update(to="Z"), 'unknown step id "Z"'),
    (lambda p: p["steps"][0].update(needs=[{"step": "B", "settled": True}]), "circular conditions"),
    (lambda p: p["steps"][0].update(any_done={"ids": ["B"], "why": "w"}), "circular conditions"),
    (lambda p: p["steps"][0].update(bars=[[1, 40]]), "outside the song"),
    (lambda p: p["steps"][0].update(plays=[{"bars": [0, 2]}]), "outside the song"),
    (lambda p: p["pressure"][0].update(bar=99), "outside the song"),
    (lambda p: p["steps"][1]["needs"][0].update({"is": ["maybe"]}), "is not an answer of step A"),
    (lambda p: p["steps"][0].update(plays=[{"bars": [1, 2], "preview": "nope"}]), 'unknown preview "nope"'),
    (lambda p: p["steps"][0].update(links=[{"row": "9"}]), 'unknown row "9"'),
    (lambda p: p["steps"].append(dict(p["steps"][0])), "unique ids"),
])
def test_bad_paths_are_named(change, message):
    assert message in broken(change)


def test_zip_is_complete_replaced_cleanly_and_private_text_blocks_it(tmp_path):
    clip = tmp_path / "mix.m4a"
    clip.write_bytes(b"a")
    path = tmp_path / "s.zip"
    for text in ("first", "second"):
        assert write_zip(path, "s", text, [clip]) == path
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        assert sorted(z.namelist()) == ["s/audio/mix.m4a", "s/index.html"]
        assert z.read("s/index.html") == b"second"
    assert list(tmp_path.glob("*.part")) == []
    assert write_zip(path, "s", f"see {Path.home()}/x", [clip]) is None
    assert not path.exists()
