"""Section proposal from the per-bar table: a change score between the bars before and after each bar line, its
peaks kept as boundaries (moved to a 4-bar phrase line when the score there is close), then each section described
by numbers (loudness, density, brightness in dB, low end, vocal, direction, repeats) and the song's arc.
Without a grid the rows are 2-s blocks and everything below counts blocks instead of bars.

Thresholds were set on the bank's 11 non-held-out songs (69 hand-set boundaries, pooled F1 within one bar);
each comment says what it rests on."""
import numpy as np

from . import songmd

HALF = 4          # rows each side of a line in the change score. 4 beat 8 on the bank (pooled F1 0.43 vs 0.39)
MIN_BARS = 6      # shortest section. 69 of the bank's 80 hand-set sections are >= 6 bars; 4 -> 6 raised pooled F1
                  # 0.43 -> 0.46 (fewer every-4-bar boundaries in 4 songs that alternate a part every 4 bars)
THRESHOLD = 0.7   # change score (z units) a boundary needs. Pooled F1 0.40 / 0.43 / 0.40 at 0.6 / 0.7 / 0.8
NOVELTY_W = 0.5   # weight of the strength curve's novelty at the line. Helped 4 songs, hurt 2 (pooled +0.05)
CLOSE = 0.8       # a boundary moves to a phrase line (bar 1 + 4k) 1 bar away whose score is >= this share of its
                  # own. Helped 4 songs, hurt 1 (whose downbeat is half a bar off); pooled +0.05
FLOOR_DB = 40.0   # a level more than this under its column's loudest bar counts as that floor (silence is silence;
                  # not tuned)
VOCAL_DB = 15.0   # a bar has vocals when the vocal stem is within this of its 95th-percentile bar (not tuned)
VOCAL_MIN_DB = -50.0  # and above this (a song without vocals has a stem of bleed and noise; not tuned)
SLOPE = 0.15      # power change across a section (0-1 scale) that counts as rising / falling (not tuned)
REPEAT = 0.5      # feature distance (z units) under which a section repeats an earlier one (not tuned)
DRUMS_OUT_DB = 15.0   # stems: drums are out of a section whose drums stem is this far under the song's 90th-percentile
                      # bar (not tuned)
DRUMS_OUT_SHARE = 0.25  # mix only: drums are out when the section has under this share of the song's median kick +
                        # snare + hat onsets per bar (not tuned)
QUIET_START = 0.5     # a section opens quietly when its first bars' power is under this share of its own mean (not tuned)
PHRASE_WIN = 2.0      # the phrase check flags bar 1 when another bar phase (mod 4) carries this many times the change of
                      # bar 1's phase (bars 1, 5, 9, ...), from at least PHRASE_LINES change peaks. Not tuned. Bank (10
                      # songs with a grid, 0.2.2): flags 2 of the 6 whose bar 1 is off as a bar position, none of the 4
                      # where it is right; the 4 unflagged are off by a whole phrase (4 bars) or by part of a bar
PHRASE_LINES = 2


def spans_of(doc):
    """[(bar, start, end)] from the per-bar table (end = next bar's start, the last ends at the song's end)."""
    bars = doc["bars"]
    starts = [b["start"] for b in bars]
    return [(b["bar"], a, z) for b, a, z in zip(bars, starts, starts[1:] + [doc["input"]["duration_s"]])]


def _count(times, spans):
    t = np.asarray(times, float)
    return np.array([((t >= a) & (t < z)).sum() for _, a, z in spans], float)


