#!/usr/bin/env python3
"""Build the listenable review page for one mix round. Reads audio only; writes <mix folder>/review-N/.

    build_review.py "<mix folder>" [--round 0] [--phase "<mix folder>/phase-0.json"] [--check]

Reads <mix folder>/review-N.json (format: references/review-page.md), round-N.wav and stems/*.wav
(stems-N/ for round N above 0). --mix picks another bounce of that round, such as round-1b.wav.
Writes review-N/index.html (opens by double-click) and review-N/audio/*.m4a. --check only validates.
"""

import argparse
import getpass
import html
import json
import os
import re
import subprocess
import zipfile
from pathlib import Path

import numpy as np
from scipy.signal import coherence, correlate, csd, welch

SR = 44100
TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "review_template.html"
MAX_BOOST_DB = 12.0          # solo stems are encoded louder by this, then played back turned down
PASS_LEFTOVER_DB = -10.0     # how far down the part must be in what is left after removing it
PASS_GAIN_ERROR_DB = 2.0     # fitted level of the part against its fader path
PHASE_AUDIBLE_DB = -20       # same limits phase.py uses before flagging a pair
PHASE_LEVEL_DIFF_DB = 10
THIRD_OCTAVES = [31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000,
                 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000]


def lin(db):
    return 10 ** (db / 20)


def db(power):
    return 10 * np.log10(power + 1e-20)


def ffmpeg(*args, data=None):
    run = subprocess.run(["ffmpeg", "-v", "error", "-nostdin" if data is None else "-y", *args],
                         input=data, capture_output=True)
    if run.returncode:
        raise SystemExit("ffmpeg failed: " + run.stderr.decode(errors="replace").strip())
    return run.stdout


def load(path, frames):
    """Stereo float32 at SR, cut or zero-padded to the song length."""
    raw = ffmpeg("-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-")
    x = np.frombuffer(raw, "<f4").reshape(-1, 2)
    out = np.zeros((frames, 2), np.float32)
    out[:min(frames, len(x))] = x[:frames]
    return out


def encode(x, path, kbps):
    ffmpeg("-f", "f32le", "-ac", "2", "-ar", str(SR), "-i", "-", "-c:a", "aac", "-b:a", f"{kbps}k",
           "-movflags", "+faststart", str(path), data=np.ascontiguousarray(x, "<f4").tobytes())


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


# ---------------------------------------------------------------- content file

def validate(content, stems):
    """Every problem in one list, so the writer can fix them all at once."""
    errors = []
    for key in ("song", "tempo", "beats_per_bar", "end_bar", "sections", "output_gain_db", "people", "plan"):
        if key not in content:
            errors.append(f'missing top-level key "{key}"')
    if errors:
        return errors
    last = content["end_bar"] + 1

    def bars(value, where):
        if not (isinstance(value, list) and len(value) == 2 and 1 <= value[0] < value[1] <= last):
            errors.append(f"{where}: time range {value} is outside the song; use [from_bar, to_bar] "
                          f"with 1 <= from < to <= {last} (to_bar is where it stops)")

    def tracks(value, where):
        for name in value:
            if name not in stems:
                errors.append(f'{where}: unknown track "{name}". Stem names are: {", ".join(sorted(stems))}')

    for s in content["sections"]:
        bars(s.get("bars"), f'section "{s.get("id")}"')
    for key in ("gains_db", "labels", "buses"):
        tracks(content.get(key, {}), key)
    for bus, members in content.get("buses", {}).items():
        tracks(members, f"buses[{bus}]")
    items = [(f'{p.get("name")} note "{n.get("title")}"', n) for p in content["people"] for n in p["notes"]]
    items += [(f'plan row {r.get("id")}', r) for r in content["plan"]]
    items += [(f'question {q.get("id")}', q) for q in content.get("questions", [])]
    for where, item in items:
        tracks(item.get("tracks", []), where)
        for play in item.get("plays", []):
            bars(play.get("bars"), where)
    for key in ("plan", "questions"):
        ids = [r.get("id") for r in content.get(key, [])]
        if len(ids) != len(set(ids)):
            errors.append(f"{key}: ids must be unique, got {ids}")
    if "path" in content:
        check_path_steps(content, bars, tracks, last, errors)
    for p in content.get("previews", []):
        where = f'preview "{p.get("id")}"'
        if p.get("bars") is not None:
            bars(p["bars"], where)
        tracks([c["track"] for c in p["changes"]], where)
        if p.get("source") and len(p["changes"]) != 1:
            errors.append(f'{where}: with a "source" bounce, give exactly one change (the bounce is one part)')
    for p in content.get("pair_audio", []):
        tracks([p.get("a"), p.get("b")], "pair_audio")
    for chart in content.get("charts", []):
        where = f'chart "{chart.get("title")}"'
        if chart.get("type") not in ("section_loudness", "spectrum"):
            errors.append(f'{where}: type must be "section_loudness" or "spectrum"')
        if chart.get("type") == "spectrum":
            bars(chart.get("bars"), where)
            tracks(chart.get("tracks", []), where)
    return errors


