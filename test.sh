#!/bin/bash
# Run every skill's tests at the same time. None of them touches Logic.
cd "$(dirname "$0")"
python="${PYTHON:-$HOME/micromamba/bin/python3}"
pids=()
for skill in skills/*/tests; do ( cd "$skill/.." && "$python" -m pytest -q -p no:cacheprovider 2>&1 | tail -3 | sed "s#^#$(basename "$(dirname "$skill")"): #"; exit "${PIPESTATUS[0]}" ) & pids+=($!); done
status=0; for pid in "${pids[@]}"; do wait "$pid" || status=1; done; exit $status