def features(doc):
    """Per-bar feature matrix (rows = bars) and column names: mix rms / low / mid / high dB, each stem's dB (floored
    FLOOR_DB under its loudest bar), onsets of each kind per bar (log, scaled to the median bar length).
    Each column z-scored over the song; flat columns dropped."""
    bars, spans = doc["bars"], spans_of(doc)
    length = np.array([z - a for _, a, z in spans])
    scale = np.median(length) / np.maximum(length, 1e-3)
    cols = {k: np.array([b[k] for b in bars], float) for k in ("rms_db", "low_db", "mid_db", "high_db")}
    for s in sorted(bars[0].get("stems_db", {})):
        cols[s] = np.array([b["stems_db"][s] for b in bars], float)
    cols = {k: np.maximum(c, c.max() - FLOOR_DB) for k, c in cols.items()}
    for k, v in sorted(doc.get("onsets", {}).items()):
        cols[f"n_{k}"] = np.log1p(_count([t for t, _ in v], spans) * scale)
    keep = [k for k, c in cols.items() if c.std() > 1e-6]
    if not keep:
        return np.zeros((len(bars), 1)), []
    return np.stack([(cols[k] - cols[k].mean()) / cols[k].std() for k in keep], axis=1), keep


def change_score(X, half=HALF):
    """Per line i (the start of row i): distance between the mean feature vector of the `half` rows before and the
    `half` rows after, over sqrt(columns). Lines with fewer than 2 rows on a side score 0."""
    n, m = X.shape
    s = np.zeros(n)
    for i in range(2, n - 1):
        L, R = X[max(0, i - half):i], X[i:i + half]
        if len(L) >= 2 and len(R) >= 2:
            s[i] = np.linalg.norm(L.mean(0) - R.mean(0)) / np.sqrt(m)
    return s


def line_scores(doc):
    """Per row line: the change score plus NOVELTY_W x the strength novelty around the line."""
    X, _ = features(doc)
    nov = np.array([r["novelty"] for r in doc["strength"]])
    return change_score(X) + NOVELTY_W * np.r_[0.0, (nov[:-1] + nov[1:]) / 2]


def _peaks(s):
    n = len(s)
    return [i for i in range(1, n) if s[i] >= s[i - 1] and s[i] >= s[min(n - 1, i + 1)]]


def boundaries(doc):
    """Row indices of the lines that start sections (row 0 always first). The score is line_scores; its local
    maxima, strongest first, are kept when >= THRESHOLD and at least MIN_BARS rows from every kept line and from both
    ends. On a grid, a line off the 4-bar phrase lines moves to a neighbouring phrase line whose score is >= CLOSE of
    its own."""
    s = line_scores(doc)
    n = len(s)
    bars = [b["bar"] for b in doc["bars"]]
    gridded = bool(doc["grid"].get("downbeats"))
    peaks = _peaks(s)
    kept = [0]
    for i in sorted(peaks, key=lambda i: -s[i]):
        if s[i] < THRESHOLD:
            break
        if gridded and (bars[i] - 1) % 4:
            near = [j for j in (i - 1, i + 1) if 0 < j < n and (bars[j] - 1) % 4 == 0 and s[j] >= CLOSE * s[i]]
            if near:
                i = max(near, key=lambda j: s[j])
        if i >= MIN_BARS and n - i >= MIN_BARS and all(abs(i - k) >= MIN_BARS for k in kept):
            kept.append(i)
    return sorted(kept)


def _bars_away(d):
    return f"{'one' if abs(d) == 1 else abs(d)} bar{'s' if abs(d) > 1 else ''} {'later' if d > 0 else 'earlier'}"


def phrase_check(doc):
    """Does bar 1 sit where the song's own changes put phrase starts? Bar 1 is the first phrase-starting downbeat, so
    section changes and novelty peaks should fall on bar lines 1, 5, 9, ... (mod 4). Every check modulo one bar (the
    downbeat score, the grid check) is blind to a grid one whole bar off; this one is not. The peaks of line_scores
    >= THRESHOLD, before any snapping to phrase lines, are summed per bar phase mod 4. Returns (check, unknown):
    verdict "flagged" with a question when another phase carries PHRASE_WIN x bar 1's change from at least
    PHRASE_LINES peaks, else "ok" and no unknown. (None, None) without a grid."""
    g = doc["grid"]
    if not g.get("downbeats"):
        return None, None
    s = line_scores(doc)
    bars = [b["bar"] for b in doc["bars"]]
    w, c = [0.0] * 4, [0] * 4
    for i in _peaks(s):
        if s[i] >= THRESHOLD:
            w[(bars[i] - 1) % 4] += float(s[i])
            c[(bars[i] - 1) % 4] += 1
    best = max(range(4), key=lambda k: w[k])
    check = dict(verdict="ok", weights=[round(x, 3) for x in w], lines=c, offset_bars=0)
    if best == 0 or c[best] < PHRASE_LINES or w[best] < PHRASE_WIN * w[0]:
        return check, None
    bar_s, bar1 = g["beat_period"] * g["meter"], g["bar1_s"]
    d = best if best < 3 or bar1 - bar_s < 0 else -1   # changes on bars 4, 8, ...: one bar earlier, if the song has it
    check.update(verdict="flagged", offset_bars=d)
    on = ", ".join(str(1 + best + 4 * k) for k in range(3))
    return check, dict(
        what=f"phrase start uncertain: the song's changes fall on bars {on}, ... ({w[best]:.2f} of change, {c[best]} "
             f"peaks) more than on bars 1, 5, 9, ... ({w[0]:.2f}, {c[0]} peaks)",
        question=f"Does the first phrase start at bar 1 ({bar1:.2f} s) or {_bars_away(d)} ({bar1 + d * bar_s:.2f} s)?")


