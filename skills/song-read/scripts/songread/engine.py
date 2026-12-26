"""The paper-to-film engine's data files from a song-read read: DIR/audio.json, DIR/spectrum.bin, DIR/wave.bin in the
format of assets/engine/analysis/analyze.py (paper-to-film), so a film project no longer copies that script.
Grid, onsets, envelopes, bass pitch and spectra all come from this package; only the engine's layout is here."""
import json
from pathlib import Path

import numpy as np

from .dsp import FPS, norm01, smooth_env, strength01
from .pitch import bass_pitch
from .song import read
from .spectra import MEL_BANDS, MEL_FMAX, MEL_FMIN, spectra

WAVE_SR = 11025
FILES = ("audio.json", "spectrum.bin", "wave.bin")
ENGINE_STEMS = {"vocals": "vocal", "drums": "drums", "bass": "bass", "other": "other"}   # song-read name -> engine key


def bar_sections(spec, bar0, bar_s, duration):
    """Sections [{name, start, end}] from a --sections list. Items {name, start_bar, end_bar} count bars as the old
    SECTION_BARS did: bar k starts at bar0 + k bars (bar 0 = song-read's bar 1), null = the song's start / end.
    Items {name, start_s[, end_s]} give seconds; a missing end_s is the next section's start (the last: the end)."""
    out = []
    for k, s in enumerate(spec):
        if "start_s" in s:
            a = float(s["start_s"])
            z = s.get("end_s", spec[k + 1].get("start_s") if k + 1 < len(spec) else None)
            z = duration if z is None else float(z)
        else:
            a = 0.0 if s.get("start_bar") is None else bar0 + bar_s * s["start_bar"]
            z = duration if s.get("end_bar") is None else bar0 + bar_s * s["end_bar"]
        out.append(dict(name=s["name"], start=round(a, 3), end=round(z, 3)))
    return out


def proposed_sections(doc, duration):
    """song-read's proposed sections named by role, numbered where a role repeats (drop1, drop2); the first starts at
    0 and the last ends at the song's end, as in the engine."""
    roles = [s["role"] for s in doc["sections"]]
    seen, out = {}, []
    for k, s in enumerate(doc["sections"]):
        seen[s["role"]] = seen.get(s["role"], 0) + 1
        name = s["role"] + (str(seen[s["role"]]) if roles.count(s["role"]) > 1 else "")
        out.append(dict(name=name, start=0.0 if k == 0 else s["start_s"],
                        end=round(duration, 3) if k == len(roles) - 1 else s["end_s"]))
    return out


def with_energy(sections, rms):
    """Each section's mean raw mix rms over the loudest section's (the energy key four film projects added)."""
    for s in sections:
        seg = rms[int(s["start"] * FPS): int(s["end"] * FPS)]
        s["energy"] = float(seg.mean()) if len(seg) else 0.0
    top = max(s["energy"] for s in sections) or 1.0
    for s in sections:
        s["energy"] = round(s["energy"] / top, 3)
    return sections


def engine_strengths(ons):
    """Onsets {kind: (t, s)} with kick / snare / hat strengths on the engine's scale (dsp.strength01 scale="engine").
    song-read's strength is the amplitude over the 99th percentile, so 20 log10(s) is the peak dB up to an offset
    (exact below the 99th percentile; above it both scales give 1). Vocal strengths are the same in both."""
    out = {}
    for k, (t, s) in ons.items():
        if k in ("kick", "snare", "hat"):
            s = strength01(20 * np.log10(np.maximum(np.asarray(s, float), 1e-12)), scale="engine")
        out[k] = (t, s)
    return out


def wave_bytes(wav):
    """The file as int16 little-endian interleaved stereo at WAVE_SR, peak-normalised (a mono file on both sides)."""
    import soundfile as sf
    import soxr
    y, s0 = sf.read(str(wav), dtype="float32", always_2d=True)
    y = np.repeat(y, 2, axis=1) if y.shape[1] == 1 else y[:, :2]
    y = soxr.resample(y, s0, WAVE_SR)
    peak = float(np.abs(y).max()) + 1e-9
    return (np.clip(y / peak, -1, 1) * 32767).astype("<i2").tobytes()


