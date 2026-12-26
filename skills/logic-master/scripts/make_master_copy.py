#!/usr/bin/env python3
"""Copy the master template on disk, without opening it.

make_master_copy.py <mix.wav> --song SONG --version N

The project goes to ~/Music/Logic/<song>/<song> - master vN.logicx. The master folder, with logic-mix's
copy-record.json (original = template, copy = the new project), is ~/logic-work/<song>/master vN/.
The song "throwaway" is a test: both go to ~/logic-work/throwaway/throwaway - master vN/.
Never overwrites, and never changes the mix. The copy is made under a temporary name and renamed when complete.
First check that Logic has no project of either name open.
"""
import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "logic-mix" / "scripts"))
import folders  # noqa: E402

TEMPLATE = str(Path.home() / "Music/Audio Music Apps/Project Templates/master session.logicx")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mix")
    parser.add_argument("--song", required=True)
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--template", default=TEMPLATE)
    parser.add_argument("--dest", default=folders.PROJECTS, help="folder of all Logic projects")
    parser.add_argument("--work", default=folders.WORK, help="folder of all working files")
    args = parser.parse_args()
    if any(bad in args.song for bad in ("/", "\\", ":", "..")) or args.song.startswith("."):
        raise SystemExit(f'song name {args.song!r} may not contain "/", "\\", ":" or "..", or start with "."')

    mix, template = Path(args.mix).resolve(), Path(args.template).resolve()
    if not mix.is_file():
        raise SystemExit(f"mix not found: {mix}")
    if not template.is_dir():
        raise SystemExit(f"template not found: {template}")
    if mix.parent == template or template in mix.parent.parents:
        raise SystemExit(f"the mix folder is inside the template, nothing copied: {mix.parent}")
    dest = Path(args.dest).resolve()
    if not dest.is_dir():
        raise SystemExit(f"destination folder not found: {dest}")
    name = f"{args.song} - master v{args.version}"
    work = Path(args.work).resolve()
    if args.song == folders.THROWAWAY:
        folder = place = work / folders.THROWAWAY / name
    else:
        folder, place = work / args.song / f"master v{args.version}", dest / args.song
    # resolved, so a symlinked folder cannot lead into the template
    for target in (folder, place):
        if template == target.resolve() or template in target.resolve().parents:
            raise SystemExit(f"the destination is inside the template, nothing copied: {target}")
    copy = place / f"{name}.logicx"
    record = folder / "copy-record.json"
    for target in (copy, record):
        if os.path.lexists(target):
            raise SystemExit(f"already exists, nothing copied: {target}")

    folder.mkdir(parents=True, exist_ok=True)
    place.mkdir(parents=True, exist_ok=True)
    partial = place / f".partial-{secrets.token_hex(4)}.logicx"
    wrote_record = False
    try:
        subprocess.run(["/usr/bin/ditto", str(template), str(partial)], check=True)
        with record.open("x") as handle:
            wrote_record = True
            json.dump({"original": str(template), "copy": str(copy)}, handle, indent=2)
        partial.rename(copy)
    except BaseException as error:
        shutil.rmtree(partial, ignore_errors=True)
        if wrote_record:
            record.unlink(missing_ok=True)
        raise SystemExit(f"copy failed, the partial copy was removed: {error}")
    print(f"copy: {copy}")
    print(f"master folder, with the record: {folder}")


if __name__ == "__main__":
    main()
