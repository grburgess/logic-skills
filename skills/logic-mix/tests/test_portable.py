"""The skills must run on any Mac: no path of one person's home folder, and no Python that only they have."""
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TIED = re.compile(r"/Users/(?!<)\w+|micromamba")


def test_no_file_is_tied_to_one_mac():
    files = subprocess.run(["git", "ls-files", "agents", "producers", "skills", "install.sh", "test.sh"],
                           cwd=REPO, capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(files) > 50
    found = []
    for name in files:
        path = REPO / name
        if path == Path(__file__).resolve() or path.suffix not in {".md", ".py", ".sh", ".toml", ".applescript", ".html"}:
            continue
        found += [f"{name}:{n}" for n, line in enumerate(path.read_text().splitlines(), 1) if TIED.search(line)]
    assert not found, found


def test_no_tilde_inside_double_quotes_in_a_command():
    """The shell leaves "~/x" as it is, so such a command looks for a folder called ~."""
    found = []
    for path in [*REPO.glob("skills/**/*.md"), *REPO.glob("agents/*.md")]:
        found += [f"{path.name}:{n}" for n, line in enumerate(path.read_text().splitlines(), 1)
                  if re.match(r"\s*`?(uv|python3|osascript|cd|PY)\b", line) and re.search(r'"~/', line)]
    assert not found, found
