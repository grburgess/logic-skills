"""Helpers for cutting picture to a song.json: where a cut may land and how tight the drums sit on the grid."""
import numpy as np

from .check import lock_share
from .onsets import strong


def _ons(song):
    """song.json onsets as {kind: (times, strengths)}."""
    return {k: (np.array([t for t, _ in v]), np.array([s for _, s in v])) for k, v in song["onsets"].items()}


def hits(song):
    """Every time a cut may land on: the beats plus the kick, snare and hat onsets, sorted, unique."""
    ts = list(song["grid"]["beats"])
    for k in ("kick", "snare", "hat"):
        ts += [t for t, _ in song["onsets"].get(k, [])]
    return np.unique(np.asarray(ts, float))


def grid_lock(song, kind="snare", shift_beats=0.0, tol=0.04):
    """Share of strong onsets of `kind` within tol of a grid beat (the grid moved by shift_beats, for a control)."""
    g = song["grid"]
    return lock_share(strong(_ons(song), kind), np.asarray(g["beats"]) + shift_beats * g["beat_period"], tol)


def backbeat_share(song, tol=0.04):
    """Of the strong snares that sit on a beat, the share on beats 2 and 4 of the bar (the downbeat is beat 1)."""
    g = song["grid"]
    t = strong(_ons(song), "snare")
    beats, P, d0 = np.asarray(g["beats"]), g["beat_period"], g["downbeats"][0]
    if not len(t):
        return 0.0
    on = t[np.min(np.abs(t[:, None] - beats[None, :]), axis=1) < tol]
    beat_in_bar = np.round((on - d0) / P).astype(int) % 4
    return float(np.mean(np.isin(beat_in_bar, (1, 3)))) if len(on) else 0.0