def _power(db):
    return 10 ** (np.asarray(db, float) / 10)


def describe(doc, b):
    """The section dicts for boundary rows b (see the song.json schema for the fields)."""
    spans, rows, st = spans_of(doc), doc["bars"], doc["strength"]
    X, _ = features(doc)
    ons = sum((_count([t for t, _ in v], spans) for v in doc.get("onsets", {}).values()), np.zeros(len(spans)))
    voc = None
    if "vocals" in rows[0].get("stems_db", {}):
        v = np.array([r["stems_db"]["vocals"] for r in rows])
        voc = v >= max(np.percentile(v, 95) - VOCAL_DB, VOCAL_MIN_DB)
    hits = np.array([r["kick"] + r["snare"] + r["hat"] for r in rows], float)
    drums = None
    if "drums" in rows[0].get("stems_db", {}):
        drums = np.array([r["stems_db"]["drums"] for r in rows])
    tilt = np.array([r["high_db"] - r["rms_db"] for r in rows])
    # brightness counts only bars whose mix and high band are both above their floor: a near-silent high band makes
    # the tilt noise. Mean of the bars' dB tilt, not the ratio of the section's powers, which its brightest bars own
    # (one bank song's 47-bar filter sweep, tilt -42 -> -20 dB, read +18.4 dB as a power ratio, +10.8 as a mean of bars)
    lit = np.array([[r["rms_db"], r["high_db"]] for r in rows])
    lit = (lit > lit.max(axis=0) - FLOOR_DB).all(axis=1)
    tilt_ref = float(np.median(tilt[lit])) if lit.any() else 0.0
    secs = []
    for k, i in enumerate(b):
        j = b[k + 1] if k + 1 < len(b) else len(spans)
        r = rows[i:j]
        w = np.array([z - a for _, a, z in spans[i:j]])
        mean = lambda key: float(np.average(_power([x[key] for x in r]), weights=w))
        low, mid, high = mean("low_db"), mean("mid_db"), mean("high_db")
        p = np.array([x["power"] for x in st[i:j]])
        slope = float(np.polyfit(np.arange(len(p)), p, 1)[0] * (len(p) - 1)) if len(p) > 1 else 0.0
        if drums is not None:
            out = 10 * np.log10(np.mean(_power(drums[i:j]))) < np.percentile(drums, 90) - DRUMS_OUT_DB
        else:
            out = hits[i:j].mean() < DRUMS_OUT_SHARE * np.median(hits)
        head = max(1, min(4, len(p) // 4))
        secs.append(dict(index=k, start_s=round(float(spans[i][1]), 3), end_s=round(float(spans[j - 1][2]), 3),
                         start_bar=spans[i][0], end_bar=spans[j - 1][0], amp=float(np.average(np.sqrt(_power([x["rms_db"] for x in r])), weights=w)),
                         density=round(float(ons[i:j].mean()), 2),
                         brightness=round(float(np.average(tilt[i:j][lit[i:j]], weights=w[lit[i:j]]) - tilt_ref), 1)
                         + 0.0 if lit[i:j].any() else None,
                         low_end=round(low / (low + mid + high + 1e-12), 3),
                         vocal=None if voc is None else round(float(voc[i:j].mean()), 2),
                         power_change=round(slope, 3),
                         direction="rising" if slope >= SLOPE else "falling" if slope <= -SLOPE else "holding",
                         drums_out=bool(out), quiet_start=bool(len(p) > head and p[:head].mean() < QUIET_START * p.mean()),
                         _f=X[i:j].mean(0)))
    top = max(s["amp"] for s in secs)
    for s in secs:
        s["loudness_rel"] = round(s.pop("amp") / top, 3)
    for k, s in enumerate(secs):
        d = [(float(np.linalg.norm(s["_f"] - e["_f"]) / np.sqrt(len(s["_f"]))), e["index"]) for e in secs[:k]]
        s["repeats_section"] = min(d)[1] if d and min(d)[0] < REPEAT else None
    for s in secs:
        s.pop("_f")
    for k, s in enumerate(secs):
        s["role"] = role(secs, k)
    keys = ("index", "start_s", "end_s", "start_bar", "end_bar", "role", "loudness_rel", "density", "brightness",
            "low_end", "vocal", "direction", "power_change", "repeats_section")
    return [{key: s[key] for key in keys} for s in secs]


def role(secs, k):
    """A plain word from loudness, direction, position, the drums and the change from the section before (not tuned
    against anything: names, not boundaries), first rule that holds:
    intro: the first, under 0.75 of the loudest; outro: the last, under 0.75 or falling; break: drums out;
    peak: the loudest, unless it opens quietly (it climbs into its own peak): build; build: rising;
    drop: >= 0.8 and, against the section before, >= 0.2 louder or (low end +0.1 and denser);
    breath: >= 0.15 quieter than the section before, or its low end 0.15 lower; else groove."""
    s, last = secs[k], len(secs) - 1
    loud, prev = s["loudness_rel"], secs[k - 1] if k else None
    if k == 0 and loud < 0.75 and last:
        return "intro"
    if k == last and k and (loud < 0.75 or s["direction"] == "falling"):
        return "outro"
    if s["drums_out"]:
        return "break"
    if loud >= 1.0:
        return "build" if s["quiet_start"] else "peak"
    if s["direction"] == "rising":
        return "build"
    if prev is None:
        return "groove"
    if loud >= 0.8 and (loud - prev["loudness_rel"] >= 0.2 or
                        (s["low_end"] - prev["low_end"] >= 0.1 and s["density"] > prev["density"])):
        return "drop"
    if prev["loudness_rel"] - loud >= 0.15 or prev["low_end"] - s["low_end"] >= 0.15:
        return "breath"
    return "groove"


def arc(doc, secs):
    """Power per bar (0-1), the peak section and a one-line shape summary built from the section numbers."""
    unit = "bars" if doc["grid"].get("downbeats") else "blocks"
    peak = max(secs, key=lambda s: s["loudness_rel"])
    parts = []
    first, last = secs[0], secs[-1]
    if first["role"] == "intro":
        parts.append(f"quiet intro ({first['loudness_rel']:.2f})")
    for name in ("build", "break", "drop", "breath"):
        n = sum(s["role"] == name for s in secs)
        if n:
            parts.append(f"{n} {name}{'s' if n > 1 else ''}")
    where = (songmd.pickup_span(peak) if unit == "bars" and peak["start_bar"] < 1
             else f"{unit} {peak['start_bar']}-{peak['end_bar']}")   # never negative bar numbers
    parts.append(f"peak at {where} ({peak['loudness_rel']:.2f})")
    if len(secs) > 1:
        end = "fade" if last["direction"] == "falling" else "ends"
        parts.append(f"{end} at {last['loudness_rel']:.2f}")
    return dict(power=[round(x["power"], 2) for x in doc["strength"]], peak_section=peak["index"],
                summary=", ".join(parts))


def propose(doc):
    """(sections, arc) for a song.json dict that has bars, strength, onsets, grid and input."""
    secs = describe(doc, boundaries(doc))
    return secs, arc(doc, secs)
