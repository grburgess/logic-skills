#!/usr/bin/env python3
"""Copy the approved final file to the masters folder, never overwriting.

deliver_master.py <final.wav> --song SONG [--dest DIR]

Writes <song>_master.wav, or <song>_master_v2.wav, v3 and so on if the name is taken.
"""
import argparse
import itertools
import shutil
from pathlib import Path

DEST = str(Path.home() / "Documents/production/personal/master")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file")
    parser.add_argument("--song", required=True)
    parser.add_argument("--dest", default=DEST)
    args = parser.parse_args()
    if any(bad in args.song for bad in ("/", "\\", ":", "..")) or args.song.startswith("."):
        raise SystemExit(f'song name {args.song!r} may not contain "/", "\\", ":" or "..", or start with "."')
    source, dest = Path(args.file), Path(args.dest).resolve()
    if not source.is_file():
        raise SystemExit(f"final file not found: {source}")
    if not dest.is_dir():
        raise SystemExit(f"destination folder not found: {dest}")

    for n in itertools.count(1):
        target = dest / f"{args.song}_master{'' if n == 1 else f'_v{n}'}.wav"
        try:
            out = target.open("xb")  # fails if the name exists, so nothing is ever replaced
        except FileExistsError:
            continue
        try:
            with out, source.open("rb") as handle:
                shutil.copyfileobj(handle, out)
        except BaseException:
            target.unlink()
            raise
        print(f"delivered: {target}")
        return


if __name__ == "__main__":
    main()