def check_path_steps(content, bars, tracks, last, errors):
    """The optional "path": the steps to try, what each depends on, and how they affect each other."""
    path = content["path"]
    steps = {s.get("id"): s for s in path.get("steps", [])}
    if not steps or len(steps) != len(path["steps"]):
        errors.append("path: needs steps with unique ids")
        return
    stages = {s.get("id") for s in path.get("stages", [])}
    previews = {p.get("id") for p in content.get("previews", [])}
    links = {"row": {r.get("id") for r in content["plan"]}, "question": {q.get("id") for q in content.get("questions", [])},
             "note": {n.get("id") for p in content["people"] for n in p["notes"] if n.get("id")}}

    def known(step_id, where):
        if step_id not in steps:
            errors.append(f'{where}: unknown step id "{step_id}"')
        return step_id in steps

    for sid, s in steps.items():
        where = f"path step {sid}"
        missing = [k for k in ("num", "stage", "title", "do", "where", "decides", "bars", "answers") if k not in s]
        if missing:
            errors.append(f"{where}: missing {', '.join(missing)}")
            continue
        if s["stage"] not in stages:
            errors.append(f'{where}: unknown stage "{s["stage"]}"')
        if s["where"] not in ("page", "logic_you", "logic_claude"):
            errors.append(f'{where}: "where" must be page, logic_you or logic_claude')
        for b in s["bars"]:
            bars(b, where)
        for play in s.get("plays", []):
            bars(play.get("bars"), where)
            if play.get("preview") and play["preview"] not in previews:
                errors.append(f'{where}: unknown preview "{play["preview"]}"')
        tracks(s.get("tracks", []), where)
        if s.get("shares") and s["shares"] not in links["question"]:
            errors.append(f'{where}: "shares" names an unknown question "{s["shares"]}"')
        for link in s.get("links", []):
            for kind, ids in links.items():
                if kind in link and link[kind] not in ids:
                    errors.append(f'{where}: link to unknown {kind} "{link[kind]}"')
        for need in s.get("needs", []):
            if not known(need.get("step"), where):
                continue
            tests = [k for k in ("is", "not", "settled") if k in need]
            if len(tests) != 1:
                errors.append(f'{where}: each need takes exactly one of "is", "not", "settled"')
            elif tests[0] != "settled":
                values = {a.get("value") for a in steps[need["step"]].get("answers", [])}
                for value in need[tests[0]]:
                    if value not in values:
                        errors.append(f'{where}: "{value}" is not an answer of step {need["step"]}')
                if not need.get("why"):
                    errors.append(f'{where}: a need with "{tests[0]}" wants "why", shown when the step is not needed')
        for dep in s.get("any_done", {}).get("ids", []):
            known(dep, where)

    seen = {}

    def visit(sid, trail):
        if seen.get(sid) == "done":
            return
        if sid in trail:
            errors.append("path: circular conditions: " + " -> ".join(trail[trail.index(sid):] + [sid]))
            return
        s = steps[sid]
        for dep in [n.get("step") for n in s.get("needs", [])] + s.get("any_done", {}).get("ids", []):
            if dep in steps:
                visit(dep, trail + [sid])
        seen[sid] = "done"

    for sid in steps:
        visit(sid, [])
    for r in path.get("relations", []):
        if known(r.get("from"), "path relation") and known(r.get("to"), "path relation"):
            if not r.get("text") or not r.get("short"):
                errors.append(f'path relation {r["from"]} -> {r["to"]}: needs "short" and "text"')
    for p in path.get("pressure", []):
        if not 1 <= p.get("bar", 0) <= last:
            errors.append(f'path pressure point "{p.get("label")}": bar {p.get("bar")} is outside the song')