def export(wav, out_dir, stems_dir=None, bpm=None, first_beat=None, sections=None):
    """Write out_dir/audio.json, spectrum.bin and wave.bin; refuses (SystemExit) if any of them exists.
    sections: a list as for bar_sections, or None for song-read's proposal. Returns (audio.json path, doc, notes)."""
    out_dir = Path(out_dir)
    taken = [f for f in FILES if (out_dir / f).exists()]
    if taken:
        raise SystemExit(f"{out_dir} already has {', '.join(taken)}: the engine export never overwrites; "
                         "move them away or give another --out")
    song, sig = read(wav, stems_dir, bpm, 4, first_beat)
    g = song["grid"]
    if not g["beats"]:
        raise SystemExit("no beat grid, which the engine needs: give the tempo with --bpm (and --first-beat)")
    mix, stems, envs, sr = sig["mix"], sig["stems"], sig["envs"], sig["sr"]
    duration = len(mix) / sr
    n = len(envs["rms"])
    P, bar0 = g["beat_period"], g["bar1_s"]
    secs = bar_sections(sections, bar0, g["meter"] * P, duration) if sections is not None else proposed_sections(song, duration)
    env = {}
    for k in ("rms", "low", "mid", "high") + (tuple(ENGINE_STEMS) if stems else ()):
        env[ENGINE_STEMS.get(k, k)] = [round(float(x), 3) for x in norm01(smooth_env(envs[k]))]
    ons = engine_strengths(sig["ons"])
    onsets = {k: [[round(float(a), 3), round(float(b), 3)] for a, b in zip(t, s)] for k, (t, s) in ons.items()}
    mel, chroma = spectra(mix, stems["other"] if stems else mix, sr, n)
    doc = dict(
        duration=round(duration, 3),
        bpm=round(g["bpm"], 4),
        beat_period=round(P, 6),
        time_signature=g["meter"],
        beats=g["beats"],
        downbeats=g["downbeats"],
        bar0=round(bar0, 4),
        sections=with_energy(secs, envs["rms"]),
        fps=FPS,
        **env,
    )
    if stems:
        doc["bass_midi"] = [round(float(x), 2) for x in bass_pitch(stems["bass"], sr, n)]
    doc.update(
        onsets=onsets,
        wave=dict(file="data/wave.bin", rate=WAVE_SR, channels=2, frames=int(round(duration * WAVE_SR)),
                  layout="int16 little-endian, interleaved L/R, peak-normalized"),
        spectrum=dict(file="data/spectrum.bin", frames=n, mel=MEL_BANDS, chroma=12, fmin=MEL_FMIN, fmax=MEL_FMAX,
                      layout="uint8, frame-major, per frame: mel[0..63] (low->high, per-band normalized dB: 0 = band "
                             "floor (2nd pct), 255 = band 99.5th pct) then chroma[C..B]"),
    )
    notes = [] if stems else ["no stems: the vocal / drums / bass / other envelopes, bass_midi and vocal onsets are "
                              "absent, onsets come from the mix and chroma from the mix (the engine expects stems)"]
    notes += [f"unknown: {u['what']}" for u in song["unknowns"]]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "spectrum.bin").write_bytes(np.concatenate([mel.T, chroma.T], axis=1).tobytes())
    (out_dir / "wave.bin").write_bytes(wave_bytes(wav))
    path = out_dir / "audio.json"
    path.write_text(json.dumps(doc, separators=(",", ":")))
    return path, doc, notes


def load_sections(path):
    """A --sections file: a JSON list of {name, start_bar, end_bar} or {name, start_s[, end_s]}."""
    spec = json.loads(Path(path).read_text())
    if not isinstance(spec, list) or not all(isinstance(s, dict) and "name" in s and ("start_s" in s or "start_bar" in s
                                                                                       or "end_bar" in s) for s in spec):
        raise SystemExit(f"{path}: want a JSON list of {{name, start_bar, end_bar}} or {{name, start_s}}")
    return spec
