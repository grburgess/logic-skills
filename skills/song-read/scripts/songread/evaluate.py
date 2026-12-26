"""`song-read eval`: read each bank song (or reuse the newest matching read), score against truth, print a table."""
import json
import re
from importlib.metadata import version
from pathlib import Path

from . import bank as bk
from . import scoring as sc


def cached_or_run(song_id, truth, bank):
    """The newest read in <bank>/<id>/out/ with the same input sha256, package version and stems use; else a new one."""
    from .song import analyze, write
    out = bank / song_id / "out"
    stems = truth.get("stems")
    reads = sorted(((int(m.group(1) or 1), p) for p in out.glob("song*.json")
                    if (m := re.fullmatch(r"song(?:-(\d+))?\.json", p.name))), reverse=True) if out.exists() else []
    for _, p in reads:
        doc = json.loads(p.read_text())
        if doc["input"]["sha256"] == truth["audio"]["sha256"] and doc["version"] == version("song-read") and doc["stems"] == bool(stems):
            return doc, False
    doc = analyze(truth["audio"]["path"], stems)
    write(doc, out)
    return doc, True


def predicted_sections(doc):
    secs = doc.get("sections")
    if not secs:
        return None
    return sorted(float(s if isinstance(s, (int, float)) else s.get("start_s", s.get("start"))) for s in secs)


def score(truth, doc):
    """One song's scores from its (corrected) truth and a read. Only confirmed facts are scored: a fact still marked
    unconfirmed is song-read's own read, and scoring it would score song-read against itself."""
    t = truth["tempo"]
    g = doc["grid"]
    decision = (t["decision"] or {}).get("kind")
    if bk.confirmed(t):
        outcome, note = sc.tempo_outcome(t["bpm"], t["steady_beat"], decision, g)
    else:
        outcome, note = "unconf", "tempo unconfirmed"
    row = dict(id=truth["id"], bpm_truth=t["bpm"] if bk.confirmed(t) else None, bpm=g["bpm"], tempo=outcome,
               tempo_note=note, downbeat_err=None, downbeat_ok=None, bar_off=None,
               downbeat_flagged=g.get("downbeat_flagged"),
               phrase_flagged=(g.get("phrase_check") or {}).get("verdict") == "flagged")
    bar_s = 4 * 60.0 / t["bpm"] if t["bpm"] else None
    fd = truth["first_downbeat_s"] if bk.confirmed(truth["first_downbeat_s"]) else None
    row["downbeat_scored"] = bool(fd and bar_s)
    pred_first = g.get("bar1_s") if g.get("beats") else None
    if fd and bar_s and pred_first is not None:
        row["downbeat_err"] = sc.downbeat_error(pred_first, fd["value"], bar_s)
        row["downbeat_ok"] = row["downbeat_err"] <= sc.DOWNBEAT_TOL
        row["bar_off"] = round((pred_first - fd["value"]) / bar_s)   # bar 1 as a bar position, not modulo one bar
    bounds = [s for s in truth["sections"] if s["start_s"] > 0.01]
    # the first section is the song start, not a boundary: dropped above when it starts at 0
    unconf = [s["start_s"] for s in bounds if not bk.confirmed(s)]
    excluded = [s for s in bounds if bk.confirmed(s) and not s["musical"]]
    tb = [s["start_s"] for s in bounds if bk.confirmed(s) and s["musical"]]
    tol = bar_s if bar_s and t["steady_beat"] else sc.NO_GRID_TOL
    row.update(sec_tol=tol, excluded=[f"{s['name']}@{s['start_s']}: {s['note']}" for s in excluded], n_truth=len(tb),
               n_bounds=len(bounds), n_unconfirmed=len(unconf), n_pred=None, n_pred_unscored=0)
    pred = predicted_sections(doc)
    if pred is not None:
        pred = [p for p in pred if p > 0.01]
        # a prediction no confirmed boundary claims, at an unconfirmed one, is neither hit nor miss: nobody has said yet
        # whether that boundary is real
        hit = {p for _, p in sc.match(tb, pred, tol)}
        loose = [p for p in pred if p not in hit and any(abs(p - u) <= tol + 1e-9 for u in unconf)]
        row.update(n_pred=len(pred), n_pred_unscored=len(loose))
        pred = [p for p in pred if p not in loose]
    row["sections"] = None if pred is None or not (tb or not unconf) else sc.prf(tb, pred, tol)
    if fd and bar_s and tb:
        row["baseline"] = sc.prf(tb, sc.baseline(fd["value"], bar_s, doc["input"]["duration_s"]), tol)
    else:
        row["baseline"] = None
    return row


