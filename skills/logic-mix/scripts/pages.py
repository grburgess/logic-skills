#!/usr/bin/env python3
"""Build a skill's local page from a stored template and data. Nothing is written by hand; nothing overwrites.

    pages.py song-read --song song.json --audio "<the WAV song-read read>" --out DIR [--title T]
    pages.py blind-check|compare|ideas --data data.json --out DIR      (data fields: ../references/pages.md)

Writes DIR/index.html (opens by double-click, loads nothing from the network). song-read also writes DIR/audio/song.m4a;
the other three carry their audio inside the page, and a blind page puts its key in DIR/key.json.
Templates are in ../assets/pages: shell.html, theme.css and player.js are shared by every page kind; a kind adds
<kind>.html, <kind>.js and a function here that turns its input into the page's data. Needs ffmpeg.
The mix review and the drum preview keep their own templates and take the theme from here (with_theme).
"""
import argparse
import base64
import hashlib
import html
import json
import random
import re
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

from build_review import SR, ffmpeg
from measure import loudness

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "pages"
FPS = 10                                                               # energy values per second
SLICE_S = 1                                            # stereo is read per second: long enough to be steady
STEREO_QUIET, ONE_SIDE, PAN_MAX_DB = 0.01, 1e-3, 24    # a band 40 dB under the loud ones; one side 30 dB under the other
AGREE, AGAINST = 0.5, -0.2                             # correlation: from here up the sides agree, under here they cancel
PANNED, PANNED_DB = 0.9, 3                             # one source off centre: the sides alike, one this much louder
WORTH_SAYING, SAME_SPOT_S = 0.1, 2      # trouble is named only within 20 dB of the band's own loud moments
SILENT_DB, SILENT_BELOW_DB, SILENT_S = -70, 50, 3     # silence: this quiet, or this far under the loud parts, this long
BANDS = {"low": (150, "lowpass"), "mid": ((150, 2000), "bandpass"), "high": (4000, "highpass")}   # song-read's
ROLES = {"intro": "Intro", "groove": "Groove", "build": "Build", "drop": "Drop", "peak": "Peak", "break": "Break",
         "breath": "Breather", "outro": "Outro", "section": "Section"}
MOVES = {"rising": "Getting stronger", "falling": "Easing off", "holding": "Holding steady"}


def clock(seconds):
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def unsure(song):
    """True when song-read asks before its grid may be believed (song-read SKILL.md, "Flagged means ask")."""
    grid = song["grid"]
    return bool(song["unknowns"] or grid.get("ambiguous") or grid.get("downbeat_flagged")
                or (grid.get("check") or {}).get("verdict") == "suspect"
                or (grid.get("phrase_check") or {}).get("verdict") == "flagged")


def times(a, b):
    return f"{clock(a)} to {clock(b)}"


def plain(unknown):
    """song-read's question in a musician's words; its own words stay, folded away, as "original"."""
    what, asked = unknown["what"], unknown["question"]
    at = [f"{int(t // 60)}:{t % 60:04.1f}" for t in map(float, re.findall(r"(\d+\.\d+) s\b", asked))]
    tempos = re.search(r"([\d.]+ or [\d.]+) BPM", asked)
    start = ("Which is the start of bar 1: " if what.startswith("downbeat") else "Where does the first phrase start: ")
    kinds = {
        "grid check": ("Does the beat count line up with the song? Tap along for a few bars. If it drifts, say what the "
                       "tempo is and where bar 1 starts.", "Many drum hits fall between the beats that were counted."),
        "downbeat": (start + " or ".join(at) + ", or on another beat?", "More than one starting point fits."),
        "phrase start": (start + " or ".join(at) + "?", "The big changes in the song fall on other bars than expected."),
        "half/double": (f"Does the song feel like {tempos[1] if tempos else 'half or double this'} beats per minute?",
                        "It can be counted at either speed."),
        "tempo unresolved": (f"Does the song feel like {tempos[1]} beats per minute?" if tempos else
                             "What is the tempo of the song?", "The tempo could not be settled by listening to the file."),
        "no steady beat": ("Does this song have a steady beat? If so, what is its tempo?", "No steady pulse was found."),
        "no beat grid": ("What is the tempo, and where does bar 1 start?", "Without them the song cannot be shown in bars."),
    }
    question, why = next((v for k, v in kinds.items() if what.startswith(k)),
                         ("Can you check this song by ear? Something could not be settled.", "See the original note."))
    return {"question": question, "why": why, "original": f"{asked} ({what})"}


