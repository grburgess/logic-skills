#!/usr/bin/env python3
"""Estimate what a loudness target asks of the limiter. Reads only.

loudness_plan.py <mix.wav> --target LUFS --ceiling dBTP [--trim]
loudness_plan.py --lufs X --peak Y --target LUFS --ceiling dBTP [--trim]

--trim also prints the input trim that brings the mix to the level the saved presets fit.
"""
import argparse
import sys
from pathlib import Path

LOGIC_MIX = Path(__file__).resolve().parents[2] / "logic-mix" / "scripts"
PRESET_LUFS = -15  # our inference from the user's past mixes (-14.9 to -15.1), not their words


def plan(lufs, peak, target, ceiling):
    gain = target - lufs
    reduction = max(0, gain + peak - ceiling)
    gap = min(peak + gain, ceiling) - target
    return {"gain_db": round(gain, 2), "reduction_db": round(reduction, 2), "gap_db": round(gap, 2)}


def trim(lufs):
    """Region gain before the plug-ins, in 0.5 dB steps."""
    return round((PRESET_LUFS - lufs) * 2) / 2


def read_mix(path):
    """Integrated loudness and true peak, from logic-mix's measure.py."""
    sys.dont_write_bytecode = True  # leave nothing in logic-mix
    sys.path.insert(0, str(LOGIC_MIX))
    from measure import measure
    try:
        m = measure(path)
    except RuntimeError as error:
        raise SystemExit(str(error))
    if m["integrated_lufs"] is None or m["true_peak_dbtp"] is None:
        raise SystemExit("file is silent: no loudness to plan from")
    return m["integrated_lufs"], m["true_peak_dbtp"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", nargs="?")
    parser.add_argument("--lufs", type=float, help="integrated loudness of the mix")
    parser.add_argument("--peak", type=float, help="true peak of the mix, dBTP")
    parser.add_argument("--target", type=float, required=True, help="target integrated LUFS")
    parser.add_argument("--ceiling", type=float, required=True, help="true-peak ceiling, dBTP")
    parser.add_argument("--trim", action="store_true", help="also print the input trim")
    args = parser.parse_args()
    numbers = (args.lufs is not None) + (args.peak is not None)
    if numbers != (0 if args.file else 2):
        parser.error("give either a file, or both --lufs and --peak")
    lufs, peak = read_mix(args.file) if args.file else (args.lufs, args.peak)

    result = plan(lufs, peak, args.target, args.ceiling)
    print(f"gain needed: {result['gain_db']:+.2f} dB")
    print(f"limiter peak reduction: {result['reduction_db']:.2f} dB")
    print(f"peak-to-loudness gap: {result['gap_db']:.2f} dB")
    if args.trim:
        print(f"input trim: {trim(lufs):+.1f} dB (region Gain, before the plug-ins; fits presets to "
              f"{PRESET_LUFS} LUFS, our inference)")
        print(f"gain left after trim: {result['gain_db'] - trim(lufs):+.2f} dB")
    print(f"from: {lufs} LUFS, {peak} dBTP; target {args.target} LUFS, ceiling {args.ceiling} dBTP")
    print("This is an estimate: limiting, EQ and saturation change loudness.")
    print("It is optimistic under heavy limiting: one real file was predicted at -8.2 LUFS and measured -9.7. "
          "Measure again after limiting.")


if __name__ == "__main__":
    main()
