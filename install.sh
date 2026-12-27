#!/bin/bash
# Link every skill, agent and producer in this repo into ~/.claude. Safe to run again.
# It never replaces a real file or folder: it names it and stops.
set -euo pipefail
repo="$(cd "$(dirname "$0")" && pwd)"
claude="${CLAUDE_HOME:-$HOME/.claude}"
for kind in skills agents producers; do
  mkdir -p "$claude/$kind"
  for source in "$repo/$kind"/*; do
    [ -e "$source" ] || continue
    target="$claude/$kind/$(basename "$source")"
    if [ -L "$target" ] && [ "$(readlink "$target")" = "$source" ]; then continue; fi
    if [ -e "$target" ] || [ -L "$target" ]; then echo "already there, not replaced: $target" >&2; exit 1; fi
    ln -s "$source" "$target"
    echo "linked $target"
  done
done
# The advisers' notebooks are about one person's songs, so they live only on this computer, never in the repo.
if [ -L "$claude/producers/notebooks" ]; then echo "notebooks must be a real folder, not a link: $claude/producers/notebooks" >&2; exit 1; fi
mkdir -p "$claude/producers/notebooks"
for name in rick-rubin brendan-obrien trent-reznor mastering-engineer bass-engineer synth-engineer drum-designer alan-moulder atticus-ross keith-hillebrandt shared; do
  page="$claude/producers/notebooks/$name.md"
  if [ ! -e "$page" ]; then printf '# Notebook: %s\n\nNo songs yet.\n' "$name" > "$page"; echo "started $page"; fi
done
