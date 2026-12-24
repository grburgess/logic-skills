#!/usr/bin/env python3
"""List the leftovers of a mix or master, and move approved ones to the Trash. See references/cleanup.md.

  cleanup.py <working folder> ... --delivered <WAV> (--final <WAV> | --final-seconds S)
             [--finished] [--keep PATH] [--also PATH] [--save list.json]
  cleanup.py --throwaway <test master folder> [--save list.json]
  cleanup.py --apply --list list.json

Without --apply it only lists (and writes --save). A working folder is one that holds a copy-record.json.
--finished: the user has approved the final version and the song will not be sent back. Without it no
file is offered. --keep holds back a listed file; --also offers a file listed as not recognised.
--apply moves exactly the files of the list into a new folder in the Trash, never deletes, and refuses
the whole run if anything changed since the list was made. The user empties the Trash.
--throwaway: a test has no delivered WAV. The whole folder, its test project too, is offered only if it is
"throwaway - ..." in ~/logic-work/throwaway (or "throwaway - master vN" anywhere) and its copy-record.json names the
project of that name inside it.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from folders import THROWAWAY, WORK

PRODUCTION = Path.home() / "Documents/production"
TRASH = Path.home() / ".Trash"
DELIVERY = ("personal/mix", "personal/master", "other/mix", "other/master")
AUDIO = {".wav", ".aif", ".aiff", ".caf", ".mp3", ".m4a"}
TEXT = {".md", ".json", ".txt", ".csv"}
TEMPLATE_PARTS = ("Project Templates", "template backups")
FOLDERS = [(r"stems(-\w+)?", "exported stems"), (r"groups-\w+", "group bounces"), (r"sketch-\w+", "sketches"),
           (r"review-\d+", "review page"), (r"blind-.+", "blind comparison copies"),
           (r"listen.*", "listening excerpts"), (r".*preview.*", "preview renders")]
LENGTH_TOLERANCE = 0.05  # seconds


def size_of(path):
    if path.is_symlink() or not path.is_dir():
        return path.lstat().st_size
    return sum(size_of(child) for child in path.iterdir())


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def seconds(path):
    done = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                           "stream=codec_type:format=duration", "-of", "json", str(path)],
                          capture_output=True, text=True)
    info = json.loads(done.stdout or "{}")
    if done.returncode or not info.get("streams"):
        raise SystemExit(f"cannot read {path}; nothing offered or moved")
    return float(info["format"]["duration"])


def check_delivery(delivered, expected, production):
    """The delivered WAV must be there, readable and as long as the final version."""
    real = Path(delivered).resolve()
    if real.parent not in [(production / d).resolve() for d in DELIVERY]:
        raise SystemExit(f"the delivered WAV is not in a delivery folder under {production}: {real}")
    if not real.is_file():
        raise SystemExit(f"no delivered WAV at {real}; nothing offered or moved")
    length = seconds(real)
    if abs(length - expected) > LENGTH_TOLERANCE:
        raise SystemExit(f"the delivered WAV is {length:.2f} s, the final version {expected:.2f} s; "
                         "nothing offered or moved")
    return real


def working_folder(name, production):
    folder = Path(name).resolve()
    record = folder / "copy-record.json"
    if folder.suffix == ".logicx" or production.resolve() in (folder, *folder.parents) \
            or any(part in folder.parts for part in TEMPLATE_PARTS):
        raise SystemExit(f"never a working folder: {folder}")
    if record.is_symlink() or not record.is_file():
        raise SystemExit(f"no copy-record.json in {folder}: not a working folder of these skills")
    return folder


def made_folder(parts):
    for part in parts[:-1]:
        for pattern, what in FOLDERS:
            if re.fullmatch(pattern, part):
                return what
    return None


def classify(path, folder, delivered, final, production):
    """(remove?, reason). Anything not positively known to be a leftover is kept."""
    parts, name, suffix = path.relative_to(folder).parts, path.name, path.suffix.lower()
    if path.is_symlink():
        return False, "a link: never followed or moved"
    real = path.resolve()
    if folder not in real.parents or production.resolve() in real.parents:
        return False, "lies outside the working folder"
    if any(p.endswith(".logicx") for p in parts):
        return False, "Logic project: never moved"
    if any(p in parts for p in TEMPLATE_PARTS):
        return False, "template"
    if name == ".DS_Store":
        return False, "macOS folder file"
    if suffix == ".err" and path.stat().st_size == 0:
        return True, "empty error file"
    if suffix in TEXT:
        return False, "record, notes or settings"
    if suffix in AUDIO:
        if final and real == final:
            return False, "the picked final version: keep for recall"
        if path.stat().st_size == delivered.stat().st_size and digest(path) == digest(delivered):
            return False, "identical to the delivered file: keep for recall"
        if re.fullmatch(r"round-0\.wav|stage0\.wav", name):
            return False, "the untouched starting bounce: keep for recall"
    what = made_folder(parts)
    if what and (suffix in AUDIO or (what == "review page" and suffix == ".html")):
        return True, what
    if len(parts) == 1 and re.fullmatch(r"round-\d+b?\.wav", name):
        return True, "round bounce"
    if len(parts) == 1 and re.fullmatch(r".+ - review-\d+\.zip", name):
        return True, "review page zip"
    if parts[0] == "bounces" and len(parts) == 2 and suffix == ".wav":
        return True, "final attempt, not delivered" if name.startswith("final") else "stage or trial bounce"
    if parts[0] == "final" and len(parts) == 2 and suffix == ".wav":
        return True, "final attempt, not delivered"
    return False, "not recognised, your call"


def files_in(folder):
    for root, dirs, names in os.walk(folder):  # links to folders are listed, never entered
        for name in [d for d in dirs if d.endswith(".logicx") or (Path(root) / d).is_symlink()]:
            dirs.remove(name)
            yield Path(root) / name
        for name in names:
            yield Path(root) / name


def projects(folders):
    """Logic projects of the same song: shown with sizes, never moved."""
    found = set()
    for folder in folders:
        try:
            record = json.loads((folder / "copy-record.json").read_text())
            original, copy = Path(record["original"]), Path(record["copy"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not any(part in original.parts for part in TEMPLATE_PARTS) and original.parent.is_dir():
            found.update(p for p in original.parent.glob("*.logicx") if p.name.startswith(original.stem))
        if copy.name.startswith(f"{copy.parent.name} - "):  # the song's own project folder
            found.update(copy.parent.glob("*.logicx"))
    return sorted((str(p), size_of(p)) for p in found)


def build(request, production):
    """The list for a request (folders, delivered, final, final_seconds, finished, keep, also)."""
    folders = [working_folder(f, production) for f in request["folders"]]
    final = Path(request["final"]).resolve() if request["final"] else None
    if final is None and request["final_seconds"] is None:
        raise SystemExit("give --final or --final-seconds: the delivered WAV is checked against it")
    expected = seconds(final) if final else request["final_seconds"]
    delivered = check_delivery(request["delivered"], expected, production)
    keep = {str(Path(p).resolve()) for p in request["keep"]}
    also = {str(Path(p).resolve()) for p in request["also"]}
    entries = []
    for folder in folders:
        for path in sorted(files_in(folder)):
            remove, reason = classify(path, folder, delivered, final, production)
            where = str(path)
            if where in also and reason == "not recognised, your call":
                remove, reason = True, "the user's call"
                also.discard(where)
            if remove and where in keep:
                remove, reason = False, "kept at the user's word"
            if remove and not request["finished"]:
                remove, reason = False, f"song still being worked on ({reason})"
            stat = path.lstat()
            entries.append({"path": where, "folder": str(folder), "size": size_of(path), "mtime_ns": stat.st_mtime_ns,
                            "remove": remove, "reason": reason})
    if also:
        raise SystemExit(f"--also only takes files listed as not recognised: {sorted(also)}")
    return {"request": request, "entries": entries, "projects": projects(folders)}


def mb(size):
    return f"{size / 1e6:,.1f} MB"


def throwaway_folder(name, production):
    """A test master: the folder is named for the song "throwaway" and its record says the same."""
    if Path(name).is_symlink():
        raise SystemExit(f"a link, not a folder: {name}")
    folder = working_folder(name, production)
    in_place = folder.parent == (WORK / THROWAWAY).resolve() and folder.name.startswith(f"{THROWAWAY} - ")
    if not in_place and not re.fullmatch(r"throwaway - master v\d+", folder.name):
        raise SystemExit(f"not a throwaway test master: {folder.name!r}; nothing offered or moved")
    project = folder / f"{folder.name}.logicx"
    try:
        record = json.loads((folder / "copy-record.json").read_text())
        copy, original = Path(record["copy"]).resolve(), Path(record["original"]).resolve()
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit(f"cannot read the copy record in {folder}; nothing offered or moved")
    if copy != project or project.is_symlink() or not project.is_dir() or folder in (original, *original.parents):
        raise SystemExit(f"the copy record does not say {project.name} is a copy made here; nothing offered or moved")
    others = [str(p) for p in files_in(folder) if p.suffix == ".logicx" and p != project]
    if others:
        raise SystemExit(f"other Logic projects in the folder, not only a test: {others}; nothing offered or moved")
    return folder


def build_throwaway(name, production):
    folder = throwaway_folder(name, production)
    entries = []
    for root, dirs, names in os.walk(folder):  # everything, the project too; links are not entered
        for item in dirs + names:
            path = Path(root) / item
            stat = path.lstat()
            size = 0 if path.is_dir() and not path.is_symlink() else stat.st_size
            entries.append({"path": str(path), "size": size, "mtime_ns": stat.st_mtime_ns})
    return {"throwaway": str(folder), "entries": sorted(entries, key=lambda e: e["path"])}


def show_throwaway(listing):
    folder = Path(listing["throwaway"])
    out = [f"Remove, once approved, the whole test master folder to the Trash: {folder}", f"{mb(size_of(folder))}:"]
    out += [f"- {mb(size_of(p))}  {p.name}" for p in sorted(folder.iterdir())]
    return "\n".join(out)


def new_in_trash(trash):
    stamp = f"logic cleanup {time.strftime('%Y-%m-%d %H.%M.%S')}"
    target, number = trash / stamp, 2
    while os.path.lexists(target):  # never into, or over, something already in the Trash
        target, number = trash / f"{stamp} {number}", number + 1
    target.mkdir(parents=False)
    return target


def apply_throwaway(listing, trash, production):
    now = build_throwaway(listing["throwaway"], production)
    if now["entries"] != listing["entries"]:
        raise SystemExit("the folder changed since the list was made, nothing moved")
    folder, size = Path(now["throwaway"]), size_of(Path(now["throwaway"]))
    target = new_in_trash(trash)
    try:
        os.rename(folder, target / folder.name)  # one disk only: never copy and delete
    except OSError as error:
        raise SystemExit(f"nothing moved: {error}")
    print(f"moved {folder.name}, {mb(size)}, to {target}")
    print("Nothing is deleted: the space is free once the user empties the Trash.")


def show(listing):
    out = []
    for title, wanted in (("Remove (to the Trash, once approved)", True), ("Keep", False)):
        rows = [e for e in listing["entries"] if e["remove"] is wanted]
        out.append(f"\n## {title}: {len(rows)} files, {mb(sum(e['size'] for e in rows))}\n")
        for reason in sorted({e["reason"] for e in rows}):
            group = [e for e in rows if e["reason"] == reason]
            out.append(f"\n### {reason}: {len(group)}, {mb(sum(e['size'] for e in group))}\n")
            out += [f"- {mb(e['size'])}  {Path(e['folder']).name}/{Path(e['path']).relative_to(e['folder'])}"
                    for e in group]
    if listing["projects"]:
        out.append(f"\n## Logic projects of this song (never moved; yours to decide): "
                   f"{mb(sum(s for _, s in listing['projects']))}\n")
        out += [f"- {mb(s)}  {p}" for p, s in listing["projects"]]
    return "\n".join(out)


def apply(list_path, trash, production):
    listing = json.loads(Path(list_path).read_text())
    if "throwaway" in listing:
        apply_throwaway(listing, trash, production)
        return
    now = {e["path"]: e for e in build(listing["request"], production)["entries"]}
    chosen = [e for e in listing["entries"] if e["remove"]]
    for entry in chosen:
        current = now.get(entry["path"])
        if current is None or not current["remove"]:
            raise SystemExit(f"no longer removable, nothing moved: {entry['path']}")
        if (current["size"], current["mtime_ns"]) != (entry["size"], entry["mtime_ns"]):
            raise SystemExit(f"changed since the list was made, nothing moved: {entry['path']}")
    if not chosen:
        raise SystemExit("the list offers nothing; nothing moved")
    target = new_in_trash(trash)
    moved = []
    try:
        for entry in chosen:
            source = Path(entry["path"])
            place = target / Path(entry["folder"]).name / source.relative_to(entry["folder"])
            place.parent.mkdir(parents=True, exist_ok=True)
            if os.path.lexists(place):
                raise OSError(f"already there: {place}")
            os.rename(source, place)  # one disk only: never copy and delete
            moved.append({"from": str(source), "to": str(place)})
    except OSError as error:
        raise SystemExit(f"stopped after {len(moved)} of {len(chosen)} files: {error}. Moved ones are in {target}")
    finally:
        Path(f"{list_path}.moved.json").write_text(json.dumps(moved, indent=1))
    print(f"moved {len(moved)} files, {mb(sum(e['size'] for e in chosen))}, to {target}")
    print("Nothing is deleted: the space is free once the user empties the Trash.")


def save_list(listing, name):
    if name:
        with open(name, "x") as handle:  # an approved list is never overwritten
            json.dump(listing, handle, indent=1)
        print(f"\nlist saved: {name}")


def main(argv=None, production=PRODUCTION, trash=TRASH):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folders", nargs="*")
    parser.add_argument("--delivered")
    parser.add_argument("--throwaway", metavar="FOLDER")
    parser.add_argument("--final")
    parser.add_argument("--final-seconds", type=float)
    parser.add_argument("--finished", action="store_true")
    parser.add_argument("--keep", action="append", default=[])
    parser.add_argument("--also", action="append", default=[])
    parser.add_argument("--save")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--list")
    args = parser.parse_args(argv)
    if args.apply:
        if not args.list or args.folders:
            parser.error("--apply takes --list and nothing to list")
        apply(args.list, trash, production)
        return
    if args.throwaway:
        if args.folders or args.delivered or args.final or args.final_seconds is not None or args.finished \
                or args.keep or args.also or args.list:
            parser.error("--throwaway takes only --save")
        listing = build_throwaway(args.throwaway, production)
        print(show_throwaway(listing))
        save_list(listing, args.save)
        return
    if not args.folders or not args.delivered or args.list:
        parser.error("give working folders and --delivered (--list goes with --apply)")
    request = {key: getattr(args, key) for key in
               ("folders", "delivered", "final", "final_seconds", "finished", "keep", "also")}
    request["folders"] = [str(Path(f).resolve()) for f in args.folders]
    for key in ("delivered", "final"):
        request[key] = str(Path(request[key]).resolve()) if request[key] else None
    listing = build(request, production)
    print(show(listing))
    save_list(listing, args.save)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
