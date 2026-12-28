"""check_docs.py finds nothing in the repo as it is, and finds each planted fault."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def check(repo):
    done = subprocess.run([sys.executable, str(REPO / "site/check_docs.py"), str(repo)], capture_output=True, text=True)
    return done.returncode, done.stdout


@pytest.fixture
def copy(tmp_path):
    for part in ("skills", "agents", "producers", "docs", "site"):
        shutil.copytree(REPO / part, tmp_path / part, ignore=shutil.ignore_patterns("node_modules", "dist", ".astro", ".venv", "__pycache__"))
    for part in ("install.sh", "test.sh"):
        shutil.copy(REPO / part, tmp_path / part)
    return tmp_path


def swap(path, old, new):
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))


def test_the_repo_as_it_is(copy):
    assert check(copy)[0] == 0, check(copy)[1]


PAGES = "site/src/content/docs/"


@pytest.mark.parametrize("plant, expect", [
    (lambda r: ((r / "skills/logic-new").mkdir(), (r / "skills/logic-new/SKILL.md").write_text("x")), "skill logic-new has no page"),
    (lambda r: (r / "agents/new-one.md").write_text("x"), "agent new-one is not explained"),
    (lambda r: (r / "skills/logic-mix/scripts/folders.py").rename(r / "skills/logic-mix/scripts/places.py"), "folders.py"),
    (lambda r: swap(r / "skills/logic-ask/SKILL.md", "no real song yet", "used on songs"), "no longer called unproven"),
    (lambda r: swap(r / (PAGES + "record.md"), ":::caution[Not used on", ":::note[Used on"), "record.md:1"),
    (lambda r: swap(r / (PAGES + "mix.md"), "(/logic-skills/master/)", "(/logic-skills/mastering/)"), "dead link: mastering"),
    (lambda r: swap(r / (PAGES + "a-song.md"), "#their-notebooks", "#notebooks"), "dead link: advisers#notebooks"),
    (lambda r: (r / "site/public/listen/mix-after.mp3").unlink(), "no such file: mix-after.mp3"),
    (lambda r: swap(r / (PAGES + "safety.md"), "Claude moves", "/Users/somebody/x Claude moves"), "private: /Users/somebody"),
    (lambda r: (r / "site/public/samples/ideas/index.html").unlink(), "no such sample: ideas"),
])
def test_planted_faults_are_found(copy, plant, expect):
    plant(copy)
    code, said = check(copy)
    assert code == 1 and expect in said, said
