"""Known-answer tests on generated signals. The meter below is independent of the scripts (no ffmpeg)."""
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile
from scipy.signal import lfilter, resample_poly

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from compare import compare, render  # noqa: E402
from measure import measure  # noqa: E402

SR = 48000


# --- second meter: numpy BS.1770-4 integrated loudness and 8x true peak ---

def read_float(path):
    """Own WAV reader via scipy, scaled so that 1.0 is full scale."""
    sr, x = wavfile.read(path)
    if x.dtype.kind == "i":
        x = x / float(2 ** (8 * x.dtype.itemsize - 1))  # scipy left-justifies 24-bit in int32
    x = np.asarray(x, dtype=np.float64)
    return sr, x.reshape(len(x), -1)


def k_weight(x, sr):
    # high shelf then high pass, analog prototypes of the BS.1770 48 kHz coefficients
    k = np.tan(np.pi * 1681.974450955533 / sr)
    q = 0.7071752369554196
    vh = 10 ** (3.999843853973347 / 20)
    vb = vh ** 0.4996667741545416
    a0 = 1 + k / q + k * k
    b = [(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0]
    a = [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    x = lfilter(b, a, x, axis=0)
    k = np.tan(np.pi * 38.13547087602444 / sr)
    q = 0.5003270373238773
    a0 = 1 + k / q + k * k
    a = [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    return lfilter([1, -2, 1], a, x, axis=0)


def meter_lufs(path):
    sr, x = read_float(path)
    y = k_weight(x, sr)
    size, hop = int(0.4 * sr), int(0.1 * sr)
    z = np.array([np.sum(np.mean(y[i:i + size] ** 2, axis=0)) for i in range(0, len(y) - size + 1, hop)])
    z = z[-0.691 + 10 * np.log10(z + 1e-30) > -70]
    gate = -0.691 + 10 * np.log10(np.mean(z)) - 10
    return -0.691 + 10 * np.log10(np.mean(z[-0.691 + 10 * np.log10(z) > gate]))


def meter_true_peak(path):
    _, x = read_float(path)
    return 20 * np.log10(np.max(np.abs(resample_poly(x, 8, 1, axis=0))))


# --- signal writers ---

def tone(freq=1000, dbfs=-20.0, seconds=4.0, channels=2, phase=0.0):
    t = np.arange(int(SR * seconds)) / SR
    x = 10 ** (dbfs / 20) * np.sin(2 * np.pi * freq * t + phase)
    fade = np.minimum(1, np.minimum(t, t[::-1]) / 0.02)  # no onset overshoot
    return np.repeat((x * fade)[:, None], channels, axis=1)


def write(path, x, bits=24):
    if bits == "float":
        wavfile.write(path, SR, x.astype(np.float32))
    else:
        full = 2 ** (bits - 1)
        ints = np.clip(np.round(x * full), -full, full - 1).astype("<i4")
        raw = ints.reshape(-1, 1).view(np.uint8)[:, : bits // 8].tobytes()
        with wave.open(str(path), "wb") as w:
            w.setnchannels(x.shape[1])
            w.setsampwidth(bits // 8)
            w.setframerate(SR)
            w.writeframes(raw)
    return path


def check(path, *extra):
    p = subprocess.run([sys.executable, str(SCRIPTS / "check_delivery.py"), str(path), *extra],
                       capture_output=True, text=True)
    return p.returncode, p.stdout.lower()


# --- measure ---

@pytest.mark.parametrize("bits", [16, 24, "float"])
def test_sine_known_answer(tmp_path, bits):
    path = write(tmp_path / "s.wav", tone(1000, -20), bits)
    m = measure(path)
    # BS.1770: a stereo 997 Hz sine at -20 dBFS peak reads -20 LUFS
    assert m["integrated_lufs"] == pytest.approx(-20.0, abs=0.2)
    assert m["sample_peak_dbfs"] == pytest.approx(-20.0, abs=0.05)
    assert m["true_peak_dbtp"] == pytest.approx(-20.0, abs=0.1)
    assert m["crest_factor_db"] == pytest.approx(3.01, abs=0.1)
    assert m["clipped_samples"] == 0
    assert m["band_energy_db"]["500-2k"] == pytest.approx(0.0, abs=0.1)
    assert m["band_energy_db"]["20-60"] < -40
    assert m["stereo_correlation"] == pytest.approx(1.0, abs=1e-6)
    assert m["format"]["channels"] == 2
    assert m["format"]["sample_rate"] == SR
    assert m["format"]["bit_depth"] == (32 if bits == "float" else bits)
    assert m["format"]["duration_seconds"] == pytest.approx(4.0, abs=0.001)
    assert meter_lufs(path) == pytest.approx(m["integrated_lufs"], abs=0.2)
    assert meter_true_peak(path) == pytest.approx(m["true_peak_dbtp"], abs=0.3)


def test_short_term_series(tmp_path):
    m = measure(write(tmp_path / "s.wav", tone(1000, -20, seconds=8)))
    points = m["short_term_lufs"]
    assert 18 <= len(points) <= 20
    assert all(p["lufs"] == pytest.approx(-20.0, abs=0.3) for p in points)
    assert len(m["section_correlation"]) == 8


def test_stereo_opposite_phase(tmp_path):
    x = tone()
    x[:, 1] *= -1
    m = measure(write(tmp_path / "anti.wav", x))
    assert m["stereo_correlation"] == pytest.approx(-1.0, abs=1e-6)
    assert m["side_to_mid_db"] is None  # no mid at all


def test_mono(tmp_path):
    m = measure(write(tmp_path / "m.wav", tone(channels=1)))
    assert m["format"]["channels"] == 1
    assert m["stereo_correlation"] is None
    assert m["side_to_mid_db"] is None


def test_float_above_full_scale(tmp_path):
    m = measure(write(tmp_path / "hot.wav", tone(1000, +3), "float"))
    assert m["sample_peak_dbfs"] == pytest.approx(3.0, abs=0.05)
    assert m["clipped_samples"] > 0


def test_inter_sample_over(tmp_path):
    # fs/4 at 45 degrees: every sample sits 3 dB under the real peak
    path = write(tmp_path / "isp.wav", tone(SR / 4, 20 * np.log10(1.2), phase=np.pi / 4), "float")
    m = measure(path)
    assert m["sample_peak_dbfs"] < 0 < m["true_peak_dbtp"]
    assert m["clipped_samples"] == 0
    assert meter_true_peak(path) == pytest.approx(m["true_peak_dbtp"], abs=0.3)


def test_cli_json_is_strict_for_silence(tmp_path):
    path = write(tmp_path / "z.wav", np.zeros((SR, 2)))
    out = subprocess.run([sys.executable, str(SCRIPTS / "measure.py"), str(path), "--json"],
                         capture_output=True, text=True, check=True).stdout
    m = json.loads(out, parse_constant=lambda c: pytest.fail(c))
    assert m["integrated_lufs"] is None and m["true_peak_dbtp"] is None


# --- compare ---

def leaves(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from leaves(v)
    elif isinstance(value, list):
        for v in value:
            yield from leaves(v)
    else:
        yield value


def test_same_file_gives_zero(tmp_path):
    path = write(tmp_path / "s.wav", tone(seconds=5))
    m = measure(path)
    d = compare(m, measure(path))
    assert set(d) == set(m)
    assert set(d["format"].values()) == {"same"} and set(d["activity"].values()) == {"same"}
    measured = {k: v for k, v in d.items() if k not in ("format", "activity")}
    for row in measured["short_term_lufs"] + measured["section_correlation"]:
        row.pop("seconds", None), row.pop("start_seconds", None)
    assert set(leaves(measured)) == {0}


def test_compare_does_not_subtract_times_or_format(tmp_path):
    ma = measure(write(tmp_path / "a.wav", tone(seconds=8)))
    mb = measure(write(tmp_path / "b.wav", tone(seconds=5), "float"))
    d = compare(ma, mb)
    assert d["format"]["duration_seconds"] == "8.0 -> 5.0"
    assert d["format"]["codec"] == "pcm_s24le -> pcm_f32le"
    assert d["format"]["channels"] == "same"
    # times are labels taken from the first file; rows at different times are not compared
    assert [r["seconds"] for r in d["short_term_lufs"]] == [
        r["seconds"] for r in ma["short_term_lufs"]][: len(d["short_term_lufs"])]
    for row, a, b in zip(d["short_term_lufs"], ma["short_term_lufs"], mb["short_term_lufs"]):
        if abs(a["seconds"] - b["seconds"]) > 0.15:
            assert row["lufs"] is None
    assert d["section_correlation"][-1] == {"start_seconds": ma["section_correlation"][-1]["start_seconds"],
                                            "correlation": None}


def test_blind_copies_have_equal_length_and_separate_key(tmp_path):
    a = write(tmp_path / "a.wav", tone(seconds=4))
    b = write(tmp_path / "b.wav", tone(seconds=6))
    out = tmp_path / "blind"
    key_path = render([a, b], [measure(a), measure(b)], out)
    assert key_path.parent == out / "key"
    assert len(list(out.glob("*.wav"))) == 2 and not list(out.glob("*.json"))
    assert {len(read_float(p)[1]) for p in out.glob("*.wav")} == {6 * SR}


def test_activity_spans(tmp_path):
    gap = lambda s: np.zeros((int(SR * s), 2))
    x = np.concatenate([gap(2), tone(seconds=3), gap(4), tone(seconds=1)])
    a = measure(write(tmp_path / "s.wav", x))["activity"]
    assert a["first_seconds"] == pytest.approx(2.0, abs=0.02)
    assert a["last_seconds"] == pytest.approx(10.0, abs=0.02)
    assert a["spans"] == [{"start_seconds": 2, "end_seconds": 5}, {"start_seconds": 9, "end_seconds": 10}]
    assert a["silent_fraction"] == pytest.approx(0.6, abs=0.01)


def test_activity_of_silence(tmp_path):
    a = measure(write(tmp_path / "z.wav", np.zeros((SR, 2))))["activity"]
    assert a == {"first_seconds": None, "last_seconds": None, "silent_fraction": 1.0,
                 "tail_peak_dbfs": None, "spans": []}


def test_plus_3_db_and_blind_render(tmp_path):
    inputs = tmp_path / "in"
    inputs.mkdir()
    a = write(inputs / "before.wav", tone(1000, -20))
    b = write(inputs / "after.wav", tone(1000, -17))
    originals = a.read_bytes(), b.read_bytes()
    ma, mb = measure(a), measure(b)
    assert compare(ma, mb)["integrated_lufs"] == pytest.approx(3.0, abs=0.1)

    out = tmp_path / "blind"
    key_path = render([a, b], [ma, mb], out)
    key = json.loads(key_path.read_text())
    copies = {entry["source"]: out / name for name, entry in key.items()}
    assert set(copies) == {str(a), str(b)}
    assert not any("before" in n or "after" in n for n in key)
    assert sorted(p.name for p in inputs.iterdir()) == ["after.wav", "before.wav"]
    assert (a.read_bytes(), b.read_bytes()) == originals
    # both land on the quieter level; nothing is turned up
    for copy in copies.values():
        assert meter_lufs(copy) == pytest.approx(ma["integrated_lufs"], abs=0.1)
    assert all(entry["gain_db"] <= 0 for entry in key.values())


def test_compare_cli_writes_nothing_without_render_dir(tmp_path):
    a = write(tmp_path / "a.wav", tone(1000, -20))
    b = write(tmp_path / "b.wav", tone(1000, -17))
    out = subprocess.run([sys.executable, str(SCRIPTS / "compare.py"), str(a), str(b)],
                         capture_output=True, text=True, check=True).stdout
    assert "integrated_lufs" in out
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.wav", "b.wav"]


# --- delivery gate ---

@pytest.mark.parametrize("bits", [24, "float"])
def test_good_delivery_passes(tmp_path, bits):
    code, out = check(write(tmp_path / "g.wav", tone(dbfs=-6), bits), "--expect-seconds", "4")
    assert code == 0, out


def test_mono_fails(tmp_path):
    code, out = check(write(tmp_path / "m.wav", tone(dbfs=-6, channels=1)), "--expect-seconds", "4")
    assert code == 1 and "stereo" in out
    assert out.count("fail:") == 1


def test_16_bit_fails(tmp_path):
    code, out = check(write(tmp_path / "b.wav", tone(dbfs=-6), 16), "--expect-seconds", "4")
    assert code == 1 and "24-bit" in out
    assert out.count("fail:") == 1


def test_clipped_fails(tmp_path):
    x = np.clip(tone(dbfs=+3), -1, 1)
    code, out = check(write(tmp_path / "c.wav", x), "--expect-seconds", "4")
    assert code == 1 and "clipped" in out
    assert "true peak" in out  # every reason is printed


def test_truncated_fails(tmp_path):
    path = write(tmp_path / "t.wav", tone(dbfs=-6))
    path.write_bytes(path.read_bytes()[: path.stat().st_size // 2])
    code, out = check(path, "--expect-seconds", "4")
    assert code == 1 and "length" in out
    assert out.count("fail:") == 1


def test_inter_sample_over_fails(tmp_path):
    x = tone(SR / 4, 20 * np.log10(1.2), phase=np.pi / 4)
    code, out = check(write(tmp_path / "i.wav", x))
    assert code == 1 and "true peak" in out and "clipped" not in out


def test_unreadable_fails(tmp_path):
    path = tmp_path / "junk.wav"
    path.write_bytes(b"not audio")
    code, out = check(path)
    assert code == 1 and "fail:" in out


def test_silent_file_fails(tmp_path):
    code, out = check(write(tmp_path / "z.wav", np.zeros((SR * 7, 2))), "--expect-seconds", "7")
    assert code == 1 and "silent file" in out


def test_mostly_silent_fails(tmp_path):
    x = np.concatenate([tone(dbfs=-6, seconds=3), np.zeros((SR * 4, 2))])
    code, out = check(write(tmp_path / "h.wav", x), "--expect-seconds", "7")
    assert code == 1 and "silent for half or more" in out


def test_cut_tail_warns_without_failing(tmp_path):
    x = tone(dbfs=-6)[: int(SR * 3.5)]
    code, out = check(write(tmp_path / "cut.wav", x), "--expect-seconds", "3.5")
    assert code == 0 and "warn:" in out and "tail" in out


def test_quiet_tail_and_expected_length_give_no_warning(tmp_path):
    x = np.concatenate([tone(dbfs=-6), np.zeros((SR // 2, 2))])
    code, out = check(write(tmp_path / "q.wav", x), "--expect-seconds", "4")
    assert code == 0 and "warn" not in out, out


def test_missing_expected_length_warns(tmp_path):
    code, out = check(write(tmp_path / "g.wav", tone(dbfs=-6)))
    assert code == 0 and "warn:" in out and "--expect-seconds" in out


def test_exactly_half_silent_fails(tmp_path):
    x = np.concatenate([tone(dbfs=-6, seconds=3.5), np.zeros((int(SR * 3.5), 2))])
    code, out = check(write(tmp_path / "h.wav", x), "--expect-seconds", "7")
    assert code == 1 and "silent for half or more" in out


def test_blind_copies_stay_under_the_peak_ceiling_and_matched(tmp_path):
    x = tone(dbfs=3.0)
    a, b = tmp_path / "a.wav", tmp_path / "b.wav"
    wavfile.write(a, 48000, x.astype(np.float32))
    wavfile.write(b, 48000, (x * 10 ** (-1 / 20)).astype(np.float32))
    key_path = render([a, b], [measure(a), measure(b)], tmp_path / "blind")
    copies = [measure(tmp_path / "blind" / name) for name in json.loads(key_path.read_text())]
    assert all(c["true_peak_dbtp"] <= -0.9 for c in copies)
    assert abs(copies[0]["integrated_lufs"] - copies[1]["integrated_lufs"]) <= 0.1
