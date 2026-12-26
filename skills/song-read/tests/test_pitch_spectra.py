"""Bass pitch and spectra (ported for the film export)."""
import numpy as np

from songread.pitch import bass_pitch
from songread.spectra import spectra

SR = 44100


def test_bass_pitch_of_a_sine():
    t = np.arange(2 * SR) / SR
    midi = bass_pitch((0.5 * np.sin(2 * np.pi * 55 * t)).astype(np.float32), SR, 200)
    assert len(midi) == 200 and abs(np.median(midi[20:180]) - 33) < 0.5


def test_spectra_shapes():
    x = np.random.default_rng(0).standard_normal(SR).astype(np.float32)
    mel, chroma = spectra(x, x, SR, 100)
    assert mel.shape == (64, 100) and chroma.shape == (12, 100) and mel.dtype == np.uint8
