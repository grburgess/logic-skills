"""Cut helpers on a song.json."""
import numpy as np

from songread.cut import backbeat_share, grid_lock, hits

P = 0.5
SONG = dict(grid=dict(beats=list(np.arange(32) * P), downbeats=list(np.arange(8) * 4 * P), beat_period=P),
            onsets=dict(kick=[[b * P, 1.0] for b in range(0, 32)],
                        snare=[[b * P, 0.9] for b in range(1, 32, 2)],
                        hat=[[b * P + P / 2, 0.5] for b in range(32)]))


def test_hits_sorted_unique():
    h = hits(SONG)
    assert np.all(np.diff(h) > 0) and len(h) == 64


def test_grid_lock_and_shifted_control():
    assert grid_lock(SONG, "snare") == 1.0
    assert grid_lock(SONG, "snare", shift_beats=0.5) == 0.0


def test_backbeat_share():
    assert backbeat_share(SONG) == 1.0