def cut(a, b, silences):
    """The parts of a..b that have sound."""
    parts = []
    for quiet, loud in silences:
        if quiet < b and loud > a:
            if quiet > a:
                parts.append((a, quiet))
            a = loud
    return parts + [(a, b)] if b > a else parts


def bar_label(first, last, flagged):
    label = f"pickup to bar {last}" if first < 1 else f"bars {first} to {last}"
    return label + ", estimated" if flagged else label


def section(s, flagged, barred, bars, silences):
    """One section as the page shows it, or None when nothing of it can be heard."""
    parts = cut(s["start_s"], s["end_s"], silences)
    sounding = sum(b - a for a, b in parts)
    if sounding < 1:
        return None
    start, end = parts[0][0], parts[-1][1]
    first, last = s["start_bar"], s["end_bar"]
    heard = [row["bar"] for row in bars if start - 0.05 <= row["start"] < end - 0.05]
    if (start, end) != (s["start_s"], s["end_s"]) and heard:
        first, last = heard[0], heard[-1]
    label = bar_label(first, last, flagged) if barred else ""
    loud, tone = s["loudness_rel"], s["brightness"]
    facts = ["The loudest section" if loud >= 0.999 else "Very quiet next to the loudest section" if loud < 0.05
             else f"{loud:.0%} of the loudest section’s level",
             f"{s['low_end']:.0%} of its energy is low end (under 150 Hz)",
             "Too little high end to judge its brightness" if tone is None
             else "About as bright as the song’s typical bar" if abs(tone) < 1.5
             else f"{abs(tone):.0f} dB {'brighter' if tone > 0 else 'darker'} than the song’s typical bar",
             f"{'Roughly' if flagged else 'About'} {s['density']:.0f} hits per {'bar' if barred else '2 seconds'}"
             + (" (estimate)" if flagged else ""),
             MOVES[s["direction"]]]
    if s["vocal"] is not None:
        facts.append(f"Vocal in {s['vocal']:.0%} of it")
    if sounding < 0.75 * (s["end_s"] - s["start_s"]):
        facts = ["Its numbers are left out: they were measured together with the silence next to it"]
    return {"n": s["index"] + 1, "role": s["role"], "name": ROLES[s["role"]], "start": start, "end": end, "loud": loud,
            "bars": label, "time": ("about " if flagged else "") + times(start, end), "facts": facts,
            "cut": (start, end) != (s["start_s"], s["end_s"]), "span": (first, last), "repeats": s["repeats_section"]}


def fold_scraps(sections, shortest, flagged):
    """What silence leaves of a section, if it is only a scrap, joins the section it touches. Then number what is left."""
    kept = [s for s in sections if not (s["cut"] and s["end"] - s["start"] < shortest)]
    for scrap in (s for s in sections if s not in kept):
        for other in kept:
            if abs(other["end"] - scrap["start"]) < 0.05:
                other["end"] = scrap["end"]
            elif abs(scrap["end"] - other["start"]) < 0.05:
                other["start"] = scrap["start"]
            else:
                continue
            other["time"] = ("about " if flagged else "") + times(other["start"], other["end"])
            if other["bars"]:
                both = other["span"] + scrap["span"]
                other["bars"] = bar_label(min(both), max(both), flagged)
            break
    numbers = {s["n"] - 1: n for n, s in enumerate(kept, 1)}
    for s in kept:
        s["n"], again = numbers[s["n"] - 1], numbers.get(s.pop("repeats"))
        if again and len(s["facts"]) > 1:
            s["facts"].append(f"{'Probably sounds' if flagged else 'Sounds'} like section {again} again")
        del s["cut"], s["span"]
    return kept


def summary(sections, silences, flagged):
    heard = [s for s in sections if s["n"]]
    top = max(heard, key=lambda s: s["loud"])
    count = f"{len(heard)} section{'s' if len(heard) > 1 else ''}."
    text = (f"{'About ' if flagged else ''}{count} The loudest {'looks like' if flagged else 'is'} section {top['n']}, "
            f"the {top['name'].lower()}, {'from ' + top['time'] if not flagged else top['time'].replace('about ', 'from about ')}.")
    if silences:
        text += " The file is silent from " + " and from ".join(times(a, b) for a, b in silences) + "."
    return text


