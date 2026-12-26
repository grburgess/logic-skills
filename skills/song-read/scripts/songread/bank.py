"""The song bank: one folder per song with truth.json, corrections.jsonl, words.jsonl and out/ (cached reads).
Truth comes from the user's own project files (`bank seed`, from the list in <bank>/seed.json), or, for a song a
caller meets first (`correct` / `word` with --audio), from song-read's own read with every fact marked unconfirmed
until the user's corrections confirm it. The bank lives outside the repo (folders.SONG_BANK, or $SONG_READ_BANK for
tests): song names, paths and the user's words never go in the repo."""
import hashlib
import importlib.util
import json
import os
import re
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
REFS = Path(__file__).resolve().parents[2] / "references"
SCHEMA = REFS / "truth.schema.json"
SEED_TEMPLATE = REFS / "seed.template.json"
CUTOFF = "2026-12-25"          # truth comes only from project files written before this day
UNCONFIRMED = "(unconfirmed)"  # ends the source of a fact taken from song-read's own read
NO_GRID_BAR = 2.0              # s: "within one bar" for a song without a tempo
FIELDS = ("sections", "tempo", "downbeat")


def _folders():
    spec = importlib.util.spec_from_file_location("logic_folders", REPO / "skills" / "logic-mix" / "scripts" / "folders.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def bank_path():
    """$SONG_READ_BANK or folders.SONG_BANK; never a place inside the repo."""
    path = Path(os.environ.get("SONG_READ_BANK") or _folders().SONG_BANK).expanduser().resolve()
    if path == REPO or REPO in path.parents:
        raise SystemExit(f"the song bank {path} is inside the repo; song facts stay local")
    return path


def validate(truth):
    import jsonschema
    jsonschema.validate(truth, json.loads(SCHEMA.read_text()))
    return truth


def load_truth(song_id, bank=None):
    """truth.json of one song, validated, with corrections.jsonl applied on top."""
    folder = (bank or bank_path()) / song_id
    truth = validate(json.loads((folder / "truth.json").read_text()))
    log = folder / "corrections.jsonl"
    if log.exists():
        for line in log.read_text().splitlines():
            if line.strip():
                apply_correction(truth, json.loads(line))
    return truth


def song_ids(bank=None):
    bank = bank or bank_path()
    return sorted(p.parent.name for p in bank.glob("*/truth.json"))


def _number(text, flag, allow_null=True):
    """--was / --now as a number (or null when allowed); anything else is refused."""
    try:
        v = json.loads(text)
    except (TypeError, ValueError):
        v = text
    if (v is None and allow_null) or (isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")):
        return v
    raise SystemExit(f"{flag} must be a number{' or null' if allow_null else ''}, not {text!r}")


def confirmed(fact):
    """True for a fact the user's own files or words gave; False for song-read's own read (or no fact)."""
    return fact is not None and not fact["source"]["file"].endswith(UNCONFIRMED)


def one_bar(truth):
    """One bar in s at the truth's tempo (4 beats), or NO_GRID_BAR without one."""
    bpm = truth["tempo"]["bpm"]
    return 4 * 60.0 / bpm if bpm else NO_GRID_BAR


def apply_correction(truth, c):
    """Apply one correction to truth in place and say what it did. tempo / downbeat: now is the bpm / bar 1's time.
    sections: was is the boundary song-read (or the truth) gave, now where the user puts it. The truth boundary
    nearest was, within one bar, moves to now; with none that near, now is added. was null adds now; now null removes
    the boundary nearest was. A corrected fact's source is the correction: the skill (by), the date and the user's
    words (note)."""
    src = dict(file="corrections.jsonl", key=c["by"])
    if c["field"] == "tempo":
        truth["tempo"].update(bpm=float(c["now"]), steady_beat=True, source=src, date=c["date"], note=c["note"])
        return f"tempo {float(c['now']):g} BPM"
    if c["field"] == "downbeat":
        truth["first_downbeat_s"] = dict(value=float(c["now"]), source=src, date=c["date"], note=c["note"])
        return f"bar 1 at {float(c['now']):g} s"
    secs, near = truth["sections"], None
    if c["was"] is not None:   # the first section starts the song: it is not a boundary to move
        close = [s for s in secs if s["start_s"] > 0.01 and abs(s["start_s"] - c["was"]) <= one_bar(truth) + 1e-9]
        near = min(close, key=lambda s: abs(s["start_s"] - c["was"]), default=None)
    fact = dict(musical=True, source=src, date=c["date"], note=c["note"])
    if c["now"] is None:
        if near is None:
            return None
        secs.remove(near)
        return f"removed the boundary at {near['start_s']:g} s"
    if near is not None:
        effect = f"moved the boundary at {near['start_s']:g} s to {float(c['now']):g} s"
        near.update(fact, start_s=float(c["now"]))
    else:
        effect = f"added a boundary at {float(c['now']):g} s" + (
            f" (no boundary within one bar of {c['was']:g} s to move)" if c["was"] is not None else "")
        secs.append(dict(fact, name="corrected", start_s=float(c["now"])))
    secs.sort(key=lambda s: s["start_s"])
    return effect


def correct(song_id, field, was, now, by, note, bank=None, audio=None):
    """Append one correction to <bank>/<id>/corrections.jsonl and return it with its effect on the truth. A song not
    yet in the bank needs audio (see add_song)."""
    if field not in FIELDS:
        raise SystemExit(f"--field is one of {', '.join(FIELDS)}")
    line = dict(date=date.today().isoformat(), field=field, was=_number(was, "--was"),
                now=_number(now, "--now", allow_null=field == "sections"), by=by, note=note)
    if line["was"] is None and line["now"] is None:
        raise SystemExit("--was and --now cannot both be null")
    bank = bank or bank_path()
    folder = add_song(song_id, audio, bank)
    effect = apply_correction(load_truth(song_id, bank), line)
    if effect is None:
        raise SystemExit(f"no boundary within one bar of {line['was']:g} s in {song_id}: nothing to remove, nothing written")
    with (folder / "corrections.jsonl").open("a") as f:
        f.write(json.dumps(line) + "\n")
    return dict(line, effect=effect)


def check_id(song_id):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", song_id):
        raise SystemExit(f"song id {song_id!r}: letters, digits, '_', '-' and '.' only")
    return song_id


def truth_from_read(song_id, doc):
    """truth.json from song-read's own read: every fact's source is "song-read <version> (unconfirmed)"."""
    src, today, g = f"song-read {doc['version']} {UNCONFIRMED}", date.today().isoformat(), doc["grid"]
    first = None if g["bar1_s"] is None else dict(value=g["bar1_s"], source=dict(file=src, key="grid.bar1_s"), date=today)
    return dict(id=song_id, stems=None, held_out=False,
                audio=dict(path=doc["input"]["path"], sha256=doc["input"]["sha256"],
                           note=f"added {today} by a correction or word with --audio"),
                tempo=dict(bpm=g["bpm"], steady_beat=bool(g["steady_beat"]), decision=None, date=today,
                           source=dict(file=src, key="grid.bpm")),
                first_downbeat_s=first,
                sections=[dict(name=s["role"], start_s=s["start_s"], musical=True, date=today, note="",
                               source=dict(file=src, key=f"sections[{i}].start_s")) for i, s in enumerate(doc["sections"])])


def add_song(song_id, audio=None, bank=None):
    """The song's bank folder. A song not yet in the bank needs its audio: the folder gets truth.json with a pointer to
    the audio (path, sha256) and song-read's own read, each fact unconfirmed until a correction confirms it; the read
    goes to out/. A song already in the bank refuses audio other than its own (corrections are times in that file)."""
    bank = bank or bank_path()
    folder = bank / check_id(song_id)
    if (folder / "truth.json").exists():
        known = json.loads((folder / "truth.json").read_text())["audio"]
        if audio and _sha256(Path(audio).expanduser()) != known["sha256"]:
            raise SystemExit(f"{song_id} in the bank is {known['path']}, not {audio}: its corrections are times in "
                             f"that file; use a new id for this audio")
        return folder
    if not audio:
        raise SystemExit(f"no truth for {song_id} in {bank}: give --audio <wav> to add the song")
    wav = Path(audio).expanduser().resolve()
    if not wav.exists():
        raise SystemExit(f"{wav} is missing")
    from .song import analyze, write
    doc = analyze(wav)
    write(doc, folder / "out")
    truth = validate(truth_from_read(song_id, doc))
    (folder / "truth.json").write_text(json.dumps(truth, indent=2) + "\n")
    return folder


# ---- seed ---------------------------------------------------------------------------------------------------

def seed_list(bank):
    """<bank>/seed.json: the film projects truth is built from (see references/seed.template.json). Written once from
    the template, which lists no songs: the user's song names and paths stay in the bank."""
    path = bank / "seed.json"
    if not path.exists():
        bank.mkdir(parents=True, exist_ok=True)
        path.write_text(SEED_TEMPLATE.read_text())
        raise SystemExit(f"wrote {path} from the template: list the songs in it, then run `bank seed` again")
    return json.loads(path.read_text())


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _stamp(project, rel):
    """(file's mtime date, relative path); refuses a file written on or after the cutoff day."""
    mtime = datetime.fromtimestamp((project / rel).stat().st_mtime).date().isoformat()
    if mtime >= CUTOFF:
        raise SystemExit(f"{project / rel} was written {mtime}, not before {CUTOFF}: not usable as truth")
    return mtime


def _line_of(path, needle):
    for i, line in enumerate(Path(path).read_text().splitlines(), 1):
        if needle in line:
            return i
    raise SystemExit(f"{path}: no line with {needle!r}")


def build_truth(song_id, spec, videos):
    """truth.json for one seed.json entry: spec = {project, audio, held_out, stems, part, section_key, breakdown_line}."""
    project = Path(videos).expanduser() / spec["project"]
    audio_rel, part = spec["audio"], spec.get("part")
    if part:
        ajson_rel, sec_key = f"data/{part}/audio.json", part
    else:
        ajson_rel, sec_key = "data/audio.json", None
    audio = json.loads((project / ajson_rel).read_text())
    ajson_date = _stamp(project, ajson_rel)
    wav = project / audio_rel
    if not wav.exists():
        raise SystemExit(f"{wav} is missing")
    common = project / "analysis" / "common.py"
    audio_note = (f"{audio_rel}: the file the project's analysis reads (analysis/common.py line "
                  f"{_line_of(common, 'AUDIO =')}); the times below were measured on it")

    steady = "bpm" in audio
    bpm = float(audio["bpm"]) if steady else None
    tempo = dict(bpm=bpm, steady_beat=steady, decision=None, date=ajson_date,
                 source=dict(file=ajson_rel, key="bpm") if steady else dict(file=ajson_rel, key="(no bpm key: sections and duration only)"))
    first = None
    if steady:
        first = dict(value=float(audio["bar0"]), source=dict(file=ajson_rel, key="bar0"), date=ajson_date)

    if part:
        sec_rel = "analysis/sections.json"
        sdate = _stamp(project, sec_rel)
        human = json.loads((project / sec_rel).read_text())[sec_key]
        if "tempo_mult" in human and human["tempo_mult"] != 1.0:
            kind = {2.0: "x2", 0.5: "x0.5"}[human["tempo_mult"]]
            tempo["decision"] = dict(kind=kind, text=human["note"], source=dict(file=sec_rel, key=f"{sec_key}.tempo_mult"))
        elif "bpm_range" in human:
            tempo["decision"] = dict(kind="range", text=human["note"], range=[float(x) for x in human["bpm_range"]],
                                     source=dict(file=sec_rel, key=f"{sec_key}.bpm_range"))

    key = spec.get("section_key") or "start"
    sections = []
    notes = {}
    if spec.get("breakdown_line"):   # a comment on that line of analyze.py says why the breakdown edges are where they are
        an = project / "analysis" / "analyze.py"
        adate = _stamp(project, "analysis/analyze.py")
        bd, ln = audio["breakdown"], _line_of(an, spec["breakdown_line"])
        text = an.read_text().splitlines()[ln - 1].split("#", 1)[1].strip()
        for t in (bd["start"], bd["build_end"]):
            notes[round(float(t), 3)] = f"analysis/analyze.py line {ln} (written {adate}): {text}"
    for i, s in enumerate(audio["sections"]):
        t = float(s[key])
        note = next((n for k, n in notes.items() if abs(k - t) < 0.06), "")
        sections.append(dict(name=s["name"], start_s=t, musical=True, source=dict(file=ajson_rel, key=f"sections[{i}].{key}"),
                             date=ajson_date, note=note))
    return dict(id=song_id, project=str(project),
                stems=str(project / spec["stems"]) if spec.get("stems") else None,
                audio=dict(path=str(wav), sha256=_sha256(wav), note=audio_note),
                tempo=tempo, first_downbeat_s=first, sections=sections, held_out=bool(spec.get("held_out")))


def seed(ids=None, force=False, videos=None, bank=None):
    """Write truth.json for each song listed in <bank>/seed.json; refuses to overwrite one unless force. Returns the
    lines printed."""
    bank = bank or bank_path()
    listed = seed_list(bank)
    songs = listed["songs"]
    ids = list(ids or songs)
    if not ids:
        raise SystemExit(f"{bank / 'seed.json'} lists no songs")
    missing = [i for i in ids if i not in songs]
    if missing:
        raise SystemExit(f"{', '.join(missing)}: not in {bank / 'seed.json'}")
    videos = videos or listed["videos"]
    taken = [bank / i / "truth.json" for i in ids if (bank / i / "truth.json").exists()]
    if taken and not force:
        raise SystemExit(f"{taken[0]} exists ({len(taken)} in all); use --force to overwrite")
    out = []
    for song_id in ids:
        target = bank / song_id / "truth.json"
        truth = validate(build_truth(song_id, songs[song_id], videos))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(truth, indent=2) + "\n")
        t = truth["tempo"]
        line = (f"wrote {target}: bpm {t['bpm']}  steady {t['steady_beat']}  decision {(t['decision'] or {}).get('kind')}  "
                f"sections {len(truth['sections'])}  held_out {truth['held_out']}")
        print(line)
        out.append(line)
    return out
