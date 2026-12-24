#!/usr/bin/env python3
"""Side/mid level in dB per section, for one or more files side by side. Reads only.

side_mid.py <file.wav> [<file.wav> ...]

Sections are the same equal slices as logic-mix's measure.py. "none" means no side or no mid signal.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True  # leave nothing in logic-mix
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "logic-mix" / "scripts"))

from measure import SECTIONS, db, ffmpeg, read_format  # noqa: E402


def sections(path):
    """(start seconds, side/mid dB) for each section of a stereo file."""
    fmt = read_format(path)
    if fmt["channels"] != 2:
        raise RuntimeError(f"not a stereo file: {path}")
    x = np.frombuffer(ffmpeg(path, "-c:a", "pcm_f64le", "-f", "f64le").stdout, dtype="<f8").reshape(-1, 2)
    mid, side = (x[:, 0] + x[:, 1]) / 2, (x[:, 0] - x[:, 1]) / 2
    edges = np.linspace(0, len(x), SECTIONS + 1).astype(int)
    rows = []
    for a, b in zip(edges[:-1], edges[1:]):
        m, s = np.dot(mid[a:b], mid[a:b]), np.dot(side[a:b], side[a:b])
        rows.append((a / fmt["sample_rate"], db(s / m, 10) if m > 0 else None))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    try:
        columns = [sections(path) for path in args.files]
    except RuntimeError as error:
        raise SystemExit(str(error))
    print("start_s  " + "  ".join(Path(path).name for path in args.files))
    for row in zip(*columns):
        print(f"{row[0][0]:.1f}  " + "  ".join("none" if v is None else str(v) for _, v in row))


if __name__ == "__main__":
    main()
