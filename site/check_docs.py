#!/usr/bin/env python3
"""Does the website still match the repo? site/check_docs.py [repo folder]. test.sh runs it.

Every skill, adviser and agent has its place; every path, script and link the pages name exists; what the repo calls
unproven is called unproven on its page; nothing private is on a page. Prints page:line for each fault, exit 1."""
import json
import re
import sys
from pathlib import Path

REPO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
PAGES = REPO / "site/src/content/docs"
SKILLS = {"logic-mix": "mix", "logic-master": "master", "logic-record": "record", "logic-drums": "drums", "logic-ask": "ask", "song-read": "read-a-song"}
AGENTS = {"rick-rubin-producer": "The producer", "brendan-obrien-engineer": "The mix engineer", "trent-reznor-consultant": "The consultant",
          "mastering-engineer": "The mastering engineer", "bass-engineer": "The bass engineer", "synth-engineer": "The synth engineer",
          "drum-designer": "The drum designer", "alan-moulder-engineer": "The second mix engineer",
          "atticus-ross-arranger": "The arranger", "keith-hillebrandt-sound-designer": "The sound designer", "logic-intern": "The intern"}
UNPROVEN = re.compile(r"not proven live|proven live on a real take yet|no real song yet", re.I)
SAYS_SO = re.compile(r":::caution\[Not used on", re.I)
PRIVATE = re.compile(r"/Users/(?!<)\w+|home_setup|[\w.]+@(?!v?\d)[\w-]+\.\w+|\b192\.168\.")

EXAMPLES = json.loads((REPO / "site/src/data/listen.json").read_text())
faults = []


def fault(where, line, text):
    faults.append(f"{where}:{line}: {text}")


pages = {p.stem: p.read_text() for p in sorted(PAGES.glob("*.md*"))}
pages["index"] = (REPO / "site/src/pages/index.astro").read_text()

for folder in sorted(p.parent.name for p in (REPO / "skills").glob("*/SKILL.md")):
    page = SKILLS.get(folder)
    if page not in pages:
        fault("site", 0, f"skill {folder} has no page: write one and name it in SKILLS")
        continue
    if f"skills/{folder}" not in pages["developers"]:
        fault("developers.md", 0, f"skills/{folder} is not listed")
    status = bool(UNPROVEN.search((REPO / "skills" / folder / "SKILL.md").read_text()[:2500]))
    if status != bool(SAYS_SO.search(pages[page][:900])):
        fault(f"{page}.md", 1, f"{folder} is {'unproven' if status else 'no longer called unproven'} in its SKILL.md, the page says otherwise")
for agent in sorted(p.stem for p in (REPO / "agents").glob("*.md")):
    if agent not in AGENTS or AGENTS[agent] not in pages["advisers"]:
        fault("advisers.md", 0, f"agent {agent} is not explained: name it in AGENTS")

for example in EXAMPLES:
    for version in example["versions"]:
        if not (REPO / "site/public/listen" / version["file"]).exists():
            fault("listen.json", 0, f"no such file: {version['file']}")

checked = 0
for kind in re.findall(r"/logic-skills/samples/([\w-]+)/", pages.get("samples", "")):
    checked += 1
    if not (REPO / "site/public/samples" / kind / "index.html").exists():
        fault("samples.md", 0, f"no such sample: {kind}")
for name, text in pages.items():
    for n, line in enumerate(text.splitlines(), 1):
        for hit in PRIVATE.finditer(line):
            fault(name, n, f"private: {hit[0]}")
        for path in re.findall(r"(?:github\.com/grburgess/logic-skills/blob/main/|`|~/coding/projects/logic-skills/)((?:skills|docs|agents|producers|site)/[\w./-]+|(?:install|test)\.sh)", line):
            checked += 1
            if not (REPO / path).exists():
                fault(name, n, f"does not exist: {path}")
        for script in re.findall(r"[`>]([\w-]+\.(?:py|sh|applescript))[`<]", line):
            checked += 1
            if not (REPO / script).exists() and not list(REPO.glob(f"skills/*/scripts/{script}")):
                fault(name, n, f"no such script: {script}")
        for page, anchor in re.findall(r"(?<!grburgess)/logic-skills/([\w-]+)/(?:#([\w-]+))?", line):
            checked += 1
            heads = {e["id"] for e in EXAMPLES} if page == "listen" else {re.sub(r"[^\w -]", "", h.lower()).strip().replace(" ", "-") for h in re.findall(r"^#+ (.+)$", pages.get(page, ""), re.M)}
            if page not in pages or (anchor and anchor not in heads):
                fault(name, n, f"dead link: {page}#{anchor}")

print("\n".join(faults) or f"site: 0 faults ({len(pages)} pages, {checked} paths, scripts and links)")
sys.exit(bool(faults))
