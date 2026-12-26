#!/bin/bash
# Run every test file of every skill at the same time. None of them touches Logic.
cd "$(dirname "$0")"
python=(uv run --no-project --with numpy --with scipy --with pytest python)
pids=()
for file in skills/*/tests/test_*.py; do
  skill="$(dirname "$(dirname "$file")")"
  run=("${python[@]}"); [ -f "$skill/pyproject.toml" ] && run=(uv run --project . python)   # a skill with its own env
  ( cd "$skill" && "${run[@]}" -m pytest -q -p no:cacheprovider "tests/$(basename "$file")" 2>&1 | grep -E '^(FAILED|ERROR|E  )|passed|failed|error' | sed "s#^#$(basename "$file"): #"; exit "${PIPESTATUS[0]}" ) & pids+=($!)
done
( "${python[@]}" -m pytest -q -p no:cacheprovider site/test_check_docs.py 2>&1 | grep -E '^(FAILED|ERROR|E  )|passed|failed|error' | sed "s#^#site: #"; exit "${PIPESTATUS[0]}" ) & pids+=($!)
status=0; for pid in "${pids[@]}"; do wait "$pid" || status=1; done; exit $status
