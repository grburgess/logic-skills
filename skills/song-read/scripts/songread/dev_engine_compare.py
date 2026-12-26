"""Dev check (not in the CLI): `song-read engine` against a film project's own data/audio.json, made by its copy of
analyze.py. Runs the export with the project's grid held (--bpm and --first-beat = its bpm and bar0) and its sections
as a bar file, then prints key set, beats, envelope correlations, onset matches, section energy and file sizes.

  uv run --project skills/song-read python -m songread.dev_engine_compare <project dir> <scratch out dir>
"""
import json
import sys
from pathlib import Path

import numpy as np

from .engine import export

BEAT_TOL, ENV_MIN, ONSET_TOL, ONSET_MIN = 0.005, 0.98, 0.010, 0.95


def bar_spec(ref):
    """The project's sections as a --sections bar list (bar k = bar0 + k bars, null at the song's ends)."""
    bar_s = ref["time_signature"] * ref["beat_period"]
    to_bar = lambda t, edge: None if abs(t - edge) < 1e-3 else int(round((t - ref["bar0"]) / bar_s))
    return [dict(name=s["name"], start_bar=to_bar(s["start"], 0.0), end_bar=to_bar(s["end"], ref["duration"]))
            for s in ref["sections"]]


def matched(a, b, tol):
    """Share of times in a with a time in b within tol, and the matching index in b (or -1)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if not len(a):
        return 1.0, np.zeros(0, int)
    if not len(b):
        return 0.0, -np.ones(len(a), int)
    i = np.clip(np.searchsorted(b, a), 1, len(b) - 1)
    j = np.where(np.abs(b[i - 1] - a) <= np.abs(b[i] - a), i - 1, i)
    ok = np.abs(b[j] - a) <= tol
    return float(ok.mean()), np.where(ok, j, -1)


def size_of(path):
    return f"{path.stat().st_size} B" if path.exists() else "missing"


def bytes_of(path, dtype):
    """The file's contents as an array, empty if the project has no such file."""
    return np.frombuffer(path.read_bytes(), dtype) if path.exists() else np.zeros(0, dtype)


def compare(project, out):
    ref = json.loads((project / "data" / "audio.json").read_text())
    if not (out / "audio.json").exists():
        out.mkdir(parents=True, exist_ok=True)
        export(project / "audio" / "track_orig.wav", out, project / "analysis" / "stems" / "htdemucs" / "track_orig",
               ref["bpm"], ref["bar0"], bar_spec(ref))
    new = json.loads((out / "audio.json").read_text())
    lines, fails = [f"== {project.name}  (bpm {ref['bpm']}, bar0 {ref['bar0']} held)"], []

    def check(ok, text):
        lines.append(("ok   " if ok else "MISS ") + text)
        ok or fails.append(text)

    only_ref, only_new = sorted(set(ref) - set(new)), sorted(set(new) - set(ref))
    check(not only_ref and not only_new, f"key set: only in project {only_ref}, only in engine {only_new}")
    for k in ("duration", "bpm", "beat_period", "time_signature", "bar0", "fps"):
        check(ref[k] == new[k], f"{k}: project {ref[k]} engine {new[k]}")
    for k in ("beats", "downbeats"):
        m = min(len(ref[k]), len(new[k]))
        d = np.abs(np.array(ref[k][:m]) - np.array(new[k][:m])).max() * 1000
        check(d <= BEAT_TOL * 1000 and abs(len(ref[k]) - len(new[k])) <= 1,
              f"{k}: {len(ref[k])} vs {len(new[k])}, max |diff| {d:.2f} ms")
    for k in ("rms", "low", "mid", "high", "vocal", "drums", "bass", "other", "bass_midi"):
        a, b = np.array(ref[k]), np.array(new[k])
        r = float(np.corrcoef(a, b)[0, 1])
        check(len(a) == len(b) and r >= ENV_MIN, f"{k}: frames {len(a)} vs {len(b)}, correlation {r:.4f}, "
                                                 f"max |diff| {np.abs(a - b).max():.3f}")
    for k in ("kick", "snare", "hat", "vocal"):
        ra, na = np.array(ref["onsets"][k]).reshape(-1, 2), np.array(new["onsets"][k]).reshape(-1, 2)
        share, j = matched(ra[:, 0], na[:, 0], ONSET_TOL)
        back, _ = matched(na[:, 0], ra[:, 0], ONSET_TOL)
        ok = j >= 0
        sd = float(np.abs(ra[ok, 1] - na[j[ok], 1]).max()) if ok.any() else float("nan")
        check(share >= ONSET_MIN, f"onsets {k}: {len(ra)} vs {len(na)}, {share:.1%} of the project's matched within "
                                  f"10 ms ({back:.1%} of the engine's), matched strength max |diff| {sd:.3f}")
    for a, b in zip(ref["sections"], new["sections"]):
        same = a["name"] == b["name"] and abs(a["start"] - b["start"]) <= 0.002 and abs(a["end"] - b["end"]) <= 0.002
        check(same and abs(a.get("energy", 0) - b["energy"]) <= 0.01,
              f"section {a['name']}: {a['start']}-{a['end']} e {a.get('energy')} | engine {b['name']} "
              f"{b['start']}-{b['end']} e {b['energy']}")
    check(len(ref["sections"]) == len(new["sections"]), f"sections: {len(ref['sections'])} vs {len(new['sections'])}")
    for k in ("wave", "spectrum"):
        diff = {f: (ref[k][f], new[k][f]) for f in ref[k] if ref[k][f] != new[k][f]}
        check(not diff, f"{k} block: {'same' if not diff else diff}")
    size = (out / "spectrum.bin").stat().st_size
    check(size == new["spectrum"]["frames"] * 76, f"spectrum.bin {size} B = frames {new['spectrum']['frames']} x 76")
    s_ref = bytes_of(project / "data" / "spectrum.bin", np.uint8).astype(float)
    s_new = np.frombuffer((out / "spectrum.bin").read_bytes(), np.uint8).astype(float)
    if len(s_ref) == len(s_new):
        lines.append(f"     spectrum.bin vs project: correlation {np.corrcoef(s_ref, s_new)[0, 1]:.4f}, "
                     f"max |diff| {np.abs(s_ref - s_new).max():.0f}")
    else:
        lines.append(f"     spectrum.bin vs project: not compared (project's is {len(s_ref)} B)")
    size = (out / "wave.bin").stat().st_size
    want = new["wave"]["frames"] * 4   # round(11025 x unrounded duration): the json duration is rounded to 1 ms = 11 frames
    check(abs(size - want) <= 4, f"wave.bin {size} B vs 11025 x duration x 4 = {want} B ({(size - want) / 4:+.0f} frames; "
                                 f"vs the 1-ms-rounded json duration {size / 4 - 11025 * new['duration']:+.1f}); "
                                 f"project's {size_of(project / 'data' / 'wave.bin')}")
    w_ref = bytes_of(project / "data" / "wave.bin", "<i2")
    w_new = np.frombuffer((out / "wave.bin").read_bytes(), "<i2")
    if len(w_ref) == len(w_new):
        lines.append(f"     wave.bin vs project: max |diff| {np.abs(w_ref.astype(int) - w_new).max()} (int16)")
    else:
        lines.append(f"     wave.bin vs project: not compared (project's is {len(w_ref) * 2} B)")
    lines.append(f"{len(fails)} miss(es)")
    return lines, fails


def main(argv=None):
    argv = argv or sys.argv[1:]
    lines, fails = compare(Path(argv[0]).expanduser(), Path(argv[1]).expanduser())
    print("\n".join(lines))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
