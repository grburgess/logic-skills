"""Assemble song.json from a WAV (and optional stems), and write it without ever overwriting an earlier read."""
import json
import re
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from . import io, songmd
from .dsp import envelopes
from .grid import fit_grid, unknown
from .onsets import as_pairs, drum_onsets, mix_onsets, vocal_onsets
from .sections import phrase_check, propose
from .shape import bar_spans, bar_table, strength_curve, strength_per_bar
from .tempo import onset_envelope

NO_GRID_LAG_S = 8.0   # repetition lag without a grid (4 bars at 120 BPM)
SCHEMA = Path(__file__).resolve().parents[2] / "references" / "song.schema.json"


def validate(doc):
    """Raise jsonschema.ValidationError unless doc matches references/song.schema.json; returns doc."""
    import jsonschema
    jsonschema.validate(doc, json.loads(SCHEMA.read_text()))
    return doc


def analyze(wav, stems_dir=None, bpm=None, meter=4, first_beat=None, sr=io.SR):
    """The song.json dict for one WAV. With a stems folder the drums stem gives the onsets and joins the mix in the
    tempo envelope; without, everything comes from the mix."""
    return read(wav, stems_dir, bpm, meter, first_beat, sr)[0]


def read(wav, stems_dir=None, bpm=None, meter=4, first_beat=None, sr=io.SR):
    """(song.json dict, signals): signals = the mono mix, the stems (or None), the raw 100 fps envelopes and the onsets
    {kind: (times, strength)} the read was made from (the engine export builds on them)."""
    info = io.describe(wav)
    mix = io.load_mono(wav, sr)
    duration = len(mix) / sr
    stems = io.load_stems(stems_dir, len(mix), sr) if stems_dir else None
    if stems:
        ons = drum_onsets(stems["drums"], sr) | vocal_onsets(stems["vocals"], sr)
        o, ofps = onset_envelope([stems["drums"], mix], sr)
    else:
        ons = mix_onsets(mix, sr)
        o, ofps = onset_envelope([mix], sr)
    envs = envelopes(mix, sr, stems)
    grid, unknowns = fit_grid(o, ofps, duration, ons, envs, meter, bpm, first_beat, stems=bool(stems))
    spans = bar_spans(grid, duration)
    if not grid["beats"]:
        unknowns.append(unknown("no beat grid: the per-bar table and strength use 2-second blocks, not bars",
                                "Give the tempo with --bpm (and --first-beat) to get a table on bars."))
    lag = 16 * grid["beat_period"] if grid["beat_period"] else NO_GRID_LAG_S
    doc = dict(
        version=version("song-read"),
        input=info,
        stems=bool(stems),
        grid=grid,
        onsets=as_pairs(ons),
        bars=bar_table(spans, envs, ons, tuple(stems) if stems else ()),
        strength=strength_per_bar(strength_curve(mix, sr, lag), spans),
    )
    phrase, question = phrase_check(doc) if first_beat is None else (None, None)   # a bar 1 the user gave is not asked
    grid["phrase_check"] = phrase
    if question:
        unknowns.append(question)
    doc["sections"], doc["arc"] = propose(doc)
    doc.update(unknowns=unknowns, generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return validate(doc), dict(mix=mix, stems=stems, envs=envs, ons=ons, sr=sr)


def next_path(out_dir):
    """song.json if free, else song-<n>.json for the next free n (n >= 2)."""
    out_dir = Path(out_dir)
    if not (out_dir / "song.json").exists():
        return out_dir / "song.json"
    taken = [int(m.group(1)) for p in out_dir.glob("song-*.json") if (m := re.fullmatch(r"song-(\d+)\.json", p.name))]
    return out_dir / f"song-{max(taken + [1]) + 1}.json"


def latest(out_dir):
    """The most recent song.json / song-<n>.json in a folder, or None."""
    out_dir = Path(out_dir)
    taken = [(int(m.group(1)), p) for p in out_dir.glob("song-*.json") if (m := re.fullmatch(r"song-(\d+)\.json", p.name))]
    if taken:
        return max(taken)[1]
    return out_dir / "song.json" if (out_dir / "song.json").exists() else None


def changed_fields(old, new):
    """Top-level fields whose value differs (generated_at always does and is left out)."""
    keys = sorted(set(old) | set(new))
    return [k for k in keys if k != "generated_at" and old.get(k) != new.get(k)]


def write(doc, out_dir):
    """Write doc as JSON (validated first) and song.md beside it; never overwrite: a second read goes to song-<n>.json
    and song-<n>.md, with song-<n>.diff.txt naming the top-level fields that changed from the previous read.
    Returns the JSON path written."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    prev = latest(out_dir)
    path = next_path(out_dir)
    validate(doc)
    text = json.dumps(doc, separators=(",", ":"))
    path.write_text(text + "\n")
    path.with_suffix(".md").write_text(songmd.render(doc))
    if prev is not None:
        changed = changed_fields(json.loads(prev.read_text()), json.loads(text))
        lines = [f"{path.name} vs {prev.name}: " + ("changed: " + ", ".join(changed) if changed else "no field changed")]
        path.with_suffix(".diff.txt").write_text("\n".join(lines) + "\n")
    return path
