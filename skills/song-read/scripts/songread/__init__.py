"""song-read: one shared read of a song (beat grid, per-bar table, onsets, strength curve) for every skill."""
from .io import use_cache_dirs

use_cache_dirs()   # before librosa/numba are imported anywhere: their caches must not land in the repo
