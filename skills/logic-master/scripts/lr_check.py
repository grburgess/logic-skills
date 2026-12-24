#!/usr/bin/env python3
"""Left against right: lr_check.py [--ref BEFORE.wav] [--ceiling dBTP] <file.wav> ... Reads only.

A plug-in can hold different left and right settings and show only one side. Per band this measures left
minus right level, the correlation of the two sides and the phase of right against left (a time offset shows
here too), and per channel true peak and DC. With --ref (the bounce before the change) it flags what the
change did. The thresholds are our choice. Side/mid is side_mid.py's job. Exit 1 if anything is flagged.
"""
import argparse
import subprocess
import sys

import numpy as np
from scipy.signal import csd, resample_poly, welch

BANDS = [(20, 40), (40, 60), (60, 120), (120, 250), (250, 1000), (1000, 4000)]
LEVEL_DB = 0.3        # change in left-minus-right level
PHASE_DEGREES = 5     # change in the phase of right against left, below LOW_HZ
CORRELATION = 0.05    # fall in left/right correlation, below LOW_HZ
LOW_HZ = 250
UNRELATED = 0.3       # under this the two sides share too little for a phase figure to mean anything
QUIET_DB = 40         # a band this far under the loudest band is not judged
MIN_SECONDS = 5       # shorter than this is not judged
SILENT_DBFS = -60     # a reference with less level than this cannot be compared with


def load(path):
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                            "stream=sample_rate,channels", "-of", "csv=p=0", path], capture_output=True, text=True)
    if probe.returncode:
        raise SystemExit(f"cannot read {path}")
    rate, channels = map(int, probe.stdout.strip().split(",")[:2])
    if channels != 2:
        raise SystemExit(f"not a stereo file: {path}")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-f", "f64le", "-c:a", "pcm_f64le", "-"],
                         capture_output=True, check=True).stdout
    return rate, np.frombuffer(raw, "<f8").reshape(-1, 2)


def db(power):
    return float(10 * np.log10(max(power, 1e-30)))


def measure(path):
    rate, x = load(path)
    size = min(16384, len(x))
    f, cross = csd(x[:, 0], x[:, 1], rate, nperseg=size)
    left, right = (welch(x[:, c], rate, nperseg=size)[1] for c in (0, 1))
    bands = []
    for lo, hi in BANDS:
        i = (f >= lo) & (f < hi)
        a, b, c = left[i].sum(), right[i].sum(), cross[i].sum()
        norm = np.sqrt(a * b)
        bands.append({"level": db(a + b), "lr": db(a) - db(b), "phase": float(np.degrees(np.angle(c))),
                      "correlation": float(c.real / norm) if norm > 0 else 0.0,
                      "related": bool(norm > 0 and abs(c) / norm >= UNRELATED)})
    if len(x) < MIN_SECONDS * rate:
        raise SystemExit(f"under {MIN_SECONDS} s, too short to judge: {path}")
    return {"rms": db(np.mean(x ** 2)),
            "lr": db(np.mean(x[:, 0] ** 2)) - db(np.mean(x[:, 1] ** 2)),
            "peak": [db(np.abs(resample_poly(x[:, c], 4, 1)).max() ** 2) for c in (0, 1)],
            "dc": [float(x[:, c].mean()) for c in (0, 1)],
            "bands": bands}


def flags(m, ref=None, ceiling=None):
    found = []
    if ceiling is not None:
        for side, peak in zip("LR", m["peak"]):
            if peak > ceiling + 0.05:
                found.append(f"{side} true peak {peak:.2f} dBTP is over the ceiling {ceiling}")
    if ref is None:
        return found
    if abs(m["lr"] - ref["lr"]) > LEVEL_DB:
        found.append(f"left minus right moved {m['lr'] - ref['lr']:+.2f} dB")
    loudest = max(band["level"] for band in ref["bands"])
    for (lo, hi), band, before in zip(BANDS, m["bands"], ref["bands"]):
        if before["level"] < loudest - QUIET_DB:
            continue
        if abs(band["lr"] - before["lr"]) > LEVEL_DB:
            found.append(f"{lo}-{hi} Hz: left minus right moved {band['lr'] - before['lr']:+.2f} dB")
        if hi > LOW_HZ or not before["related"]:
            continue
        if before["correlation"] - band["correlation"] > CORRELATION:
            found.append(f"{lo}-{hi} Hz: correlation fell {before['correlation']:.2f} -> {band['correlation']:.2f}")
        turn = (band["phase"] - before["phase"] + 180) % 360 - 180
        if band["related"] and abs(turn) > PHASE_DEGREES:
            found.append(f"{lo}-{hi} Hz: right moved {turn:+.1f} degrees against left")
    return found


def report(name, m):
    print(name)
    print(f"  L-R {m['lr']:+.2f} dB | true peak L {m['peak'][0]:.2f} R {m['peak'][1]:.2f} dBTP"
          f" | DC L {m['dc'][0]:+.1e} R {m['dc'][1]:+.1e}")
    for (lo, hi), band in zip(BANDS, m["bands"]):
        phase = f"{band['phase']:+6.1f} deg" if band["related"] else "no meaningful phase (sides nearly unrelated)"
        print(f"  {lo}-{hi} Hz: L-R {band['lr']:+.2f} dB, correlation {band['correlation']:.2f}, R against L {phase}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+")
    parser.add_argument("--ref")
    parser.add_argument("--ceiling", type=float, help="true-peak ceiling, once the limiters are on")
    args = parser.parse_args()
    ref = measure(args.ref) if args.ref else None
    if ref and ref["rms"] < SILENT_DBFS:
        raise SystemExit(f"the reference is silent ({ref['rms']:.0f} dBFS), nothing to compare with: {args.ref}")
    if ref:
        report(f"reference: {args.ref}", ref)
    bad = False
    for path in args.files:
        m = measure(path)
        report(path, m)
        found = flags(m, ref, args.ceiling)
        for line in found:
            print(f"  FLAG: {line}")
        bad = bad or bool(found)
    if bad:
        print("L/R CHECK: check both sides of this plug-in (the last one changed; all that are on, if unsure)")
    elif ref:
        print("L/R OK")
    else:
        print("no --ref: balance not judged")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
