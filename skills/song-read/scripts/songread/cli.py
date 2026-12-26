"""song-read command line: `song-read analyze <wav> [--stems DIR] [--bpm N] [--meter M] [--first-beat S] --out DIR`,
`song-read engine <wav> [--stems DIR] [--bpm N] [--first-beat S] [--sections FILE] --out DIR`, bank, eval, correct, word, vocab fit."""
import argparse
import time


def main(argv=None):
    p = argparse.ArgumentParser(prog="song-read", description="The overall read of a song: grid, bars, onsets, strength.")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze", help="write DIR/song.json for a WAV")
    a.add_argument("wav")
    a.add_argument("--stems", help="folder with vocals.wav, drums.wav, bass.wav, other.wav (demucs names)")
    a.add_argument("--bpm", type=float, help="known tempo (e.g. from the Logic project): skips the tempo search")
    a.add_argument("--meter", type=int, default=4, help="beats per bar (default 4)")
    a.add_argument("--first-beat", type=float, help="time in s of bar 1's downbeat, if known")
    a.add_argument("--out", required=True, help="output folder")
    g = sub.add_parser("engine", help="write DIR/audio.json, spectrum.bin, wave.bin for the paper-to-film engine")
    g.add_argument("wav")
    g.add_argument("--stems", help="folder with vocals.wav, drums.wav, bass.wav, other.wav (demucs names)")
    g.add_argument("--bpm", type=float, help="known tempo: skips the tempo search")
    g.add_argument("--first-beat", type=float, help="time in s of bar 1's downbeat (the engine's bar0), if known")
    g.add_argument("--sections", help="JSON list of {name, start_bar, end_bar} (bar 0 = bar0, as SECTION_BARS; null = "
                                      "start / end) or {name, start_s}; default: song-read's sections named by role")
    g.add_argument("--out", required=True, help="output folder; existing engine files there are never overwritten")
    b = sub.add_parser("bank", help="song bank: `bank seed [--force]` builds truth from the film projects")
    b.add_argument("action", choices=["seed"])
    b.add_argument("--force", action="store_true", help="overwrite existing truth.json files")
    e = sub.add_parser("eval", help="score the bank against truth")
    e.add_argument("--songs", help="comma-separated ids")
    e.add_argument("--include-held-out", action="store_true")
    e.add_argument("--out", help="also write the table to this file")
    c = sub.add_parser("correct", help="append a correction the user gave to a song's corrections.jsonl")
    c.add_argument("id")
    c.add_argument("--field", required=True, choices=["sections", "tempo", "downbeat"])
    c.add_argument("--was", required=True, help="what song-read said (sections: the boundary in s; null to add one)")
    c.add_argument("--now", required=True, help="what the user says (sections: the boundary in s; null to remove; "
                                                "tempo: BPM; downbeat: bar 1 in s)")
    c.add_argument("--by", required=True, help="the skill that made the correction")
    c.add_argument("--note", required=True, help="the user's words")
    c.add_argument("--audio", help="the song's WAV; required when the id is not yet in the bank")
    w = sub.add_parser("word", help="record the user's word for one section of a song")
    w.add_argument("word")
    w.add_argument("--song", required=True)
    w.add_argument("--section", required=True, type=int, help="section index as in song.md")
    w.add_argument("--quote", required=True, help="the user's words")
    w.add_argument("--audio", help="the song's WAV; required when the id is not yet in the bank")
    v = sub.add_parser("vocab", help="`vocab fit` rebuilds <bank>/vocabulary.json from all recorded words")
    v.add_argument("action", choices=["fit"])
    args = p.parse_args(argv)

    if args.cmd == "bank":
        from .bank import seed
        seed(force=args.force)
        return 0
    if args.cmd == "eval":
        from .evaluate import run
        run(args.songs.split(",") if args.songs else None, args.include_held_out, args.out)
        return 0
    if args.cmd == "correct":
        from .bank import correct
        print(correct(args.id, args.field, args.was, args.now, args.by, args.note, audio=args.audio))
        return 0

    if args.cmd == "word":
        from .vocab import record
        print(record(args.song, args.word, args.section, args.quote, audio=args.audio))
        return 0
    if args.cmd == "vocab":
        from .vocab import fit
        for e in fit():
            print(e["word"], len(e["songs"]), "songs")
        return 0

    if args.cmd == "engine":
        from .engine import export, load_sections
        t0 = time.time()
        path, doc, notes = export(args.wav, args.out, args.stems, args.bpm, args.first_beat,
                                  load_sections(args.sections) if args.sections else None)
        print(f"bpm {doc['bpm']}  bar0 {doc['bar0']}  sections {' '.join(s['name'] for s in doc['sections'])}  "
              f"onsets {' '.join(f'{k} {len(v)}' for k, v in doc['onsets'].items())}  {time.time() - t0:.1f} s")
        for line in notes:
            print(line)
        print(path)
        return 0

    from .song import analyze, write
    t0 = time.time()
    doc = analyze(args.wav, args.stems, args.bpm, args.meter, args.first_beat)
    path = write(doc, args.out)
    g = doc["grid"]
    print(f"bpm {g['bpm']}  first beat {g['first_beat']}  bar 1 {g['bar1_s']}  ambiguous {g['ambiguous']}  "
          f"check {(g['check'] or {}).get('verdict')}  unknowns {len(doc['unknowns'])}  {time.time() - t0:.1f} s")
    print(path)
    return 0
