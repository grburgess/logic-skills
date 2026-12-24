#!/usr/bin/env python3
"""Compare two audio files: compare.py <before> <after> [--render-dir DIR].

Differences are after minus before. Format and activity fields read "same" or "a -> b".
With --render-dir, also writes two loudness-matched 32-bit float copies of equal length under
random names, plus a key file in key/ saying which is which. If a copy would peak above -1 dBTP,
both are turned down by the same amount.
"""
import argparse
import json
import random
import secrets
from pathlib import Path

from measure import FFMPEG, measure, run, show


PEAK_CEILING_DBTP = -1.0  # blind copies above this could distort in the converter
LABELS = ("seconds", "start_seconds")  # row times: kept, never subtracted
DESCRIPTIVE = ("format", "activity")   # reported as "same" or "a -> b"
TIME_TOLERANCE_SECONDS = 0.15


def describe(before, after):
    return "same" if before == after else f"{before} -> {after}"


def compare(before, after):
    if isinstance(before, dict):
        return {key: {k: describe(v, after[key][k]) for k, v in before[key].items()}
                if key in DESCRIPTIVE else compare(before[key], after[key]) for key in before}
    if isinstance(before, list):
        return [compare_row(a, b) for a, b in zip(before, after)]
    if before == after:
        return 0
    if before is None or after is None or isinstance(before, str):
        return f"{before} -> {after}"
    return round(after - before, 4)


def compare_row(before, after):
    """One time-stamped row; rows that are not at the same time get no difference."""
    aligned = all(abs(before[k] - after[k]) <= TIME_TOLERANCE_SECONDS for k in LABELS if k in before)
    return {k: v if k in LABELS else compare(v, after[k]) if aligned else None
            for k, v in before.items()}


def render(paths, measurements, directory):
    levels = [m["integrated_lufs"] for m in measurements]
    if None in levels:
        raise RuntimeError("cannot loudness-match a silent file")
    target = min(levels)
    excess = max((m["true_peak_dbtp"] + target - level for m, level in zip(measurements, levels)
                  if m["true_peak_dbtp"] is not None), default=0) - PEAK_CEILING_DBTP
    if excess > 0:  # both copies go down together, so they stay matched
        target -= excess
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    seconds = max(m["format"]["frames"] / m["format"]["sample_rate"] for m in measurements)
    jobs = list(zip(paths, levels, [round(seconds * m["format"]["sample_rate"]) for m in measurements]))
    random.shuffle(jobs)  # so that file times do not give the order away
    key = {}
    for path, level, frames in jobs:
        name = f"{secrets.token_hex(4)}.wav"
        gain = round(target - level, 2)  # only ever turns down
        run(FFMPEG, "-hide_banner", "-nostdin", "-n", "-i", str(path), "-map", "0:a:0",
            "-map_metadata", "-1", "-af", f"volume={gain}dB:precision=double,apad=whole_len={frames}",
            "-c:a", "pcm_f32le", str(directory / name))
        key[name] = {"source": str(path), "gain_db": gain}
    (directory / "key").mkdir(exist_ok=True)
    key_path = directory / "key" / f"key-{secrets.token_hex(4)}.json"
    key_path.write_text(json.dumps(dict(sorted(key.items())), indent=2))
    return key_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--render-dir")
    args = parser.parse_args()
    paths = [args.before, args.after]
    try:
        measurements = [measure(p) for p in paths]
        show(compare(*measurements))
        if args.render_dir:
            key_path = render(paths, measurements, args.render_dir)
            names = sorted(json.loads(key_path.read_text()))
            print(f"blind copies in {args.render_dir}: {', '.join(names)}")
            print(f"key (do not open before listening): {key_path}")
    except RuntimeError as error:
        raise SystemExit(str(error))


if __name__ == "__main__":
    main()