def bars_text(n):
    return f"bar number off by {n:+d} bar{'s' if abs(n) != 1 else ''}"


def ledger_line(r):
    """Per scored song: what the section score rests on (C5), and bar 1 as a bar position."""
    ex = r["excluded"] + ([f"{r['n_unconfirmed']} unconfirmed (song-read's own read)"] if r["n_unconfirmed"] else [])
    pred = "-" if r["n_pred"] is None else str(r["n_pred"]) + (
        f" ({r['n_pred_unscored']} at unconfirmed boundaries, not scored)" if r["n_pred_unscored"] else "")
    bar = "bar 1 not scored" if r["bar_off"] is None else bars_text(r["bar_off"])
    return (f"{r['id']}: truth boundaries {r['n_bounds']}, scored {r['n_truth']}, excluded {len(r['excluded']) + r['n_unconfirmed']}"
            + (f" ({'; '.join(ex)})" if ex else "") + f", predicted {pred}; {bar}")


def _f(v, spec=".2f"):
    return "-" if v is None else format(v, spec)


def _pool(rows, key):
    cells = [r[key] for r in rows if r.get(key)]
    tp, npd, ntr = (sum(c[k] for c in cells) for k in ("tp", "n_pred", "n_truth"))
    return dict(songs=0) if not cells else dict(
        tp=tp, n_pred=npd, n_truth=ntr, p=tp / npd if npd else None, r=tp / ntr if ntr else None,
        f1=(2 * tp / (npd + ntr) if npd + ntr else None), songs=len(cells))


def table(rows):
    head = f"{'song':24} {'truth':>8} {'bpm':>8} {'tempo':8} {'dbeat ms':>8} {'ok':3} {'bar':>3} {'flagged':7} | {'secP':>5} {'secR':>5} {'secF1':>5} | {'baseP':>5} {'baseR':>5} {'baseF1':>6}  notes"
    lines = [head, "-" * len(head)]
    for r in rows:
        s, b = r["sections"], r["baseline"]
        sec = (f"{_f(s['p'])} {_f(s['r'])} {_f(s['f1'])}" if s else "unconfirmed" if r.get("n_unconfirmed") else "no sections yet")
        base = f"{_f(b['p'])} {_f(b['r'])} {_f(b['f1']):>6}" if b else "-     -     -"
        ex = f"  excluded {len(r['excluded'])}: " + "; ".join(r["excluded"]) if r["excluded"] else ""
        if r.get("bar_off"):
            ex = f"  {bars_text(r['bar_off'])}" + (" (phrase start flagged)" if r.get("phrase_flagged") else " (not flagged)") + ex
        lines.append(f"{r['id']:24} {_f(r['bpm_truth'], '.3f'):>8} {_f(r['bpm'], '.3f'):>8} {r['tempo']:8} "
                     f"{_f(None if r['downbeat_err'] is None else r['downbeat_err'] * 1000, '.0f'):>8} "
                     f"{'-' if r['downbeat_ok'] is None else ('y' if r['downbeat_ok'] else 'n'):3} "
                     f"{'-' if r.get('bar_off') is None else format(r['bar_off'], '+d'):>3} "
                     f"{'-' if r.get('downbeat_flagged') is None else ('y' if r['downbeat_flagged'] else 'n'):7} | {sec:>16} | {base}  "
                     f"{r['tempo_note']}{ex}")
    n = sum(r["tempo"] != "unconf" for r in rows)
    count = lambda k: sum(r["tempo"] == k for r in rows)
    known = [r for r in rows if r["downbeat_scored"]]   # a song with a confirmed bar 1 and no grid is a miss
    hits = sum(bool(r["downbeat_ok"]) for r in known)
    lines += ["", f"tempo ({n} songs): pass {count('pass')}  octave error {count('octave')}  ambiguous/flagged {count('flagged')}  "
              f"confident wrong {count('wrong')}",
              f"first downbeat within {sc.DOWNBEAT_TOL * 1000:.0f} ms: {hits} of {len(known)} songs with a known bar 1 "
              f"(no grid counts as a miss)",
              f"bar number (bar 1 as a position, not modulo one bar): off on "
              f"{sum(bool(r.get('bar_off')) for r in known)} of {sum(r.get('bar_off') is not None for r in known)} songs"
              + "".join(f"; {r['id']} {r['bar_off']:+d}" + (" flagged" if r.get("phrase_flagged") else " unflagged")
                        for r in known if r.get("bar_off")),
              f"unflagged songs with downbeat > {sc.DOWNBEAT_TOL * 1000:.0f} ms: "
              f"{sum(r['downbeat_ok'] is False and not r.get('downbeat_flagged') for r in rows)} (target 0); "
              f"downbeat flagged on {sum(bool(r.get('downbeat_flagged')) and r['downbeat_ok'] is False for r in rows)} misses "
              f"and {sum(bool(r.get('downbeat_flagged')) and bool(r['downbeat_ok']) for r in rows)} correct songs"]
    for key, label in (("sections", "sections (song-read)"), ("baseline", "baseline (every 8 bars)")):
        pl = _pool(rows, key)
        if pl.get("songs"):
            lines.append(f"{label}, pooled over {pl['songs']} songs: P {_f(pl['p'])}  R {_f(pl['r'])}  F1 {_f(pl['f1'])}  "
                         f"({pl['tp']} matched of {pl['n_pred']} predicted, {pl['n_truth']} true)")
        else:
            lines.append(f"{label}: no sections yet" if key == "sections" else f"{label}: none")
    return lines


