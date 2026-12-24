#!/usr/bin/env python3
"""Compare sections of one song by band: section_bands.py <file> --sections "name=start-end,..." [--ref NAME]

Times are seconds. Prints each band's level in dB, the difference from --ref (default: the first
section), and punch: how far the 60-120 Hz hits stand above the typical level in that band.
Levels are energy per band on the average of left and right power, so width does not hide anything.
"""
import argparse
import subprocess

import numpy as np
from scipy.signal import butter, sosfiltfilt, welch

BANDS = [(20, 60), (60, 90), (90, 120), (120, 250), (250, 500), (500, 2000), (2000, 5000), (5000, 10000), (10000, 20000)]


def load(path):
    rate = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
                               "-of", "csv=p=0", path], capture_output=True, text=True, check=True).stdout)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-ac", "2", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return rate, np.frombuffer(raw, np.float32).reshape(-1, 2).astype(float)


def db(power):
    return 10 * np.log10(max(power, 1e-20))


def bands(x, rate):
    f, p = welch(x, rate, nperseg=min(16384, len(x)), axis=0)
    p = p.mean(axis=1)
    return [db(p[(f >= lo) & (f < hi)].sum() * (f[1] - f[0])) for lo, hi in BANDS]


def punch(x, rate):
    low = sosfiltfilt(butter(4, (60, 120), "bandpass", fs=rate, output="sos"), x, axis=0)
    n = int(rate * 0.02)
    power = (low[: len(low) // n * n] ** 2).mean(axis=1).reshape(-1, n).mean(axis=1)
    return db(np.percentile(power, 95)) - db(np.percentile(power, 50))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file")
    parser.add_argument("--sections", required=True)
    parser.add_argument("--ref")
    args = parser.parse_args()
    rate, audio = load(args.file)
    table = {}
    for part in args.sections.split(","):
        name, span = part.split("=")
        start, end = map(float, span.split("-"))
        if not 0 <= start < end <= len(audio) / rate:
            raise SystemExit(f"section {name!r} is outside the file ({len(audio) / rate:.1f} s)")
        x = audio[int(start * rate): int(end * rate)]
        table[name] = bands(x, rate) + [punch(x, rate)]
    ref = args.ref or next(iter(table))
    if ref not in table:
        raise SystemExit(f"no section named {ref!r}")
    labels = [f"{lo}-{hi}" for lo, hi in BANDS] + ["punch"]
    print(f"{'Hz':>12}" + "".join(f"{n[:16]:>18}" for n in table) + f"   (difference from {ref})")
    for i, label in enumerate(labels):
        print(f"{label:>12}" + "".join(f"{v[i]:>10.1f} ({v[i] - table[ref][i]:+5.1f})" for v in table.values()))


if __name__ == "__main__":
    main()
