"""The advisers' notebooks stay short and separate, and every adviser reads its own."""
import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
NOTEBOOKS = Path.home() / ".claude" / "producers" / "notebooks"  # local only, made by install.sh
AGENTS = {
    "rick-rubin-producer": "rick-rubin",
    "brendan-obrien-engineer": "brendan-obrien",
    "trent-reznor-consultant": "trent-reznor",
    "mastering-engineer": "mastering-engineer",
    "bass-engineer": "bass-engineer",
    "synth-engineer": "synth-engineer",
    "drum-designer": "drum-designer",
    "alan-moulder-engineer": "alan-moulder",
    "atticus-ross-arranger": "atticus-ross",
    "keith-hillebrandt-sound-designer": "keith-hillebrandt",
}


@pytest.mark.parametrize("agent,notebook", AGENTS.items())
def test_agent_reads_its_own_notebook_and_the_shared_page_only(agent, notebook):
    text = (REPO / "agents" / f"{agent}.md").read_text()
    named = {n for n in [*AGENTS.values(), "shared"] if f"producers/notebooks/{n}.md" in text}
    assert named == {notebook, "shared"}


@pytest.mark.parametrize("agent", AGENTS)
def test_agent_cannot_write(agent):
    assert "\ntools: Read\n" in (REPO / "agents" / f"{agent}.md").read_text()


def test_notebooks_are_not_in_the_repo():
    assert not (REPO / "producers" / "references").exists()  # profiles of the user's reference records
    assert not (REPO / "producers" / "notebooks").exists()


def test_install_starts_empty_notebooks_and_keeps_written_ones(tmp_path):
    install = lambda: subprocess.run(["bash", REPO / "install.sh"], env={**os.environ, "CLAUDE_HOME": str(tmp_path)}, check=True)
    install()
    pages = tmp_path / "producers" / "notebooks"
    assert {p.stem for p in pages.iterdir()} == {*AGENTS.values(), "shared"}
    (pages / "shared.md").write_text("mine")
    install()
    assert (pages / "shared.md").read_text() == "mine"


@pytest.mark.parametrize("notebook,limit", [*((n, 600) for n in AGENTS.values()), ("shared", 250)])
def test_notebook_is_short(notebook, limit):
    assert len((NOTEBOOKS / f"{notebook}.md").read_text().split()) <= limit
