#!/usr/bin/env python3
"""Copy the master template on disk, without opening it.

make_master_copy.py <mix.wav> --song SONG --version N [--dest DIR]

Makes "<song> - master vN/" in DIR (default: the Logic music folder), holding "<song> - master vN.logicx" and
logic-mix's copy-record.json (original = template, copy = the new project).
Never overwrites, and never changes the mix. The copy is made under a temporary name and renamed when complete.
First check that Logic has no project of either name open.
"""
import argparse
import json
import os
import secrets
import shutil
import subprocess
from pathlib import Path

TEMPLATE = "/Users/jburgess/Music/Audio Music Apps/Project Templates/master session.logicx"
DEST = "/Users/jburgess/Music/Logic"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mix")
    parser.add_argument("--song", required=True)
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--template", default=TEMPLATE)
    parser.add_argument("--dest", default=DEST, help="folder that gets the master folder")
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
    folder = dest / name
    # resolved, so a symlinked master folder cannot lead into the template
    if template == folder.resolve() or template in folder.resolve().parents:
        raise SystemExit(f"the destination is inside the template, nothing copied: {folder}")
    copy = folder / f"{name}.logicx"
    record = folder / "copy-record.json"
    for target in (copy, record):
        if os.path.lexists(target):
            raise SystemExit(f"already exists, nothing copied: {target}")

    folder.mkdir(exist_ok=True)
    partial = folder / f".partial-{secrets.token_hex(4)}.logicx"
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
    print(f"record: {record}")


if __name__ == "__main__":
    main()
