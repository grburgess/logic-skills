"""Audio in: a mix or demucs stems as mono float32 at one sample rate, facts about the input file, cache folders."""
import hashlib
import os
from pathlib import Path

import numpy as np

SR = 44100
STEMS = ("vocals", "drums", "bass", "other")   # demucs file names


def use_cache_dirs(root=None):
    """Point the model and JIT caches (torch, huggingface, numba, matplotlib, XDG) at a folder outside the repo,
    default ~/.cache/song-read, so a run never writes cache files beside the code. Variables already set win."""
    root = Path(root or os.environ.get("SONG_READ_CACHE") or Path.home() / ".cache" / "song-read")
    for var, sub in (("TORCH_HOME", "torch"), ("HF_HOME", "huggingface"), ("NUMBA_CACHE_DIR", "numba"),
                     ("MPLCONFIGDIR", "matplotlib"), ("XDG_CACHE_HOME", "xdg")):
        if var not in os.environ:
            (root / sub).mkdir(parents=True, exist_ok=True)
            os.environ[var] = str(root / sub)
    return root


def load_mono(path, sr=SR):
    """The file averaged to mono, resampled to sr, float32."""
    import soundfile as sf
    import soxr
    y, s = sf.read(str(path), dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    return np.ascontiguousarray(soxr.resample(y, s, sr) if s != sr else y, dtype=np.float32)


def load_stems(folder, n, sr=SR):
    """The four demucs stems of a folder as mono, each padded or cut to n samples (the mix length)."""
    missing = [f"{k}.wav" for k in STEMS if not (Path(folder) / f"{k}.wav").exists()]
    if missing:
        raise SystemExit(f"--stems needs a folder with exactly vocals.wav, drums.wav, bass.wav and other.wav; missing: "
                         f"{', '.join(missing)}. For stems with other names, such as Logic's export, leave --stems out.")
    out = {}
    for k in STEMS:
        y = load_mono(Path(folder) / f"{k}.wav", sr)[:n]
        out[k] = np.pad(y, (0, n - len(y)))
    return out


def describe(path):
    """Path, sha256, duration, sample rate and channel count of the input file (what song.json says it read)."""
    import soundfile as sf
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    info = sf.info(str(path))
    return dict(path=str(Path(path).resolve()), sha256=h.hexdigest(), duration_s=round(info.frames / info.samplerate, 3),
                sample_rate=info.samplerate, channels=info.channels)