def song_read_data(song, silences=()):
    grid, flagged = song["grid"], unsure(song)
    barred = grid.get("bar1_s") is not None and grid.get("bpm") is not None
    bpm = grid.get("bpm")
    tempo = "no steady tempo found" if bpm is None else f"about {round(bpm, 1):g} BPM, not confirmed" if flagged else f"{round(bpm, 1):g} BPM"
    length = song["input"]["duration_s"]
    heard = [section(s, flagged, barred, song["bars"], silences) for s in song["sections"]]
    # a scrap is under two bars (4 seconds without a grid): a ring-out is often a little over one
    heard = fold_scraps([s for s in heard if s], 2 * 60 / bpm * grid.get("meter", 4) if barred else 4, flagged)
    quiet = [{"n": None, "role": "silence", "name": "Silence", "start": a, "end": b, "loud": 0, "bars": "",
              "time": times(a, b), "facts": ["Nothing to hear: the file is silent here"]} for a, b in silences]
    sections = sorted(heard + quiet, key=lambda s: s["start"])
    start = {row["bar"]: row["start"] for row in song["bars"]}
    rows = [(start[row["bar"]], row["power"]) for row in song["strength"]]
    power = [[a, b, p] for (t, p), (end, _) in zip(rows, rows[1:] + [(length, 0)]) for a, b in cut(t, end, silences)]
    questions = song["unknowns"] or [{"what": "", "question": "Is the tempo right, and bar 1?"}] * flagged
    return {"duration": length, "length": clock(length), "tempo": tempo, "unsure": flagged,
            "questions": [plain(q) for q in questions], "summary": summary(sections, silences, flagged),
            "sections": sections, "power": sorted(power + [[a, b, 0] for a, b in silences])}


def step(phase):
    """0 in agreement, 1 loosely related, 2 cancels in mono: the colour, and the words, of one slice."""
    return 0 if phase >= AGREE else 1 if phase >= AGAINST else 2


def say(phase, width, lean=0):
    """One band in one slice, in words: how wide or which side, and what a sum to mono does to it."""
    where = "near mono" if width < 0.03 else "some width" if width < 0.15 else "wide"
    if phase >= PANNED and abs(lean) >= PANNED_DB:
        where = "panned left" if lean > 0 else "panned right"
    holds = ("holds up in mono", "loosely related",
             "partly cancels in mono" if phase > -0.5 else "cancels in mono")[step(phase)]
    return f"{where}, {holds}"


def spans(seconds):
    """[start, end] stretches from the slices that have trouble, near ones joined."""
    out = []
    for t in seconds:
        if out and t - out[-1][1] <= SAME_SPOT_S:
            out[-1][1] = t + SLICE_S
        else:
            out.append([t, t + SLICE_S])
    return out


def stereo(x, bands, loud):
    """Per slice and band: L/R correlation (-100 to 100), its colour step, width (side share of mid plus side, 0 to
    100) and words; how far left (+) or right the whole sound leans, in dB; and where each band cancels in mono.
    None where it is too quiet to say."""
    left, right = x[:, 0], x[:, 1]
    if np.sum((left - right) ** 2) <= 1e-6 * np.sum((left + right) ** 2):
        return {"mono": True}
    edges = np.arange(0, len(x), SLICE_S * SR)
    counts = np.diff(np.r_[edges, len(x)])
    loud = list(loud)                                    # each band's loud moments, in the order of bands
    ref = max(loud)

    def sums(y):
        add = lambda v: np.add.reduceat(v, edges) / counts
        return add(y[:, 0] ** 2), add(y[:, 1] ** 2), add(y[:, 0] * y[:, 1])

    def leans(ll, rr):
        return np.clip(10 * np.log10((ll + 1e-20) / (rr + 1e-20)), -PAN_MAX_DB, PAN_MAX_DB)

    words, out, trouble = [], {}, []
    named = {"low": ("Low end", "s"), "mid": ("Mids", ""), "high": ("Highs", "")}
    for (name, y), own in zip(bands.items(), loud):
        ll, rr, lr = sums(y)
        level = np.sqrt((ll + rr) / 2)
        # one side alone has nothing to cancel against, so it holds up
        one = np.minimum(ll, rr) <= np.maximum(ll, rr) * ONE_SIDE
        phase = np.where(one, 1.0, lr / np.sqrt(ll * rr + 1e-30)).clip(-1, 1)
        width = ((ll + rr - 2 * lr) / (2 * (ll + rr) + 1e-30)).clip(0, 1)
        band = out[name] = {"phase": [], "kind": [], "width": [], "said": []}
        worst = []
        for i, (ok, c, w, lean) in enumerate(zip((level > ref * STEREO_QUIET).tolist(), phase.tolist(), width.tolist(),
                                                 leans(ll, rr).tolist())):
            if c >= PANNED and abs(lean) >= PANNED_DB:
                w = 0.0                                            # one source off to a side has no spread
            text = say(c, w, lean) if ok else "silent"
            if text not in words:
                words.append(text)
            band["phase"].append(round(c * 100) if ok else None)
            band["kind"].append(step(c) if ok else None)
            band["width"].append(round(w * 100) if ok else None)
            band["said"].append(words.index(text))
            if ok and step(c) == 2 and level[i] > max(own * WORTH_SAYING, ref * STEREO_QUIET):
                worst.append((i * SLICE_S, c))
        if worst:
            who, s = named[name]
            partly = "partly " if min(c for _, c in worst) > -0.5 else ""
            trouble.append({"says": f"{who} {partly}cancel{s} in mono", "spans": spans([t for t, _ in worst])})
    ll, rr, _ = sums(x)
    heard = np.sqrt((ll + rr) / 2) > ref * STEREO_QUIET
    return {"mono": False, "slice": SLICE_S, "words": words, "bands": out, "trouble": trouble,
            "balance": [round(float(v), 1) if ok else None for ok, v in zip(heard, leans(ll, rr))]}