def unconfirmed_only(truth):
    """True when no fact of the song is confirmed yet: all of it is song-read's own read."""
    return not (bk.confirmed(truth["tempo"]) or bk.confirmed(truth["first_downbeat_s"])
                or any(bk.confirmed(s) for s in truth["sections"] if s["start_s"] > 0.01))


def run(ids=None, include_held_out=False, out_file=None):
    bank = bk.bank_path()
    rows, ledger = [], []
    held = []
    for song_id in ids or bk.song_ids(bank):
        try:
            truth = bk.load_truth(song_id, bank)
        except Exception as e:
            ledger.append(f"skipped {song_id}: no usable truth ({type(e).__name__})")
            continue
        if truth["held_out"] and not include_held_out:
            ledger.append(f"skipped {song_id}: held out (pass --include-held-out to score it)")
            continue
        if unconfirmed_only(truth):
            ledger.append(f"skipped {song_id}: unconfirmed (truth is song-read's own read; no fact confirmed by the user yet)")
            continue
        if not Path(truth["audio"]["path"]).exists() or bk._sha256(truth["audio"]["path"]) != truth["audio"]["sha256"]:
            ledger.append(f"skipped {song_id}: audio missing or changed since seeding")
            continue
        doc, fresh = cached_or_run(song_id, truth, bank)
        row = score(truth, doc)
        row["fresh"] = fresh
        (held if truth["held_out"] else rows).append(row)
    lines = ["EVAL", ""] + table(rows)
    if held:
        lines += ["", "HELD-OUT (--include-held-out)", ""] + table(held)
    lines += ["", f"ledger: scored {len(rows) + len(held)} ({sum(r['fresh'] for r in rows + held)} read fresh, rest cached); skipped {len(ledger)}"]
    lines += ["  " + ledger_line(r) for r in rows + held]
    lines += ["  " + l for l in ledger]
    text = "\n".join(lines)
    print(text)
    if out_file:
        Path(out_file).parent.mkdir(parents=True, exist_ok=True)
        Path(out_file).write_text(text + "\n")
    return rows, held, ledger