def write_zip(path, top, page, audio_files):
    """One folder, index.html and audio/, safe to hand to someone else. Replaces path only when complete."""
    text = re.sub(r"base64,[A-Za-z0-9+/=]+", "", page).lower()  # an embedded font is letters, not text
    private = [word for word in (str(Path.home()), getpass.getuser()) if word.lower() in text]
    if private:
        path.unlink(missing_ok=True)
        print(f"NO ZIP: the page text contains {', '.join(private)}; take it out of the content file and rebuild")
        return None
    part = path.with_name(path.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as z:  # the audio is already compressed
            z.writestr(f"{top}/index.html", page, compress_type=zipfile.ZIP_DEFLATED)
            for f in audio_files:
                z.write(f, f"{top}/audio/{f.name}")
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)
    return path


def markdown(text):
    """The subset the agents write: headings, bold, italics, code, nested lists, tables."""
    def inline(s):
        s = html.escape(s, quote=False)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        return re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", s)

    out, lists, table = [], [], []

    def close(depth=-1):
        while lists and lists[-1][0] > depth:
            out.append(f"</li></{lists.pop()[1]}>")

    def flush_table():
        if table:
            head, *rows = [r for r in table if not re.fullmatch(r"[\s|:-]+", r)]
            cells = lambda r: [inline(c.strip()) for c in r.strip().strip("|").split("|")]
            out.append('<div class="scroll"><table><thead><tr>' + "".join(f"<th>{c}</th>" for c in cells(head))
                       + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in cells(r)) + "</tr>" for r in rows)
                       + "</tbody></table></div>")
            table.clear()

    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("|"):
            close()
            table.append(stripped)
            continue
        flush_table()
        if not stripped:
            continue
        item = re.match(r"(\s*)(-|\d+\.)\s+(.*)", line)
        head = re.match(r"(#{1,4})\s+(.*)", stripped)
        if item:
            depth, kind = len(item[1]), "ul" if item[2] == "-" else "ol"
            close(depth)
            if lists and lists[-1][0] == depth:
                out.append("</li><li>")
            else:
                start = f' start="{item[2][:-1]}"' if kind == "ol" and item[2] != "1." else ""
                out.append(f"<{kind}{start}><li>")
                lists.append((depth, kind))
            out.append(inline(item[3]))
        else:
            close()
            out.append(f"<h4>{inline(head[2])}</h4>" if head else f"<p>{inline(stripped)}</p>")
    close()
    flush_table()
    return "".join(out)


# ---------------------------------------------------------------- previews

def validate_path(mix, stems, gains, buses, track, sl, bounce=None):
    """Is `track` in the mix as a plain level change of its stem (or of its group bounce)? Fit it and see what is left.

    A bounce already carries the track's effects and Stereo Out, so it is expected at 0 dB."""
    in_bus = {m for members in buses.values() for m in members}
    if track in in_bus and bounce is None:
        return None, {"passed": False, "reason": "it reaches the mix through a group with its own effects, "
                      "so its separate file is not what is in the mix"}
    x_all = (stems[track] if bounce is None else bounce)[sl]
    expected = gains[track] if bounce is None else 0.0
    if np.abs(x_all).max() < 1e-4:
        return None, {"passed": False, "reason": "the track is silent in this range"}
    fitted, stats = [], {"expected_gain_db": round(expected, 2), "fitted_gain_db": [],
                         "leftover_db": [], "lag_samples": []}
    for c in (0, 1):
        x = x_all[:, c].astype(np.float64)
        y = mix[sl, c].astype(np.float64)
        for name, s in stems.items():
            if name != track and name not in in_bus:
                y = y - lin(gains[name]) * s[sl, c]
        f, sxy = csd(x, y, SR, nperseg=8192)
        _, pxx = welch(x, SR, nperseg=8192)
        band = (f >= 20) & (f < 10000)
        k = float(sxy[band].sum().real / pxx[band].sum())
        rest = y - k * x

        def linked(other):
            f, coh = coherence(rest, other, SR, nperseg=16384)
            _, power = welch(rest, SR, nperseg=16384)
            return (np.nan_to_num(coh) * power)[(f >= 20) & (f < 10000)]  # silence gives 0/0: nothing is left

        # unrelated signals still look slightly alike in a finite window; time-shifted copies measure that
        chance = np.mean([linked(np.roll(x, int(shift * SR))) for shift in (8, 16, 24)], axis=0)
        f, px = welch(k * x, SR, nperseg=16384)
        excess = max(linked(x).sum() - chance.sum(), 0)
        leftover = db(excess / px[(f >= 20) & (f < 10000)].sum())

        mid = len(x) // 2
        part = slice(max(mid - 10 * SR, 0), mid + 10 * SR)
        r = correlate(y[part], x[part], "full", method="fft")
        zero = len(x[part]) - 1
        lag = int(np.argmax(np.abs(r[zero - 2000:zero + 2001]))) - 2000
        fitted.append(max(k, 0))
        stats["fitted_gain_db"].append(round(float(20 * np.log10(max(k, 1e-6))), 2))
        stats["leftover_db"].append(round(float(max(leftover, -60)), 1))
        stats["lag_samples"].append(lag)

    reasons = []
    worst = max(stats["leftover_db"])
    if worst > PASS_LEFTOVER_DB:
        reasons.append(f"after taking it out, some of it is still there, only {-worst:.0f} dB down "
                       "(for example reverb or echo that the separate file does not carry, or an effect that "
                       "sounds different each time it plays)")
    if any(abs(g - expected) > PASS_GAIN_ERROR_DB for g in stats["fitted_gain_db"]):
        reasons.append("its measured level in the mix does not match its faders, so it cannot be isolated reliably")
    if any(abs(lag) > 1 for lag in stats["lag_samples"]):
        reasons.append("its file does not line up in time with the mix")
    stats["passed"] = not reasons
    stats["reason"] = "; ".join(reasons)
    return fitted, stats