def energy(audio):
    """Level of each band, FPS times a second, 0-100 against that band's own loud moments."""
    raw = ffmpeg("-i", str(audio), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-")
    x = np.frombuffer(raw, "<f4").reshape(-1, 2).astype(float)       # each channel: a sum would cancel out-of-phase sound
    hop = SR // FPS
    edges = np.arange(0, len(x), hop)
    power = lambda y: np.add.reduceat((y ** 2).mean(axis=1), edges) / hop
    bands = {name: sosfilt(butter(4, hz, kind, fs=SR, output="sos"), x, axis=0) for name, (hz, kind) in BANDS.items()}
    levels = {name: np.sqrt(power(y)) for name, y in bands.items()}
    loud = {name: np.percentile(v, 99) for name, v in levels.items()}
    floor = max(max(loud.values()) * 0.03, 1e-9)                      # an empty band stays empty
    db = 10 * np.log10(power(x) + 1e-20)
    quiet = db < max(SILENT_DB, np.percentile(db, 95) - SILENT_BELOW_DB)
    turns = np.flatnonzero(np.diff(np.r_[False, quiet, False]))        # where each quiet stretch starts and ends
    silences = [[a / FPS, round(min(b / FPS, len(x) / SR), 1)] for a, b in zip(turns[::2].tolist(), turns[1::2].tolist())
                if b - a >= SILENT_S * FPS - 1]
    for a, b in silences:
        for v in levels.values():
            v[int(a * FPS):int(np.ceil(b * FPS))] = 0
    return {"fps": FPS, "silences": silences, "stereo": stereo(x, bands, loud.values()),
            **{name: np.minimum(100, v / max(loud[name], floor) * 100).round().astype(int).tolist()
               for name, v in levels.items()}}


def theme_css():
    """theme.css with the font inside it: the one place any page gets its colours and fonts."""
    font = base64.b64encode((ASSETS / "michroma.woff2").read_bytes()).decode()
    return (ASSETS / "theme.css").read_text().replace("MICHROMA", font)


def with_theme(template):
    """A skill's own page template with the shared theme and the record put in."""
    return template.replace("__THEME__", theme_css()).replace("__RECORD__", (ASSETS / "record.js").read_text())


def record_levels(audio):
    """What record.js draws from."""
    found = energy(audio)
    return {key: found[key] for key in ("fps", *BANDS)}


def fill(kind, title, data, scripts, css=""):
    """shell.html with the theme, this kind's body and the scripts, all in one file."""
    read = lambda name: (ASSETS / name).read_text()
    parts = {"title": html.escape(title),
             "css": theme_css() + css,
             "body": read(f"{kind}.html"),
             "data": json.dumps({**data, "title": title}).replace("<", "\\u003c"),
             "js": "\n".join(read(name) for name in scripts)}
    before, *rest = read("shell.html").split("{{")      # one pass, so nothing in the data is filled in again
    return before + "".join(parts[name] + tail for name, tail in (piece.split("}}", 1) for piece in rest))


def free(*targets):
    for target in targets:
        if target.exists():
            raise SystemExit(f"already exists, nothing made: {target}")


def render(kind, title, data, audio, out):
    """A page with its song beside it."""
    page, song = out / "index.html", out / "audio" / "song.m4a"
    free(page, song)
    text = fill(kind, title, data, ("player.js", "record.js", f"{kind}.js"))
    song.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg("-i", str(audio), "-vn", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(song))
    with page.open("x") as handle:
        handle.write(text)
    return page


# ---------------------------------------------------------------- the three listening pages

def read_audio(path, start=0.0, end=None):
    """Stereo at SR, from start to end in seconds; silent where the file has already ended."""
    if not path.is_file():
        raise SystemExit(f"no such audio file: {path}")
    raw = ffmpeg("-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-")
    x = np.frombuffer(raw, "<f4").reshape(-1, 2)
    if start * SR >= len(x):
        raise SystemExit(f"{path} is over before {start:.1f} s")
    x = x[round(start * SR):None if end is None else round(end * SR)]
    return x if end is None else pad(x, round(end * SR) - round(start * SR))


def pad(x, frames):
    return np.pad(x, ((0, max(0, frames - len(x))), (0, 0)))


def embed(x):
    """AAC as text, to sit inside a page; one channel when both are the same."""
    with tempfile.TemporaryDirectory() as folder:
        channels = 1 if np.array_equal(x[:, 0], x[:, 1]) else 2
        wavfile.write(f"{folder}/x.wav", SR, x[:, :channels].astype(np.float32))
        ffmpeg("-i", f"{folder}/x.wav", "-map_metadata", "-1", "-c:a", "aac", "-b:a", f"{96 * channels}k",
               f"{folder}/x.m4a")
        return base64.b64encode(Path(f"{folder}/x.m4a").read_bytes()).decode()


def together(clips, peak=0.95):
    """One gain for all of them, so their levels against each other stay."""
    gain = peak / max(max(np.abs(x).max() for x in clips), 1e-9)
    return [x * gain for x in clips]


def equally_loud(clips):
    """Each turned down to the quietest one (integrated loudness)."""
    found = []
    with tempfile.TemporaryDirectory() as folder:
        for i, x in enumerate(clips):
            wavfile.write(f"{folder}/{i}.wav", SR, x.astype(np.float32))
            found.append(loudness(f"{folder}/{i}.wav")["integrated_lufs"])
    if None in found:
        raise SystemExit("cannot match loudness: a version is silent")
    return [x * 10 ** ((min(found) - level) / 20) for x, level in zip(clips, found)]


def bars_of(data):
    """Seconds per bar, or None when the data gives no tempo."""
    return 60 / data["bpm"] * data.get("beats_per_bar", 4) if data.get("bpm") else None


def span(bar, bars):
    """(start, end) in seconds of bars [first, last] in a file that starts at bar 1; the whole file without them."""
    return ((bars[0] - 1) * bar, bars[1] * bar) if bar and bars else (0.0, None)


def blind_check(data, folder):
    before, after = data.get("before", 1.3), data.get("after", 1.0)
    found = list(data["clips"])
    if data.get("shuffle", True):
        random.SystemRandom().shuffle(found)
    clips, leads, key = [], [], []
    for number, clip in enumerate(found, 1):
        name, at = clip.get("audio") or data["audio"], clip["at"]
        start = clip.get("from", at - before)                     # may lie before the file: silence goes there
        x = read_audio(folder / name, max(0.0, start), clip.get("to", at + after)).copy()
        ramp = np.linspace(0, 1, min(len(x), SR // 100))[:, None]
        x[:len(ramp)] *= ramp
        x[len(x) - len(ramp):] *= ramp[::-1]
        clips.append(x)
        leads.append((round((at - max(0.0, start)) * SR), round((at - start) * SR)))       # in the audio, wanted
        key.append({"clip": number, "audio": name, "at": at, **clip.get("key", {})})
    # silence around the short ones: the same length and the same place for the mark, so neither tells anything
    lead = max(wanted for _, wanted in leads)
    clips = [np.pad(x, ((lead - has, 0), (0, 0))) for x, (has, _) in zip(clips, leads)]
    frames = max(len(x) for x in clips)
    shown = [{"mark": round(lead / frames, 4), "seconds": frames / SR, "audio": [[embed(pad(x, frames))]]}
             for x in together(clips, 0.7)]
    return {"question": data.get("question", "Does this note stick out?"), "intro": data.get("intro", ""),
            "answers": data.get("answers", ["sticks out", "fine", "cannot tell"]), "clips": shown}, key


def compare(data, folder):
    blind, views = data.get("blind", False), data.get("views") or [""]
    versions = list(data["versions"])
    if blind:
        random.SystemRandom().shuffle(versions)
    labels = [chr(65 + i) if blind else v["name"] for i, v in enumerate(versions)]
    bar, bars = bars_of(data), data.get("bars")
    start, end = span(bar, bars)
    found = [[read_audio(folder / (v["audio"][view] if isinstance(v["audio"], dict) else v["audio"]), start, end)
              for v in versions] for view in views]
    frames = max(len(x) for row in found for x in row)
    match, audio = data.get("match", True), []
    if isinstance(match, list) and set(match) - set(views):
        raise SystemExit(f'"match" names no such view: {", ".join(sorted(set(match) - set(views)))}')
    for view, row in zip(views, found):
        row = [pad(x, frames) for x in row]
        matched = view in match if isinstance(match, list) else match
        audio.append([embed(x) for x in together(equally_loud(row) if matched else row)])
    first = bars[0] if bar and bars else 1
    jumps = [[name, (at - first) * bar if bar else at] for name, at in data.get("jumps", {}).items()]
    out = {"intro": data.get("intro", ""), "labels": labels, "views": data.get("views", []), "audio": audio,
           "length": frames / SR, "bar": bar, "firstBar": first, "jumps": jumps, "loop": data.get("loop", False),
           "matched": match, "questions": data.get("questions", ["Keep"])}
    return out, {label: v["name"] for label, v in zip(labels, versions)} if blind else None


def ideas(data, folder):
    bar, found = bars_of(data), []
    for idea in data["ideas"]:
        start, end = span(bar, idea.get("bars"))
        now = idea.get("now", data.get("now"))
        row = [read_audio(folder / name, start, end) for name in (now, idea["audio"]) if name]
        frames = max(len(x) for x in row)
        found.append((idea, [pad(x, frames) for x in row]))
    # one gain for the whole page and no matching: what an idea takes away or adds has to be heard
    level = together([x for _, row in found for x in row])
    cards = []
    for idea, row in found:
        heard, level = level[:len(row)], level[len(row):]
        cards.append({**{k: idea.get(k, "") for k in ("title", "who", "why")}, "bars": idea.get("bars"),
                      "length": len(row[0]) / SR, "audio": [[embed(x) for x in heard]]})
    return {"intro": data.get("intro", ""), "answers": data.get("answers", ["keep", "no", "later"]), "bar": bar,
            "ideas": cards}, None


KINDS = {"blind-check": blind_check, "compare": compare, "ideas": ideas}


def listening_page(kind, path, out):
    """One of the three from its data file. Audio paths in it are relative to the file's own folder."""
    page, key_file = out / "index.html", out / "key.json"
    free(page, key_file)
    data = json.loads(path.read_text())
    try:
        shown, key = KINDS[kind](data, path.parent)
        title = data["title"]
    except KeyError as missing:
        raise SystemExit(f"{path}: missing field {missing}")
    text = fill(kind, title, shown, ("player.js", "listen.js", f"{kind}.js"), (ASSETS / "listen.css").read_text())
    out.mkdir(parents=True, exist_ok=True)
    if key is not None:
        with key_file.open("x") as handle:
            json.dump(key, handle, indent=1)
    with page.open("x") as handle:
        handle.write(text)
    return page


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    kinds = parser.add_subparsers(dest="kind", required=True)
    p = kinds.add_parser("song-read")
    p.add_argument("--song", required=True, type=Path)
    p.add_argument("--audio", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--title", help="shown on the page; default: the audio file's name")
    for kind in KINDS:
        q = kinds.add_parser(kind)
        q.add_argument("--data", required=True, type=Path)
        q.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.kind in KINDS:
        print(listening_page(args.kind, args.data, args.out))
        return
    song = json.loads(args.song.read_text())
    with args.audio.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != song["input"]["sha256"]:
            raise SystemExit(f"{args.audio} is not the audio that {args.song} was read from")
    env = energy(args.audio)
    data = {**song_read_data(song, env.pop("silences")), "stereo": env.pop("stereo"), "env": env}
    print(render(args.kind, args.title or args.audio.stem, data, args.audio, args.out))


if __name__ == "__main__":
    main()
