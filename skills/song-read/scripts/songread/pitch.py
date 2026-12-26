"""Bass pitch from the bass stem."""
import numpy as np
from scipy.ndimage import median_filter

from .dsp import FPS


def bass_pitch(b, sr, n, fps=FPS):
    """Bass-stem f0 as MIDI, n frames at fps (0 where unvoiced or more than 30 dB under the stem's loudest)."""
    import librosa
    y = librosa.resample(b, orig_sr=sr, target_sr=11025)
    hop = 128
    f0, voiced, _ = librosa.pyin(y, fmin=30, fmax=300, sr=11025, frame_length=1024, hop_length=hop)
    rdb = 20 * np.log10(librosa.feature.rms(y=y, frame_length=1024, hop_length=hop)[0][: len(f0)] + 1e-9)
    ok = voiced & (rdb > np.percentile(rdb, 99) - 30)
    midi = median_filter(np.where(ok, librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0)), 0.0), 5)
    t_src = np.arange(len(midi)) * hop / 11025
    idx = np.clip(np.searchsorted(t_src, np.arange(n) / fps), 0, len(midi) - 1)
    return midi[idx]
