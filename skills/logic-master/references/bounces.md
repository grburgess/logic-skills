# Reusing bounces, and the quieter version

The plan has 8 when nothing is redone. The first live run (2026-12-23) took 13: redone stages, the limiter fault, loudness corrections, a colour test and one undithered export. Say "about 8 to 13".

| Bounce | File | Count |
|---|---|---|
| Baseline, all five off, trim set | `bounces/stage0.wav` | 1 |
| One per stage tried | `bounces/stage1.wav` to `stage5.wav` | 5 |
| Quieter version (-14 against -12) | `bounces/v2.wav` | 1 |
| Final export | `final/` | 1 |

A redone stage or a missed loudness adds one; use a new name (-2, -3).

## Quieter version

Offer both, -14 against -12 (our choice, after one song); skip it if the user wants one target only.

1. v1 is the last accepted stage bounce; do not bounce it again.
2. With the stages settled, change only limiter 1's gain for the quieter target. Say what each asks of the limiters. Bounce `bounces/v2.wav`. Measure with `mix/measure.py`; if it missed its target, adjust and bounce again.
3. Compare v1 and v2 blind (matched loudness).
4. After the pick, open the keys and tables and say which was which. Set limiter 1 to the picked gain.
5. State the cost of each: measured LUFS and true peak, limiter reduction, gap, what the user heard lost, and that Spotify turns a master louder than -14 LUFS down on playback.

## Final check

- `final-on` is the last accepted (or picked) bounce. If a fade was added, use the final export.
- `final-bypassed` is `stage0.wav` if the range is unchanged. No new bounce, so nothing needs restoring. If the range changed, bounce `bounces/final-bypassed.wav` (32-bit float), then restore exactly the kept stages and confirm against `changes.md`.

## Comparing blind

As a page that switches while it plays: `PY mix/pages.py compare --data <file>.json --out "<master folder>/blind-<what>/page"` with `{"title": …, "blind": true, "versions": [{"name": …, "audio": …}]}` (fields: `~/.claude/skills/logic-mix/references/pages.md`). It matches loudness and writes its own `key.json`; write no HTML. Its audio is AAC, so for the last word use the WAV copies below.

`PY` and `mix/` are as in SKILL.md.

```
PY mix/compare.py a.wav b.wav --render-dir "<master folder>/blind-<what>" > "<master folder>/blind-<what>.txt"
grep '^blind copies' "<master folder>/blind-<what>.txt"
```

For the final check:

```
PY mix/compare.py "<final-bypassed file>" "<final-on file>" --render-dir "<master folder>/blind-final" > "<master folder>/blind-final.txt"
grep '^blind copies' "<master folder>/blind-final.txt"
```
