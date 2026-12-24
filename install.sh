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
