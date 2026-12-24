#!/usr/bin/env python3
"""Is an export the approved sound? null_check.py <approved.wav> <export.wav>. Reads only.

Subtracts one file from the other. Dither alone leaves a very small difference (measured live
2026-12-23: -120.7 dBFS peak). The -100 dBFS line is our choice. Exit 1 if above it or the lengths differ.
It cannot show whether the export was dithered: read that in the Bounce dialog.
If the approved file has samples over 0 dBFS, a 24-bit export must clip there: that is said, and the
export is also compared with the approved file clipped at 0 dBFS. The verdict on the first line and the
exit status stay those of the unclipped comparison.
"""
import argparse
import sys

import numpy as np

sys.dont_write_bytecode = True
from lr_check import load  # noqa: E402

LIMIT_DBFS = -100


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("approved")
    parser.add_argument("export")
    args = parser.parse_args()
    (rate, a), (other, b) = load(args.approved), load(args.export)
    if rate != other:
        raise SystemExit(f"DIFFERENT: sample rates {rate} and {other}")
    n = min(len(a), len(b))

    def compare(reference):
        peak = 20 * np.log10(max(np.abs(reference[:n] - b[:n]).max(), 1e-15))
        same = len(a) == len(b) and peak <= LIMIT_DBFS
        return same, f"difference peak {peak:.1f} dBFS: {'SAME SOUND' if same else 'DIFFERENT'}"

    same, text = compare(a)
    print(f"samples {len(a)} and {len(b)}, {text}")
    over = int((np.abs(a) > 1).sum())
    if over:
        print(f"WARNING: {args.approved} has {over} samples over 0 dBFS (highest +{20 * np.log10(np.abs(a).max()):.2f}): "
              "a 24-bit file must clip there")
        print(f"against it clipped at 0 dBFS, {compare(np.clip(a, -1, 1))[1]}")
    sys.exit(0 if same else 1)


if __name__ == "__main__":
    main()
