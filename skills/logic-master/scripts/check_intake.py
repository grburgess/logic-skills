#!/usr/bin/env python3
"""Check a mix before mastering: check_intake.py <mix.wav> [--expect-seconds N]. Reads only.

Runs logic-mix's delivery checks and warnings, then adds warnings for a mix that looks
already limited and for long silence at either end. The last line is PASS,
PASS WITH WARNINGS or FAIL. Exit 1 only on FAIL.
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # leave nothing in logic-mix
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "logic-mix" / "scripts"))

from check_delivery import problems, warnings  # noqa: E402
from measure import measure  # noqa: E402

# rules of thumb, not standards
MIN_GAP_DB = 10
MAX_LEAD_SECONDS = 2
MAX_END_SECONDS = 5


def master_warnings(m):
    found = []
    lufs, peak = m["integrated_lufs"], m["true_peak_dbtp"]
    if lufs is not None and peak is not None and peak - lufs < MIN_GAP_DB:
        found.append(f"peak-to-loudness gap is {peak - lufs:.1f} dB, under {MIN_GAP_DB} dB: "
                     "the mix may already be limited (the 10 dB line is a rule of thumb)")
    first, last = m["activity"]["first_seconds"], m["activity"]["last_seconds"]
    if first is not None:
        end = m["format"]["duration_seconds"] - last
        if first > MAX_LEAD_SECONDS:
            found.append(f"silence at the start: {first:.1f} s")
        if end > MAX_END_SECONDS:
            found.append(f"silence at the end: {end:.1f} s")
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file")
    parser.add_argument("--expect-seconds", type=float)
    args = parser.parse_args()
    try:
        m = measure(args.file)
    except RuntimeError as error:
        reason = str(error).replace("\n", " ")
        print(f"FAIL: {reason}")
        print("FAIL")
        sys.exit(1)
    failures = problems(m, args.expect_seconds)
    notes = warnings(m, args.expect_seconds) + master_warnings(m)
    fmt = m["format"]
    print(f"codec: {fmt['codec']}, sample rate: {fmt['sample_rate']} Hz, length: {fmt['duration_seconds']} s")
    print(f"measured: {m['integrated_lufs']} LUFS, {m['true_peak_dbtp']} dBTP")
    for reason in failures:
        print(f"FAIL: {reason}")
    for note in notes:
        print(f"WARN: {note}")
    print("FAIL" if failures else "PASS WITH WARNINGS" if notes else "PASS")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
