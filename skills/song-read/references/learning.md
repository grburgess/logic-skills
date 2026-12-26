# How song-read improves

song-read changes only from evidence: songs whose truth the user gave, and corrections the user made. It never
changes because one read looked odd.

## Where the data lives

The song bank is `~/.claude/song-read/bank/<id>/` (`$SONG_READ_BANK` for tests): `truth.json`, `corrections.jsonl`,
`words.jsonl`, `out/` (cached reads), plus `<bank>/seed.json` (the film projects `bank seed` reads) and
`<bank>/vocabulary.json` (the learned words). It holds the user's own songs and words, so it is local and never goes
in the repo; the code refuses a bank path inside the repo. The repo has only empty templates
(`references/seed.template.json`, `references/vocabulary.json`), and a test fails if a bank song id appears in
`references/`, the code or the tests.

A song a caller meets first (a new film or mix) enters the bank with `correct` or `word` and `--audio <wav>`: its
truth.json starts as song-read's own read, each fact's source "song-read <version> (unconfirmed)". A correction
confirms the fact it touches (source: the skill, the date, the user's words); `--was X --now X` confirms a boundary
as it is. `eval` scores only confirmed facts and lists a song with none as skipped.

## Held-out songs

The songs marked `held_out` in `<bank>/seed.json` (two) are never used to tune a rule. `eval` skips them unless
`--include-held-out`.
Only the verifier (below) scores them.

## When to start a change

Start when either holds:

- 3 or more new corrections (`correct`) since the last accepted fix, or
- a new kind of failure: one the eval table or a user has shown that no earlier rule covers.

One correction alone is a note, not a reason.

## Steps

1. `song-read eval --out FILE` and find the worst failure class (tempo, bar 1, section boundaries, missed flags,
   flagged-but-right).
2. Write a test that fails first, on a synthetic song that shows the failure (no real songs in tests).
3. Make the fix, as small as possible; the new test passes and `./test.sh` exits 0.
4. An independent verifier (a separate agent that did not write the fix) runs the whole bank, the held-out songs
   and audio by someone else (a song not made by this user), before and after, with the same eval.
5. Any song getting worse rejects the change; a gain on average does not outweigh it. Revert it and write what
   failed in the changelog notes.
6. If accepted, add a line to `references/changelog.md`: "rule — rests on N songs — date". N counts the songs the
   change was checked on and helps.
7. Record the version bump; reads made by the old version stay as they are.

## Never overwrite

`song.json` is never overwritten. A new read goes to `song-<n>.json` and `song-<n>.md`, with `song-<n>.diff.txt`
naming the fields that changed. Read the diff after a fix to see what the fix moved.

## Words

`word` records the user's word for one section of one song; `vocab fit` rebuilds the patterns in
`<bank>/vocabulary.json`. A word is used in
song.md only when it rests on 3 or more songs and the section matches its pattern; otherwise song.md gives role
names and numbers. Never invent a word.

## Rules so far

See `references/changelog.md`.
