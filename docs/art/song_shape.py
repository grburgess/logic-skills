"""Reduce a song's mix and master to the small loudness curves the artwork is drawn from.

python song_shape.py <mix.wav> <master.wav>   (needs numpy, scipy, ffmpeg)
"""
import json, subprocess, sys
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfiltfilt

RATE = 22050


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-af", "pan=mono|c0=0.5*c0+0.5*c1", "-ar", str(RATE), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="<f4").astype(float)


def chunks(x, n):
    return np.array_split(x, n)


mix, master = load(sys.argv[1]), load(sys.argv[2])
bands = {
    "low": butter(4, 200, "lowpass", fs=RATE, output="sos"),
    "mid": butter(4, [200, 2000], "bandpass", fs=RATE, output="sos"),
    "high": butter(4, 2000, "highpass", fs=RATE, output="sos"),
}
out = {"seconds": round(len(master) / RATE, 2)}
for name, sos in bands.items():
    rms = np.array([np.sqrt(np.mean(c ** 2)) for c in chunks(sosfiltfilt(sos, master), 3600)])
    out[name] = [round(float(v), 3) for v in rms / np.percentile(rms, 99)]
for name, x in (("mix_peaks", mix), ("master_peaks", master)):
    out[name] = [round(float(np.abs(c).max()), 3) for c in chunks(x, 150)]
Path(__file__).with_name("too-familiar.json").write_text(json.dumps(out, separators=(",", ":")))
print(out["seconds"], {k: (min(v), max(v)) for k, v in out.items() if isinstance(v, list)})
