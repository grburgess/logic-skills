"""Log-mel spectrogram of the mix and chroma of the harmonic part, as uint8 frames for pictures."""
import numpy as np
from scipy.ndimage import uniform_filter1d

from .dsp import FPS

MEL_BANDS = 64
MEL_FMIN, MEL_FMAX = 30.0, 16000.0


def spectra(mix, harm, sr, n, fps=FPS):
    """uint8 log-mel of the mix (MEL_BANDS x n) and chroma of the harmonic signal (12 x n), n frames at fps.
    Each mel band is normalised on its own (0 = its 2nd percentile, at least -80 dB; 255 = its 99.5th percentile),
    a flat response for visuals; chroma is smoothed over 9 frames."""
    import librosa
    hop = sr // fps
    M = librosa.feature.melspectrogram(y=mix, sr=sr, n_fft=4096, hop_length=hop, n_mels=MEL_BANDS,
                                       fmin=MEL_FMIN, fmax=MEL_FMAX, power=2.0)
    db = librosa.power_to_db(M, ref=np.max)
    lo = np.maximum(np.percentile(db, 2, axis=1, keepdims=True), -80.0)
    hi = np.percentile(db, 99.5, axis=1, keepdims=True)
    mel = np.clip((db - lo) / (hi - lo + 1e-6), 0, 1)
    C = uniform_filter1d(librosa.feature.chroma_stft(y=harm, sr=sr, n_fft=8192, hop_length=hop), 9, axis=1)
    fix = lambda a: np.pad(a, ((0, 0), (0, max(0, n - a.shape[1]))))[:, :n]
    return (fix(mel) * 255 + 0.5).astype(np.uint8), (fix(C) * 255 + 0.5).astype(np.uint8)
