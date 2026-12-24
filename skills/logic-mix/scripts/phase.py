#!/usr/bin/env python3
"""Phase relationships between stems, and mono fold-down of stems and mix. Reads only.

phase.py <stems folder> --mix <wav> --sections "<name>:<start_s>-<end_s>,..." --out <json>
         [--gain "<stem>=<dB>"]... [--bus "<bus stem>=<feeding stem>,..."]...

Stems must start at the same time (song start). --gain adds a bus or stack fader that the
stem export does not include. --bus names a stem that is the output of other stems; those
pairs are in series, not summed, so they are skipped. A markdown summary is written next to
--out. Existing outputs are never overwritten.

Sign of lag_ms: positive means b arrives later than a.
"""
import argparse
import json
import warnings
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

import numpy as np
from scipy.fft import irfft, next_fast_len, rfft, rfftfreq
from scipy.io import wavfile
from scipy.signal import butter, resample_poly, sosfiltfilt

from measure import BANDS

warnings.filterwarnings("ignore", category=wavfile.WavFileWarning)  # Logic writes extra chunks

PAIR_BANDS = ["20-60", "60-120", "120-250", "250-500", "500-2k"]
WORKERS = 4
DECIMATE_TO = 5512  # Hz, roughly; enough for the 2 kHz top of the pair bands
SETTINGS = {
    "window_s": 1.0,
    "min_windows": 4,            # fewer shared windows than this: the pair is not reported
    "active_floor_dbfs": -70,    # band RMS a window needs, in both stems, to count as playing
    "max_lag_ms": 20,
    "lag_oversample": 4,         # band-limited interpolation of the cross-correlation
    "flag_loss_db": -1.5,        # summed power against power sum, at or below this
    "flag_level_diff_db": 10,    # further apart than this: cancellation hardly matters
    "flag_audible_db": -20,      # the quieter part must be this close to all stems together
    "flag_consistency": 0.7,     # share of shared windows that agree
    "window_agrees_db": 1.0,     # a window agrees with a loss (or gain) beyond this
    "lag_min_strength": 0.5,     # lag_usable needs at least this correlation,
    "lag_stability": 0.7,        # this share of windows within 0.5 ms of it,
    "lag_ambiguity": 0.9,        # and no other peak this close to the best one
}


def number(value, digits=2):
    return round(float(value), digits) if np.isfinite(value) else None


def power_db(ratio):
    return 10 * np.log10(max(ratio, 1e-12))


def read(path):
    sr, x = wavfile.read(path)
    if x.dtype.kind == "i":
        x = x / float(2 ** (8 * x.dtype.itemsize - 1))
    x = np.asarray(x, dtype=np.float32).reshape(len(x), -1)
    return sr, np.repeat(x, 2, axis=1) if x.shape[1] == 1 else x[:, :2]


# --- one file: left/right correlation and mono fold-down ---

def width(left, right, sr):
    """Correlation and mono change, overall and per band. Mono change is the power of
    (L+R)/2 against the mean channel power: 0 dB identical, -3 dB unrelated channels."""
    n = next_fast_len(len(left), real=True)
    freqs = rfftfreq(n, 1 / sr)
    a, b = rfft(left, n), rfft(right, n)
    ll, rr, lr = np.abs(a) ** 2, np.abs(b) ** 2, (a * np.conj(b)).real

    def one(mask):
        pl, pr, c = ll[mask].sum(), rr[mask].sum(), lr[mask].sum()
        total = pl + pr
        return {"corr": number(c / np.sqrt(pl * pr), 3) if pl > 0 and pr > 0 else None,
                "mono_change_db": number(power_db((total + 2 * c) / 2 / total)) if total > 0 else None,
                "share_db": number(power_db(total / (ll.sum() + rr.sum()))) if total > 0 else None}

    overall = one(slice(None))
    del overall["share_db"]
    return {**overall, "bands": {name: one((freqs >= lo) & (freqs < hi)) for name, (lo, hi) in BANDS.items()}}