def region_mask(frames, start, end):
    """1 inside [start, end) seconds with 20 ms fades, 0 outside."""
    t = np.arange(frames, dtype=np.float32) / SR
    fade = 0.02
    return np.clip((t - start) / fade + 0.5, 0, 1) * np.clip((end - t) / fade + 0.5, 0, 1)


# ---------------------------------------------------------------- phase

def phase_data(path, names):
    data = json.loads(Path(path).read_text())
    missing = [k for k in ("pairs", "flagged", "mix", "not_covered") if k not in data]
    if missing:
        raise SystemExit(f"{path}: not a phase.py result, missing {missing}")
    worst = {}
    for p in data["pairs"]:
        if (p["rel_to_all_db"] < PHASE_AUDIBLE_DB or abs(p["level_diff_db"]) > PHASE_LEVEL_DIFF_DB
                or p["windows"] < data["settings"]["min_windows"]):
            continue
        key = (p["a"], p["b"])
        if key not in worst or p["sum_change_db"] < worst[key]["sum_change_db"]:
            worst[key] = p
    for p in data["flagged"]:
        worst[(p["a"], p["b"])] = p
    keep = lambda p: {k: p[k] for k in ("a", "b", "section", "start_s", "end_s", "band", "where",
                                        "sum_change_db", "rel_to_all_db", "flagged")}
    unknown = {n for key in worst for n in key} - set(names)
    if unknown:
        raise SystemExit(f"{path}: unknown track names {sorted(unknown)}; was phase.py run on other stems?")
    return {"pairs": sorted((keep(p) for p in worst.values()), key=lambda p: p["sum_change_db"]),
            "flagged": [keep(p) for p in data["flagged"]],
            "flag_at_db": data["settings"]["flag_loss_db"],
            "mono": [{"section": s["section"], "overall": s["mono_change_db"],
                      "low": min(b["mono_change_db"] for n, b in s["bands"].items() if n in ("20-60", "60-120")),
                      "worst": min(s["bands"].items(), key=lambda kv: kv[1]["mono_change_db"])[0],
                      "worst_db": min(b["mono_change_db"] for b in s["bands"].values())}
                     for s in data["mix"]["sections"]],
            "not_covered": data["not_covered"]}


# ---------------------------------------------------------------- build

def lufs(mix_path, start, end):
    run = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(mix_path), "-af",
                          f"atrim={start}:{end},ebur128=framelog=quiet", "-f", "null", "-"],
                         capture_output=True, text=True)
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", run.stderr)
    return float(found[-1]) if found else None


