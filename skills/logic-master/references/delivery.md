# Final files and platform figures

Format: **24-bit WAV at the mix's own sample rate, no sample-rate conversion** (check the session rate matches the mix). Other formats only if asked. Only the final export is dithered. **Dithering must be on (not None)**, and file checks cannot show it: it has to be read in the Bounce dialog. Any type offered is acceptable; the choice is inaudible at 24-bit.

```
LIVE bounce "<master folder>/final/<song> - master vN.wav" <startBar> <endBar> --mix <mix.wav> --seconds S --export --approved "<the picked bounce>"
PY scripts/null_check.py "<the picked bounce>" "<master folder>/final/<song> - master vN.wav"
```

The first sets 24-bit and POW-r #1 and reads both back before OK (run it in the background; the save step can block for minutes). The second must say `SAME SOUND`: proof the export is the approved sound (live: -120.7 dBFS peak, dither only). `--approved` is required: the export is refused if the picked bounce has a sample over 0 dBFS, because 24-bit cannot hold it (lower the level, bounce and approve again). `null_check.py` says the same about its first file and then also compares against it clipped at 0 dBFS; `SAME SOUND` only on the clipped line means the export is that bounce **with clipping**: tell the user, do not deliver it. Both bounce paths are proven live 2026-12-24; the `--approved` check is newer. If done by hand, look at both pop-ups before OK (a mouse click on the dithering item did not stick once) and set 32-bit float, None before the next stage bounce.

- **Master:** 24-bit WAV at the mix's sample rate, dithered, normalisation off, into `final/`.
- By hand too: no 24-bit export of a bounce with a sample over 0 dBFS. Do not export 24-bit if the last accepted bounce's true peak is above the ceiling.
- **16-bit, if needed:** a fresh dithered bounce from the session, same sample rate.
- **Check each file** with `mix/measure.py`: true peak (always, whatever the limiters are set to), clipped samples 0, codec (`pcm_s24le` or `pcm_s16le`), sample rate, `activity` and duration. Have the user listen to both ends.

| Platform | Figure | Source, date checked |
|---|---|---|
| Spotify | -14 LUFS integrated; true peak below -1 dBTP; below -2 dBTP if louder than -14 | https://support.spotify.com/us/artists/article/loudness-normalization/ (2026-12-22) |
| Apple | At least 1 dB headroom, no clipping; no LUFS target found | https://www.apple.com/apple-music/apple-digital-masters/docs/apple-digital-masters.pdf (2026-12-22) |
| Apple Sound Check -16 LUFS | unverified | not in Apple's document |
| YouTube LUFS | unverified | no figure on https://support.google.com/youtube/answer/1722171 (2026-12-22) |
| SoundCloud LUFS and true peak | unverified | help page not opened (403, 2026-12-22) |

Re-check old figures a release depends on.

## Ceiling

Ask once, then record the answer in `master-template.md` as the user's default.

- **-1 dBTP (propose this):** Spotify's advice up to -14 LUFS, and Apple's 1 dB of headroom.
- **-0.3 dB (saved in both limiters):** keeping it is the user's choice; least limiting, above both platforms' advice.
- **-2 dBTP:** Spotify's advice for masters louder than -14 LUFS; about 1 dB more limiting than -1.

The approved ceiling goes on limiter 2.

## Delivering the approved file

Only after the user approves the final file:

`PY scripts/deliver_master.py "<master folder>/final/<file>.wav" --song "<song>"`

It copies to `/Users/jburgess/Documents/production/personal/master/<song>_master.wav`. It never overwrites: if the name exists it writes `<song>_master_v2.wav`, and so on. `--dest` changes the folder. Tell the user the path it prints.