def section_widths(x, sr, sections):
    out = []
    for name, start, end in sections:
        part = x[int(start * sr):int(end * sr)]
        rms = np.sqrt(np.mean(part.astype(float) ** 2)) if len(part) else 0.0
        if rms > 10 ** (-60 / 20):
            out.append({"section": name, "start_s": start, "end_s": end,
                        "level_dbfs": number(20 * np.log10(rms)),
                        **width(part[:, 0].astype(float), part[:, 1].astype(float), sr)})
    return out


def load_stem(path, gain_db, sections):
    sr, x = read(path)
    x = x * np.float32(10 ** (gain_db / 20))
    widths = section_widths(x, sr, sections)
    down = max(1, sr // DECIMATE_TO)
    low = resample_poly(x.astype(float), 1, down, axis=0)
    rate = sr / down
    bands = {}
    for name in PAIR_BANDS:
        sos = butter(4, BANDS[name], "bandpass", fs=rate, output="sos")
        bands[name] = sosfiltfilt(sos, low, axis=0).astype(np.float32)
    return widths, bands, rate


# --- pairs ---

def windows(x, length, count):
    """x cut into `count` rows of `length`, zero-padded."""
    out = np.zeros(length * count)
    n = min(len(x), len(out))
    out[:n] = x[:n]
    return out.reshape(count, length)


def peak_lag(curve, rate):
    """Best |correlation| in a lag curve: (lag_ms, signed strength, second-best peak ratio)."""
    size = np.abs(curve)
    i = int(np.argmax(size))
    shift = 0.0
    if 0 < i < len(curve) - 1:
        y0, y1, y2 = curve[i - 1:i + 2] * np.sign(curve[i])
        bend = y0 - 2 * y1 + y2
        shift = 0.5 * (y0 - y2) / bend if bend < 0 else 0.0
    peaks = np.flatnonzero((size[1:-1] >= size[:-2]) & (size[1:-1] > size[2:])) + 1
    others = size[peaks[np.abs(peaks - i) > 1]]
    ratio = others.max() / size[i] if len(others) and size[i] > 0 else 0.0
    return (i + shift - (len(curve) - 1) / 2) / rate * 1000, float(curve[i]), float(ratio)


def relate(a, b, total, rate, start, end):
    """Two band-filtered mono signals over one section. None if they rarely play together.
    `total` is the summed power of all stems per window, for the audibility test."""
    s = SETTINGS
    length = int(round(s["window_s"] * rate))
    first, last = int(round(start * rate)), int(round(end * rate))
    count = (last - first) // length
    if count < s["min_windows"]:
        return None
    wa = windows(a[first:first + count * length], length, count)
    wb = windows(b[first:first + count * length], length, count)
    pa, pb = (wa ** 2).sum(1), (wb ** 2).sum(1)
    floor = length * 10 ** (s["active_floor_dbfs"] / 10)
    live = (pa > floor) & (pb > floor)
    if live.sum() < s["min_windows"]:
        return None
    wa, wb, pa, pb = wa[live], wb[live], pa[live], pb[live]
    ab = (wa * wb).sum(1)
    saa, sbb, sab = pa.sum(), pb.sum(), ab.sum()
    change = power_db((saa + sbb + 2 * sab) / (saa + sbb))
    each = 10 * np.log10(np.maximum((pa + pb + 2 * ab) / (pa + pb), 1e-12))
    agrees = s["window_agrees_db"]
    if change <= -agrees:
        consistency = np.mean(each <= -agrees)
    elif change >= agrees:
        consistency = np.mean(each >= agrees)
    else:
        consistency = np.mean(np.abs(each) < agrees)

    # lag: b shifted against each window of a
    reach = int(round(s["max_lag_ms"] / 1000 * rate))
    padded = np.concatenate([np.zeros(reach), b.astype(float), np.zeros(reach + length)])
    at = first + np.flatnonzero(live) * length
    wide = padded[at[:, None] + np.arange(length + 2 * reach)]
    n = next_fast_len(wide.shape[1], real=True)
    up = s["lag_oversample"]
    spectrum = np.conj(rfft(wa, n, axis=1)) * rfft(wide, n, axis=1)
    cross = irfft(spectrum, n * up, axis=1)[:, :2 * reach * up + 1] * up
    lag, strength, second = peak_lag(cross.sum(0) / np.sqrt(saa * sbb), rate * up)
    own = [peak_lag(c, rate * up) for c in cross]
    stable = np.mean([abs(l - lag) <= 0.5 and v * strength > 0 for l, v, _ in own])

    level = power_db(saa / sbb)
    quieter = min(saa, sbb)
    audible = power_db(quieter / max(total[live].sum(), quieter))
    pair = {"corr": number(sab / np.sqrt(saa * sbb), 3),
            "sum_change_db": number(change),
            "sum_change_flipped_db": number(power_db((saa + sbb - 2 * sab) / (saa + sbb))),
            "lag_ms": number(lag), "lag_strength": number(strength, 3),
            "lag_stability": number(stable), "lag_usable": bool(
                abs(strength) >= s["lag_min_strength"] and stable >= s["lag_stability"]
                and second < s["lag_ambiguity"]),
            "consistency": number(consistency), "windows": int(live.sum()),
            "level_diff_db": number(level), "rel_to_all_db": number(audible),
            "flagged": bool(change <= s["flag_loss_db"] and abs(level) <= s["flag_level_diff_db"]
                            and audible >= s["flag_audible_db"] and consistency >= s["flag_consistency"])}
    pair["_power"] = saa + sbb
    return pair


def stereo_choice(results):
    """Of the L and R results, report the worst comparable channel, else the loudest."""
    have = [(ch, r) for ch, r in results if r]
    if not have:
        return None
    near = [(ch, r) for ch, r in have if abs(r["level_diff_db"]) <= SETTINGS["flag_level_diff_db"]]
    ch, r = min(near, key=lambda p: (not p[1]["flagged"], p[1]["sum_change_db"])) if near else \
        max(have, key=lambda p: p[1]["_power"])
    return {**r, "channel": ch}


# --- whole run ---

def analyse(folder, sections, mix=None, gains=None, buses=None):
    gains, buses = gains or {}, buses or {}
    paths = {p.stem: p for p in sorted(Path(folder).glob("*.wav"))}
    if not paths:
        raise SystemExit(f"no wav files in {folder}")
    unknown = (set(gains) | set(buses) | {n for v in buses.values() for n in v}) - set(paths)
    if unknown:
        raise SystemExit(f"no such stem: {', '.join(sorted(unknown))}")
    with ThreadPoolExecutor(WORKERS) as pool:
        loaded = dict(zip(paths, pool.map(lambda n: load_stem(paths[n], gains.get(n, 0.0), sections), paths)))
        mixed = None
        if mix:
            sr, x = read(mix)
            mixed = {"file": str(mix), "sections": section_widths(x, sr, sections)}
        rates = {rate for _, _, rate in loaded.values()}
        if len(rates) != 1:
            raise SystemExit("stems have different sample rates")
        rate = rates.pop()
        names = [n for n in paths if loaded[n][0]]  # silent stems drop out
        length = max(len(loaded[n][1][PAIR_BANDS[0]]) for n in names)
        for n in names:
            for band, x in loaded[n][1].items():
                loaded[n][1][band] = np.pad(x, ((0, length - len(x)), (0, 0)))
        series = {frozenset((bus, feed)) for bus, feeds in buses.items() for feed in feeds}
        fed = {feed for feeds in buses.values() for feed in feeds}
        signals = {(n, band, ch): (x[:, 0] if ch == "L" else x[:, 1] if ch == "R" else (x[:, 0] + x[:, 1]) / 2)
                   for n in names for band, x in loaded[n][1].items() for ch in ("L", "R", "mono")}

        size = int(round(SETTINGS["window_s"] * rate))

        def total_power(key):
            band, ch, start, end = key
            first = int(round(start * rate))
            count = max(0, (int(round(end * rate)) - first) // size)
            total = np.zeros(count)
            for n in names:
                if n not in fed:  # already counted in its bus
                    total += (windows(signals[n, band, ch][first:first + count * size], size, count) ** 2).sum(1)
            return total

        keys = [(band, ch, s, e) for band in PAIR_BANDS for ch in ("L", "R", "mono") for _, s, e in sections]
        totals = dict(zip(keys, pool.map(total_power, keys)))

        def one_pair(pair):
            a, b = pair
            found = []
            for section, start, end in sections:
                for band in PAIR_BANDS:
                    per = {ch: relate(signals[a, band, ch], signals[b, band, ch],
                                      totals[band, ch, start, end], rate, start, end)
                           for ch in ("L", "R", "mono")}
                    head = {"a": a, "b": b, "section": section, "start_s": start, "end_s": end, "band": band}
                    stereo = stereo_choice([("L", per["L"]), ("R", per["R"])])
                    mono = {**per["mono"], "channel": "mono"} if per["mono"] else None
                    for where, result in (("stereo", stereo), ("mono", mono)):
                        if result:
                            result.pop("_power")
                            found.append({**head, **result, "where": where})
            return found

        todo = [p for p in combinations(names, 2) if frozenset(p) not in series]
        pairs = [r for found in pool.map(one_pair, todo) for r in found]

    not_covered = [
        "Bus and Stereo Out inserts are not in the stems: parallel-bus or bus-processing phase is not measured.",
        "Reverb and delay auxes without a stem are not measured.",
        "Bus faders apply only where given with --gain; automated ones are taken as that one value.",
        "Only stereo and mono sums of two parts at a time; three or more parts together are not tested.",
        "Sums above 2 kHz are not compared between stems (per-file mono fold-down does cover them).",
    ]
    not_covered += [f"{bus} is taken as the output of {', '.join(feeds)}: those pairs were skipped."
                    for bus, feeds in buses.items()]
    return {"source": str(folder),
            "settings": {**SETTINGS, "pair_sample_rate": rate, "gains_db": gains, "buses": buses,
                         "sections": sections},
            "mix": mixed,
            "stems": [{"name": n, "sections": loaded[n][0]} for n in names],
            "pairs": pairs,
            "flagged": sorted((p for p in pairs if p["flagged"]), key=lambda p: p["sum_change_db"]),
            "not_covered": not_covered}


def summary(result):
    """Plain-language markdown, kept short."""
    def line(p):
        lag = f", lag {p['lag_ms']:+.2f} ms" if p["lag_usable"] else ", no usable time shift"
        return (f"- {p['a']} + {p['b']}, section {p['section']}, {p['band']} Hz, {p['where']}: "
                f"{p['sum_change_db']:+.1f} dB (flipped {p['sum_change_flipped_db']:+.1f}), "
                f"level gap {abs(p['level_diff_db']):.0f} dB{lag}")

    out = ["# Phase check", "",
           "Summed pairs: 0 dB means unrelated (normal), +3 dB fully reinforcing, below 0 cancelling.", "",
           "## Flagged cancellations", ""]
    worst = {}
    for p in result["flagged"]:
        worst.setdefault((p["a"], p["b"]), []).append(p)
    if not worst:
        out.append("No problem found: no pair met all the flag conditions.")
    for found in list(worst.values())[:8]:
        out.append(line(found[0]) + (f" ({len(found) - 1} more section/band/sum results)" if len(found) > 1 else ""))
    if len(worst) > 8:
        out.append(f"- {len(worst) - 8} more pairs in the JSON.")

    out += ["", "## Low end (below 120 Hz), strongest interactions, flagged or not", ""]
    low = {}
    for p in result["pairs"]:
        s = result["settings"]
        if (p["band"] in PAIR_BANDS[:2] and abs(p["sum_change_db"]) >= s["window_agrees_db"]
                and abs(p["level_diff_db"]) <= s["flag_level_diff_db"] and p["rel_to_all_db"] >= s["flag_audible_db"]):
            key = (p["a"], p["b"])
            if key not in low or abs(p["sum_change_db"]) > abs(low[key]["sum_change_db"]):
                low[key] = p
    ranked = sorted(low.values(), key=lambda p: -abs(p["sum_change_db"]))[:6]
    out += [line(p) + f", {p['consistency']:.0%} of windows agree" for p in ranked] or \
        ["All comparable, audible low-end pairs sum as unrelated parts."]

    if result["mix"]:
        out += ["", "## Mix in mono", "",
                "Level change when folded to mono (0 dB none, -3 dB means the two sides are unrelated).", ""]
        for s in result["mix"]["sections"]:
            band, v = min(((b, v) for b, v in s["bands"].items()
                           if v["mono_change_db"] is not None and v["share_db"] > -30),
                          key=lambda i: i[1]["mono_change_db"])
            out.append(f"- Section {s['section']}: {s['mono_change_db']:+.1f} dB overall, "
                       f"worst {band} Hz {v['mono_change_db']:+.1f} dB")

    out += ["", "## Stems that cancel themselves in mono", "",
            "Left against right out of phase (loses more than 3 dB). Smaller losses come from panning or width, "
            "not cancellation. Sections where the stem is 20 dB under its loudest are ignored.", ""]
    lossy = {}
    for stem in result["stems"]:
        loudest = max((s["level_dbfs"] for s in stem["sections"]), default=0)
        for s in (s for s in stem["sections"] if s["level_dbfs"] >= loudest - 20):
            for band, v in [("all", s)] + list(s["bands"].items()):
                loss = v["mono_change_db"]
                if loss is not None and loss < -3.1 and v.get("share_db", 0) > -15:
                    if stem["name"] not in lossy or loss < lossy[stem["name"]][0]:
                        lossy[stem["name"]] = (loss, s["section"], band)
    out += [f"- {n}: {l:+.1f} dB (section {s}, {'whole signal' if b == 'all' else b + ' Hz'})"
            for n, (l, s, b) in sorted(lossy.items(), key=lambda i: i[1])[:8]] or ["None."]
    out += ["", "## Not covered", ""] + [f"- {t}" for t in result["not_covered"]]
    return "\n".join(out) + "\n"


def parse_sections(text):
    out = []
    for item in text.split(","):
        name, span = item.rsplit(":", 1)
        start, end = span.split("-")
        out.append((name.strip(), float(start), float(end)))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stems")
    parser.add_argument("--mix")
    parser.add_argument("--sections", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--gain", action="append", default=[])
    parser.add_argument("--bus", action="append", default=[])
    args = parser.parse_args(argv)
    out = Path(args.out)
    report = out.with_suffix(".md")
    for path in (out, report):
        if path.exists():
            raise SystemExit(f"{path} exists; choose a new name")
    gains = {n: float(v) for n, v in (g.rsplit("=", 1) for g in args.gain)}
    buses = {n: v.split(",") for n, v in (b.split("=", 1) for b in args.bus)}
    result = analyse(args.stems, parse_sections(args.sections), args.mix, gains, buses)
    out.write_text(json.dumps(result, indent=1, allow_nan=False))
    report.write_text(summary(result))
    print(f"{len(result['stems'])} stems, {len(result['pairs'])} pair results, "
          f"{len(result['flagged'])} flagged\n{out}\n{report}")


if __name__ == "__main__":
    main()