def third_octaves(x):
    f, p = welch(x.mean(axis=1), SR, nperseg=16384)
    step = f[1] - f[0]
    return [round(float(db((p[(f >= c / 2 ** (1 / 6)) & (f < c * 2 ** (1 / 6))].sum()) * step)), 1)
            for c in THIRD_OCTAVES]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--round", type=int, default=0)
    parser.add_argument("--phase", type=Path)
    parser.add_argument("--mix", type=Path, help="default: <folder>/round-N.wav")
    parser.add_argument("--check", action="store_true", help="validate the content file and stop")
    args = parser.parse_args()

    content_path = args.folder / f"review-{args.round}.json"
    mix_path = args.mix or args.folder / f"round-{args.round}.wav"
    stem_dir = args.folder / (f"stems-{args.round}" if args.round else "stems")
    stem_paths = {p.stem: p for p in sorted(stem_dir.glob("*.wav"))}
    for path in (content_path, mix_path):
        if not path.is_file():
            raise SystemExit(f"not found: {path}")
    if not stem_paths:
        raise SystemExit(f"no stems in {stem_dir}")
    try:
        content = json.loads(content_path.read_text())
    except json.JSONDecodeError as error:
        raise SystemExit(f"{content_path}: not valid JSON, line {error.lineno}: {error.msg}")
    errors = validate(content, set(stem_paths))
    if errors:
        raise SystemExit(f"{content_path}:\n  " + "\n  ".join(errors))
    if args.check:
        print("content file OK")
        return

    bar_s = 60 / content["tempo"] * content["beats_per_bar"]
    at = lambda bar: (bar - 1) * bar_s
    duration = at(content["end_bar"] + 1)
    frames = int(round(duration * SR))
    out = args.folder / f"review-{args.round}"
    audio = out / "audio"
    audio.mkdir(parents=True, exist_ok=True)

    print("reading audio", flush=True)
    mix = load(mix_path, frames)
    stems = {name: load(path, frames) for name, path in stem_paths.items()}
    gains = {n: content["output_gain_db"] + content.get("gains_db", {}).get(n, 0) for n in stems}
    phase = phase_data(args.phase, stems) if args.phase else None

    buses = content.get("buses", {})
    group_files = set(buses)
    for p in content.get("previews", []):
        if p.get("source") and not (args.folder / p["source"]).is_file():
            raise SystemExit(f'{content_path}: preview source not found: {args.folder / p["source"]}')
    bounced = {}  # group bounces already carry their effects, group fader and Stereo Out
    for p in content.get("pair_audio", []):
        if not (args.folder / p["file"]).is_file():
            raise SystemExit(f'{content_path}: pair_audio file not found: {args.folder / p["file"]}')
        bounced[frozenset((p["a"], p["b"]))] = load(args.folder / p["file"], frames)
    peak = max([np.abs(s).max() * lin(gains[n]) for n, s in stems.items()]
               + [np.abs(x).max() for x in bounced.values()])
    boost = round(float(min(MAX_BOOST_DB, -1 - 20 * np.log10(peak + 1e-9))), 1)

    print("encoding mix and stems", flush=True)
    encode(mix, audio / "mix.m4a", 192)
    tracks, block = [], SR // 2
    for name, s in stems.items():
        level = s * np.float32(lin(gains[name]))
        env = [float(db(np.mean(level[i:i + block] ** 2))) for i in range(0, frames, block)]
        if max(env) < -70:
            continue
        file = f"stem-{slug(name)}.m4a"
        encode(level * np.float32(lin(boost)), audio / file, 128)
        first = next(i for i, v in enumerate(env) if v > -60)
        tracks.append({"name": name, "label": content.get("labels", {}).get(name, name), "file": file,
                       "env": [round(max(v, -70)) for v in env], "first": first,
                       "group": name in group_files})
    tracks.sort(key=lambda t: (t["first"], t["name"].lower()))

    previews, left_out = [], []
    for p in content.get("previews", []):
        print(f'checking preview "{p["id"]}"', flush=True)
        a, b = p["bars"] or [1, content["end_bar"] + 1]
        sl = slice(int(at(a) * SR), int(at(b) * SR))
        new, checks, failed = mix.copy(), [], []
        source = load(args.folder / p["source"], frames) if p.get("source") else None
        for change in p["changes"]:
            name = change["track"]
            fitted, stats = validate_path(mix, stems, gains, buses, name, sl, source)
            checks.append({"track": name, **stats})
            if not stats["passed"]:
                failed.append(f'{content.get("labels", {}).get(name, name)}: {stats["reason"]}')
                continue
            keep = 0.0 if change.get("remove") else lin(change["gain_db"])
            part = stems[name] if source is None else source
            delta = part * np.array(fitted, np.float32) * np.float32(1 - keep)
            new -= delta * region_mask(frames, at(a), at(b))[:, None]
        entry = {"id": p["id"], "label": p["label"], "bars": p["bars"], "checks": checks,
                 "source": p.get("source", "")}
        if failed:
            left_out.append({**entry, "why": "; ".join(failed)})
        else:
            encode(new, audio / f'preview-{slug(p["id"])}.m4a', 192)
            previews.append({**entry, "file": f'preview-{slug(p["id"])}.m4a'})

    pairs = []
    for i, p in enumerate(phase["flagged"] if phase else []):
        pair = bounced.get(frozenset((p["a"], p["b"])))
        with_effects = pair is not None
        if pair is None:  # the two separate files at their fader levels, without group effects
            pair = stems[p["a"]] * np.float32(lin(gains[p["a"]])) + stems[p["b"]] * np.float32(lin(gains[p["b"]]))
        mono = np.repeat(pair.mean(axis=1, keepdims=True), 2, axis=1)
        files = {}
        for kind, x in (("stereo", pair), ("mono", mono)):
            files[kind] = f"pair-{i}-{kind}.m4a"
            encode(x * np.float32(lin(boost)), audio / files[kind], 160)
        pairs.append({"a": p["a"], "b": p["b"], "bounced": with_effects, **files})

    sections = [{**s, "start": at(s["bars"][0]), "end": at(s["bars"][1]),
                 "lufs": s["lufs"] if "lufs" in s else lufs(mix_path, at(s["bars"][0]), at(s["bars"][1]))} for s in content["sections"]]
    mono_mix = np.abs(mix).max(axis=1)
    wave = [round(float(c.max()), 4) for c in np.array_split(mono_mix, 1200)]

    charts = []
    for chart in content.get("charts", []):
        chart = dict(chart)
        if chart["type"] == "spectrum":
            a, b = chart["bars"]
            sl = slice(int(at(a) * SR), int(at(b) * SR))
            chart["freqs"] = THIRD_OCTAVES
            chart["series"] = [{"track": n, "label": content.get("labels", {}).get(n, n),
                                "db": third_octaves(stems[n][sl] * np.float32(lin(gains[n])))}
                               for n in chart["tracks"]]
        charts.append(chart)

    def render(item):
        return {**item, "html": markdown(item["md"])} if "md" in item else item

    data = {**{k: content[k] for k in ("song", "end_bar")},
            "round": args.round, "subtitle": content.get("subtitle", ""), "feeling": content.get("feeling", ""),
            "status": content.get("status", ""), "sections_note": content.get("sections_note", ""),
            "bar_s": bar_s, "duration": duration, "boost_db": boost, "wave": wave, "tracks": tracks,
            "sections": sections, "charts": charts, "previews": previews, "previews_left_out": left_out,
            "phase": phase, "pairs": pairs,
            "phase_notes": [render(n) for n in content.get("phase_notes", [])],
            "people": [{**p, "notes": [render(n) for n in p["notes"]]} for p in content["people"]],
            "plan": content["plan"], "plan_notes": markdown(content.get("plan_notes_md", "")),
            "questions": content.get("questions", []), "path": content.get("path"), "phase_groups": markdown(content.get("phase_groups_md", "")),
            "ideas": markdown(content.get("ideas_md", ""))}
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    used = {"mix.m4a"} | {t["file"] for t in tracks} | {p["file"] for p in previews} \
        | {p[k] for p in pairs for k in ("stereo", "mono")}
    for old in audio.glob("*.m4a"):
        if old.name not in used:
            old.unlink()

    from pages import record_levels, with_theme  # here, because pages imports this file
    data["env"] = record_levels(mix_path)
    template = with_theme(TEMPLATE.read_text())

    def page(extra):
        blob = json.dumps({**data, **extra}, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
        return template.replace("__TITLE__", html.escape(content["song"])).replace("__DATA__", blob)

    name = f'{re.sub(r"[/:]+", "-", content["song"])} - review-{args.round}'
    archive = write_zip(args.folder / f"{name}.zip", name, page({"shared": True}), [audio / f for f in sorted(used)])
    export = {"name": archive.name, "mb": round(archive.stat().st_size / 1e6)} if archive else None
    (out / "index.html").write_text(page({"export": export}))
    (out / "preview-checks.json").write_text(json.dumps(previews + left_out, indent=1))
    for p in previews + left_out:
        for c in p["checks"]:
            print(f'  {p["id"]}: {"PASS" if c["passed"] else "LEFT OUT"} {c["track"]} '
                  + json.dumps({k: v for k, v in c.items() if k not in ("track", "passed")}))
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"wrote {out / 'index.html'}  ({size / 1e6:.0f} MB with audio)")
    if archive:
        print(f"wrote {archive}  ({export['mb']} MB, to share; typed answers are not in it)")


if __name__ == "__main__":
    main()
