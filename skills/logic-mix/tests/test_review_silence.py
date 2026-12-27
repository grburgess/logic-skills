"""A bounce that is exactly its stems leaves digital silence once they are taken out. Live 2026-12-27: that became NaN and no page was built."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_review as br


def test_an_exact_sum_passes_with_nothing_left_over():
    rng = np.random.default_rng(1)
    n = 40 * br.SR
    a = np.round(rng.normal(0, 0.1, (n, 2)) * 2**15) / 2**15
    b = np.round(rng.normal(0, 0.1, (n, 2)) * 2**15) / 2**15
    a[: n // 2] = 0
    b[n // 2:] = 0
    fitted, stats = br.validate_path(a + b, {"a": a, "b": b}, {"a": 0.0, "b": 0.0}, {}, "a", slice(0, n))
    assert stats["passed"] and stats["leftover_db"] == [-60, -60]
