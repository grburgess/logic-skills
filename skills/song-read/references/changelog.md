# song-read changelog

One line per rule: "rule — rests on N songs — date". Add a line with every accepted change (see learning.md).

- tempo prior near 120 — rests on 10 songs — 2026-12-25
- split evidence (half/double time) → ask the user, never pick — rests on 10 songs — 2026-12-25
- downbeat margin 0.3 (below it bar 1 is flagged) — rests on 10 songs — 2026-12-25
- section window 4 bars — rests on 10 songs — 2026-12-25
- minimum section 6 bars — rests on 10 songs — 2026-12-25
- phrase snap (section edges move to phrase starts) — rests on 10 songs — 2026-12-25
- whole-bar guard: bar 1 must sit where the song's own changes put phrase starts (bars 1, 5, 9, ...); another bar phase with 2x the change is flagged with a question; eval scores bar 1 as a bar position too — rests on 10 songs (flags 2 of the 6 whose bar 1 is off as a bar position, none of the 4 right ones) — 2026-12-25
