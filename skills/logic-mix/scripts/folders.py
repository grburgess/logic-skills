#!/usr/bin/env python3
"""Where Logic work goes. Every Logic skill uses these folders; nothing else is written to the Logic folder.

  folders.py mix --song SONG --version N --original PROJECT.logicx
  folders.py song --song SONG --original TEMPLATE.logicx
  folders.py throwaway --name NAME --original PROJECT.logicx
  folders.py drums --song SONG --version N

~/Music/Logic/<song>/              project copies of a song ("<song> - mix vN.logicx") and its notes file, nothing else
~/logic-work/<song>/mix vN/        bounces, stems, measurements, review pages, copy-record.json (also "master vN")
~/logic-work/<song>/drums vN/      drum ideas: exported stems and MIDI, song map, parts, listening page, MIDI for Logic
~/logic-work/throwaway/            test projects, each in its own folder
~/Documents/production/...         finished files only (test, mix, master)

~/logic-work is not in iCloud; ~/Documents is. The original project stays where it is: copies refer to its samples.
"mix" makes both folders and the record; the user then saves the copy at the printed path. "song" starts a new song
for recording from a template: "<song>.logicx", with its record in ~/logic-work/<song>/recording/. "song" and
"throwaway" copy the project itself, which must be closed in Logic. None of them overwrites anything.
"""
import argparse
import json
import subprocess
from pathlib import Path

PROJECTS = Path.home() / "Music/Logic"
WORK = Path.home() / "logic-work"
THROWAWAY = "throwaway"
SONG_BANK = Path.home() / ".claude" / "song-read" / "bank"   # song facts about the user's own music: local only, never in the repo


def safe(name):
    if any(bad in name for bad in ("/", "\\", ":", "..")) or name.startswith(".") or not name.strip():
        raise SystemExit(f'name {name!r} may not be empty, contain "/", "\\", ":" or "..", or start with "."')
    return name


def write_record(folder, original, copy):
    with (folder / "copy-record.json").open("x") as handle:
        json.dump({"original": str(original), "copy": str(copy)}, handle, indent=2)


def mix(song, version, original):
    name = f"{safe(song)} - mix v{version}"
    copy, work = PROJECTS / song / f"{name}.logicx", WORK / song / f"mix v{version}"
    for target in (copy, work):
        if target.exists():
            raise SystemExit(f"already exists, nothing made: {target}")
    copy.parent.mkdir(exist_ok=True)
    work.mkdir(parents=True)
    write_record(work, original, copy)
    print(f"save the copy as: {copy}\nmix folder: {work}")


def song_from_template(song, original):
    copy, work = PROJECTS / safe(song) / f"{song}.logicx", WORK / song / "recording"
    for target in (copy, work):
        if target.exists():
            raise SystemExit(f"already exists, nothing made: {target}")
    copy.parent.mkdir(exist_ok=True)
    work.mkdir(parents=True)
    subprocess.run(["/bin/cp", "-Rc", str(original), str(copy)], check=True)
    write_record(work, original, copy)
    print(f"new song: {copy}\nrecord: {work / 'copy-record.json'}")


def throwaway(name, original):
    name = f"{THROWAWAY} - {safe(name)}"
    folder = WORK / THROWAWAY / name
    if folder.exists():
        raise SystemExit(f"already exists, nothing made: {folder}")
    folder.mkdir(parents=True)
    copy = folder / f"{name}.logicx"
    subprocess.run(["/bin/cp", "-Rc", str(original), str(copy)], check=True)
    write_record(folder, original, copy)
    print(f"copy: {copy}\nrecord: {folder / 'copy-record.json'}")


def drums(song, version):
    work = WORK / safe(song) / f"drums v{safe(version)}"
    if work.exists():
        raise SystemExit(f"already exists, nothing made: {work}")
    (work / "stems").mkdir(parents=True)
    print(f"export the stems and MIDI to: {work / 'stems'}\ndrums folder: {work}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    m = commands.add_parser("mix")
    m.add_argument("--song", required=True)
    m.add_argument("--version", required=True, help='a number, or one with a letter such as "5c"')
    s = commands.add_parser("song")
    s.add_argument("--song", required=True)
    t = commands.add_parser("throwaway")
    t.add_argument("--name", required=True)
    for p in (m, s, t):
        p.add_argument("--original", required=True)
    d = commands.add_parser("drums")
    d.add_argument("--song", required=True)
    d.add_argument("--version", required=True)
    args = parser.parse_args(argv)
    if args.command == "drums":
        return drums(args.song, args.version)
    original = Path(args.original).resolve()
    if original.suffix != ".logicx" or not original.is_dir():
        raise SystemExit(f"not a Logic project: {original}")
    if args.command == "mix":
        mix(args.song, safe(args.version), original)
    elif args.command == "song":
        song_from_template(args.song, original)
    else:
        throwaway(args.name, original)


if __name__ == "__main__":
    main()
