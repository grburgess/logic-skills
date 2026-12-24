#!/usr/bin/env python3
"""What a cut did at single frequencies: tone_level.py <before.wav> <after.wav> --hz 33 37. Reads only.

In one live case the Linear Phase EQ did not do what its drawn curve showed (one cut, one song, 2026-12-23:
-2 dB at Q 5.9 on 33 Hz gave -0.55 dB). Prints after minus before, in a band 1 Hz either side of each frequency.
"""
import argparse
import sys

import numpy as np
from scipy.signal import welch

sys.dont_write_bytecode = True
from lr_check import load  # noqa: E402


def levels(path, hz):
    rate, x = load(path)
    f, p = welch(x, rate, nperseg=min(65536, len(x)), axis=0)
    total = p.sum(axis=1)
    return [10 * np.log10(max(total[(f >= h - 1) & (f <= h + 1)].sum(), 1e-30)) for h in hz]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--hz", type=float, nargs="+", required=True)
    args = parser.parse_args()
    for hz, a, b in zip(args.hz, levels(args.before, args.hz), levels(args.after, args.hz)):
        print(f"{hz:g} Hz: {b - a:+.2f} dB")


if __name__ == "__main__":
    main()
