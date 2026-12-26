"""Scoring of one read against truth: pure functions, no files."""

TEMPO_TOL = 0.1       # BPM
DOWNBEAT_TOL = 0.040  # s
NO_GRID_TOL = 2.0     # s, section tolerance when the song has no grid


def match(truth, pred, tol):
    """One-to-one matching of boundaries within +-tol: nearest pairs first, each time used once.
    Returns the matched (truth, pred) pairs."""
    pairs = sorted((abs(t - p), i, j) for i, t in enumerate(truth) for j, p in enumerate(pred) if abs(t - p) <= tol + 1e-9)
    used_t, used_p, out = set(), set(), []
    for _, i, j in pairs:
        if i not in used_t and j not in used_p:
            used_t.add(i)
            used_p.add(j)
            out.append((truth[i], pred[j]))
    return out


def prf(truth, pred, tol):
    """precision, recall, F1, matched count; None where undefined (no predictions / no truth)."""
    tp = len(match(truth, pred, tol))
    p = tp / len(pred) if pred else None
    r = tp / len(truth) if truth else None
    f = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
    return dict(p=p, r=r, f1=f, tp=tp, n_pred=len(pred), n_truth=len(truth))


def baseline(bar1, bar_s, duration, every=8):
    """A boundary every `every` bars from bar 1 (not at the song's start, not past its end)."""
    step = every * bar_s
    out, k = [], 0
    while bar1 + k * step < duration - 1e-6:
        if bar1 + k * step > 0.01:
            out.append(bar1 + k * step)
        k += 1
    return out


def tempo_outcome(truth_bpm, steady_truth, decision_kind, grid):
    """pass | octave | flagged | wrong, and a note. A read passes when its bpm is within TEMPO_TOL of truth, or of the
    truth after the recorded x2 / x0.5 decision was undone (the project's fit was the other octave)."""
    bpm, flagged = grid.get("bpm"), bool(grid.get("ambiguous")) or grid.get("bpm") is None or not grid.get("steady_beat")
    if not steady_truth:
        return ("pass", "") if grid.get("steady_beat") is False else ("wrong", "song-read found a beat in a beatless song")
    if bpm is None:
        return "flagged", "no tempo given"
    near = lambda a, b: abs(a - b) <= TEMPO_TOL
    if near(bpm, truth_bpm):
        return "pass", ""
    pre = {"x2": truth_bpm / 2, "x0.5": truth_bpm * 2}.get(decision_kind)
    if pre is not None and near(bpm, pre):
        return "pass", f"matches after the recorded {decision_kind} decision"
    octave = any(near(bpm, truth_bpm * m) for m in (2, 0.5))
    if octave:
        return "octave", "flagged ambiguous" if flagged else ""
    return ("flagged", "") if flagged else ("wrong", "")


def downbeat_error(pred, truth, bar_s):
    """|difference| modulo one bar, in s."""
    d = (pred - truth) % bar_s
    return min(d, bar_s - d)
