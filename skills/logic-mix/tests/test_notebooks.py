"""The advisers' notebooks stay short and separate, and every adviser reads its own."""
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
NOTEBOOKS = REPO / "producers" / "notebooks"
AGENTS = {
    "rick-rubin-producer": "rick-rubin",
    "brendan-obrien-engineer": "brendan-obrien",
    "trent-reznor-consultant": "trent-reznor",
}


@pytest.mark.parametrize("agent,notebook", AGENTS.items())
def test_agent_reads_its_own_notebook_and_the_shared_page_only(agent, notebook):
    text = (REPO / "agents" / f"{agent}.md").read_text()
    named = {n for n in [*AGENTS.values(), "shared"] if f"producers/notebooks/{n}.md" in text}
    assert named == {notebook, "shared"}


@pytest.mark.parametrize("agent", AGENTS)
def test_agent_cannot_write(agent):
    assert "\ntools: Read\n" in (REPO / "agents" / f"{agent}.md").read_text()


@pytest.mark.parametrize("notebook,limit", [*((n, 600) for n in AGENTS.values()), ("shared", 250)])
def test_notebook_is_short(notebook, limit):
    assert len((NOTEBOOKS / f"{notebook}.md").read_text().split()) <= limit
