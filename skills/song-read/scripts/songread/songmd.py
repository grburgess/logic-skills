"""song.md: the read of one song in a few lines for agents (at most 350 words). Every descriptive word has its
number on the same line; the only words used are plain role names and rising / falling / holding."""
import re
from pathlib import Path

from . import vocab

MAX_WORDS = 350


def _t(s):
    return f"{int(s // 60)}:{int(s % 60):02d}"


def grid_line(doc):
    g = doc["grid"]
    if not g.get("beats"):
        q = next((u["question"] for u in doc["unknowns"]), "Give the tempo with --bpm.")
        return f"Grid: none; sections are on 2-s blocks. {q}"
    meter = f"{g['meter']}/4"
    check = (g.get("check") or {}).get("verdict", "-")
    line = f"Grid: {g['bpm']:.2f} BPM, {meter}, bar 1 at {g['bar1_s']:.2f} s, grid check {check}"
    if g.get("clarity") is not None:
        line += f", pulse clarity {g['clarity']:.2f}"
    if g.get("ambiguous"):
        q = next((u["question"] for u in doc["unknowns"] if "BPM?" in u["question"]), "")
        line += f". Ambiguous: {q} (the grid uses {g['bpm']:.2f})"
    line += "."
    q = next((u["question"] for u in doc["unknowns"] if _is_downbeat(u)), None)
    if g.get("downbeat_flagged") and q:
        line += f" Downbeat uncertain: {q}"
    return line


def _is_downbeat(u):
    return u["what"].startswith("downbeat uncertain")


def pickup_span(s):
    """A section that starts before bar 1, by its times: bars before bar 1 count down to 0, so name them and never
    print negative bars: "0:00–0:56 (pickup + bars 1–24)", or "(before bar 1)" when it ends there too."""
    bars = "before bar 1" if s["end_bar"] < 1 else f"pickup + bars 1–{s['end_bar']}"
    return f"{_t(s['start_s'])}–{_t(s['end_s'])} ({bars})"


def section_line(doc, s, level=0, words=()):
    """One section; level 1 leaves out brightness and density, level 2 also low end and vocal (to stay in MAX_WORDS)."""
    gridded = bool(doc["grid"].get("downbeats"))
    if gridded and s["start_bar"] < 1:
        span = pickup_span(s)
    else:
        span = f"{'bars' if gridded else 'blocks'} {s['start_bar']}–{s['end_bar']} ({_t(s['start_s'])}–{_t(s['end_s'])})"
    word = vocab.word_for(s, words)
    parts = [f"{span}: {s['role']}" + (f' ("{word}")' if word else ""), f"loudness {s['loudness_rel']:.2f}"]
    if level < 2:
        parts.append(f"low end {s['low_end']:.2f}")
    if level < 1:
        b = s["brightness"]
        parts += ["brightness –" if b is None else f"brightness {b:+.1f} dB", f"density {s['density']:.1f}"]
    if s["vocal"] is not None and level < 2:
        parts.append(f"vocal {s['vocal']:.2f}")
    parts.append(f"{s['direction']} {s['power_change']:+.2f}")
    if s["repeats_section"] is not None:
        parts.append(f"like {s['repeats_section']}")
    return f"{s['index']}. " + ", ".join(parts)


def render(doc, words=None):
    """The fullest version that fits in MAX_WORDS. words: vocabulary entries (default: the bank's learned vocabulary)."""
    words = vocab.load() if words is None else words
    for level in (0, 1, 2):
        text = _render(doc, level, words)
        if word_count(text) <= MAX_WORDS:
            break
    return text


def _render(doc, level, words=()):
    name = Path(doc["input"]["path"]).name
    unit = "bar" if doc["grid"].get("downbeats") else "2-s block"
    legend = ["loudness = share of the loudest section", "low end = low-band share 0-1"]
    if level < 1:
        legend += ["brightness = 4 kHz+ band vs the whole mix, dB from the song's median bar (– = too quiet to tell)",
                   f"density = onsets per {unit}"]
    if level < 2 and doc["stems"]:
        legend.append("vocal = share of bars with vocals")
    legend += ["rising / falling / holding = power change 0-1", "like N = similar to section N"]
    lines = [f"# {name} ({_t(doc['input']['duration_s'])})", "", grid_line(doc), "",
             "Sections (" + "; ".join(legend) + "):"]
    lines += [section_line(doc, s, level, words) for s in doc["sections"]]
    lines += ["", f"Arc: {doc['arc']['summary']}."]
    rest = [u for u in doc["unknowns"] if not _is_downbeat(u)]   # the downbeat question is on the grid line
    if rest:
        lines += ["", "Unknowns:"]
        lines += [f"- {re.split(r'[:(]', u['what'])[0].strip()}: {u['question']}" for u in rest]
    return "\n".join(lines) + "\n"


def word_count(text):
    return len(text.split())
