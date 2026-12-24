#!/usr/bin/env python3
"""Measure an audio file: measure.py <file.wav> [--json]. Reads only.

Loudness and true peak come from ffmpeg; everything else from numpy.
A value that does not exist (silence, mono correlation) is null.
"""
import argparse
import json
import re
import subprocess

import numpy as np
from scipy.fft import next_fast_len, rfft, rfftfreq

FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"
BANDS = {"20-60": (20, 60), "60-120": (60, 120), "120-250": (120, 250), "250-500": (250, 500),
         "500-2k": (500, 2000), "2k-5k": (2000, 5000), "5k-10k": (5000, 10000),
         "10k-20k": (10000, 20000)}
SECTIONS = 8  # equal time slices
POINTS = 20   # short-term loudness samples
ACTIVE_DBFS = -50


def run(*cmd):
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        raise RuntimeError(f"cannot read audio: {p.stderr.decode(errors='replace').strip()[-300:]}")
    return p


def ffmpeg(path, *args):
    return run(FFMPEG, "-hide_banner", "-nostats", "-nostdin", "-i", str(path), "-map", "0:a:0", *args, "-")


def number(value, digits=2):
    return round(float(value), digits) if np.isfinite(value) else None


def db(ratio, scale=20):
    return number(scale * np.log10(ratio)) if ratio > 0 else None


def read_format(path):
    out = run(FFPROBE, "-v", "error", "-select_streams", "a:0", "-show_entries",
              "stream=codec_name,channels,sample_rate,bits_per_sample", "-of", "json", str(path)).stdout
    streams = json.loads(out)["streams"]
    if not streams:
        raise RuntimeError("no audio stream")
    s = streams[0]
    return {"codec": s["codec_name"], "channels": s["channels"], "sample_rate": int(s["sample_rate"]),
            "bit_depth": s.get("bits_per_sample") or None}


def loudness(path):
    log = ffmpeg(path, "-af", "loudnorm=print_format=json", "-f", "null").stderr.decode(errors="replace")
    stats = json.loads(re.findall(r"\{[^{}]*\}", log)[-1])
    return {"integrated_lufs": number(float(stats["input_i"])),
            "loudness_range_lu": number(float(stats["input_lra"])),
            "true_peak_dbtp": number(float(stats["input_tp"]))}


def short_term(path):
    out = ffmpeg(path, "-af", "ebur128=metadata=1,ametadata=mode=print:key=lavfi.r128.S:file=-",
                 "-f", "null").stdout.decode()
    pairs = re.findall(r"pts_time:([\d.]+)\s*\nlavfi\.r128\.S=(\S+)", out)
    # each frame is 100 ms and the window is 3 s, so earlier frames are not full windows
    full = [(float(t) + 0.1, float(s)) for t, s in pairs if float(t) + 0.1 >= 3.0]
    picks = np.unique(np.linspace(0, len(full) - 1, min(POINTS, len(full))).round().astype(int))
    return [{"seconds": round(full[i][0], 1), "lufs": number(full[i][1]) if full[i][1] > -70 else None}
            for i in picks]


def correlation(x):
    left, right = x[:, 0], x[:, 1]
    norm = np.sqrt(np.dot(left, left) * np.dot(right, right))
    return number(np.dot(left, right) / norm, 4) if norm > 0 else None


def activity(x, sr):
    """Where the file is above ACTIVE_DBFS. Spans are whole seconds."""
    level = np.abs(x).max(axis=1)
    loud = level > 10 ** (ACTIVE_DBFS / 20)
    duration = len(x) / sr
    spans = []
    for second in range(int(np.ceil(duration))):
        if loud[second * sr:(second + 1) * sr].any():
            end = min(second + 1, int(round(duration)) or 1)
            if spans and spans[-1]["end_seconds"] >= second:
                spans[-1]["end_seconds"] = end
            else:
                spans.append({"start_seconds": second, "end_seconds": end})
    above = np.flatnonzero(loud)
    # fraction of 100 ms blocks with nothing above the threshold
    blocks = np.maximum.reduceat(level, np.arange(0, len(level), sr // 10))
    return {"first_seconds": round(above[0] / sr, 3) if len(above) else None,
            "last_seconds": round((above[-1] + 1) / sr, 3) if len(above) else None,
            "silent_fraction": round(float(np.mean(blocks <= 10 ** (ACTIVE_DBFS / 20))), 3),
            "tail_peak_dbfs": db(level[-max(1, sr // 20):].max()),
            "spans": spans}


def band_energies(x, sr):
    n = next_fast_len(len(x), real=True)
    freqs = rfftfreq(n, 1 / sr)
    power = sum(np.abs(rfft(x[:, c], n)) ** 2 for c in range(x.shape[1]))
    power[1:(n + 1) // 2] *= 2  # one-sided spectrum
    total = power.sum()
    return {name: db(power[(freqs >= lo) & (freqs < hi)].sum() / total, 10) if total > 0 else None
            for name, (lo, hi) in BANDS.items()}


def measure(path):
    fmt = read_format(path)
    ch, sr = fmt["channels"], fmt["sample_rate"]
    raw = ffmpeg(path, "-c:a", "pcm_f64le", "-f", "f64le").stdout
    x = np.frombuffer(raw[:len(raw) - len(raw) % (8 * ch)], dtype="<f8").reshape(-1, ch)
    if not len(x):
        raise RuntimeError("cannot read audio: no samples")
    fmt["duration_seconds"] = round(len(x) / sr, 3)
    fmt["frames"] = len(x)

    # integer formats top out one step below 1.0
    full_scale = 1.0 if fmt["codec"].startswith("pcm_f") else 1.0 - 2.0 ** (1 - (fmt["bit_depth"] or 16))
    peak = np.abs(x).max()
    rms = np.sqrt(np.mean(x ** 2))

    stereo = ch == 2
    side_to_mid, sections = None, []
    if stereo:
        mid, side = (x[:, 0] + x[:, 1]) / 2, (x[:, 0] - x[:, 1]) / 2
        m, s = np.dot(mid, mid), np.dot(side, side)
        side_to_mid = db(s / m, 10) if m > 0 else None
        edges = np.linspace(0, len(x), SECTIONS + 1).astype(int)
        sections = [{"start_seconds": round(a / sr, 1), "correlation": correlation(x[a:b])}
                    for a, b in zip(edges[:-1], edges[1:]) if b > a]

    return {
        **loudness(path),
        "sample_peak_dbfs": db(peak),
        "clipped_samples": int(np.count_nonzero(np.abs(x) >= full_scale)),
        "crest_factor_db": db(peak / rms) if rms > 0 else None,
        "band_energy_db": band_energies(x, sr),
        "stereo_correlation": correlation(x) if stereo else None,
        "section_correlation": sections,
        "side_to_mid_db": side_to_mid,
        "short_term_lufs": short_term(path),
        "activity": activity(x, sr),
        "format": fmt,
    }


def show(value, indent=""):
    for key, item in value.items():
        if isinstance(item, dict):
            print(f"{indent}{key}:")
            show(item, indent + "  ")
        elif isinstance(item, list):
            print(f"{indent}{key}:")
            for row in item:
                print(indent + "  " + "  ".join(f"{k}={v}" for k, v in row.items()))
        else:
            print(f"{indent}{key}: {item}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = measure(args.file)
    except RuntimeError as error:
        raise SystemExit(str(error))
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        show(result)


if __name__ == "__main__":
    main()
