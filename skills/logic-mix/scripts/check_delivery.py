#!/usr/bin/env python3
"""Gate a bounce: check_delivery.py <file.wav> [--expect-seconds N]. Exit 0 only if deliverable.

WARN lines do not change the exit code."""
import argparse
import sys

from measure import measure

TRUE_PEAK_LIMIT_DBTP = -1.0
LENGTH_TOLERANCE_SECONDS = 0.1
QUIET_TAIL_DBFS = -50


def problems(m, expect_seconds=None):
    fmt = m["format"]
    found = []
    if fmt["channels"] != 2:
        found.append(f"not stereo: {fmt['channels']} channel(s)")
    if fmt["codec"] not in ("pcm_s24le", "pcm_f32le"):
        found.append(f"not 24-bit or 32-bit float WAV: {fmt['codec']}")
    peak = m["true_peak_dbtp"]
    if peak is not None and peak > TRUE_PEAK_LIMIT_DBTP:
        found.append(f"true peak {peak} dBTP is above {TRUE_PEAK_LIMIT_DBTP} dBTP")
    if m["clipped_samples"]:
        found.append(f"{m['clipped_samples']} clipped samples (at or above full scale)")
    if expect_seconds is not None and fmt["duration_seconds"] < expect_seconds - LENGTH_TOLERANCE_SECONDS:
        found.append(f"not full length: {fmt['duration_seconds']} s, expected {expect_seconds} s")
    silent = m["activity"]["silent_fraction"]
    if m["activity"]["first_seconds"] is None:
        found.append("silent file: nothing above -50 dBFS")
    elif silent >= 0.5:
        found.append(f"silent for half or more of its length ({silent:.0%})")
    return found


def warnings(m, expect_seconds=None):
    found = []
    tail = m["activity"]["tail_peak_dbfs"]
    if tail is not None and tail > QUIET_TAIL_DBFS:
        found.append(f"the last 50 ms peak at {tail} dBFS: the tail may be cut")
    if expect_seconds is None:
        found.append("length not checked: --expect-seconds is missing")
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file")
    parser.add_argument("--expect-seconds", type=float)
    args = parser.parse_args()
    notes = []
    try:
        m = measure(args.file)
        found = problems(m, args.expect_seconds)
        notes = warnings(m, args.expect_seconds)
    except RuntimeError as error:
        found = [str(error).replace("\n", " ")]
    for reason in found:
        print(f"FAIL: {reason}")
    for note in notes:
        print(f"WARN: {note}")
    if not found:
        print("PASS")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
