#!/bin/bash
# Run every test file of every skill at the same time. None of them touches Logic.
cd "$(dirname "$0")"
python="${PYTHON:-$HOME/micromamba/bin/python3}"
pids=()
for file in skills/*/tests/test_*.py; do
  skill="$(dirname "$(dirname "$file")")"
  ( cd "$skill" && "$python" -m pytest -q -p no:cacheprovider "tests/$(basename "$file")" 2>&1 | grep -E '^(FAILED|ERROR|E  )|passed|failed|error' | sed "s#^#$(basename "$file"): #"; exit "${PIPESTATUS[0]}" ) & pids+=($!)
done
status=0; for pid in "${pids[@]}"; do wait "$pid" || status=1; done; exit $status
