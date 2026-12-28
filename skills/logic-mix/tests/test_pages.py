"""Checks of the song-read page on made-up audio and a made-up song.json. ffmpeg encodes; no browser."""
import copy
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from pages import ASSETS, energy, main, plain, say, song_read_data, step  # noqa: E402

SR, SECONDS = 44100, 8
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def write_wav(path, quiet_from=SECONDS):
    t = np.arange(SR * SECONDS) / SR
    x = 0.4 * np.sin(2 * np.pi * 60 * t) * (t < 4) + 0.3 * np.sin(2 * np.pi * 800 * t) * (t >= 4)
    x *= t < quiet_from
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def song(audio=None):
    def section(i, start, role, loud):
        return {"index": i, "start_s": start, "end_s": start + 4, "start_bar": 2 * i + 1, "end_bar": 2 * i + 2,
                "role": role, "loudness_rel": loud, "density": 6.0, "brightness": -3.0, "low_end": 0.5, "vocal": None,
                "direction": "rising", "power_change": 0.2, "repeats_section": None}
    sha = hashlib.sha256(audio.read_bytes()).hexdigest() if audio else "0" * 64
    return {"input": {"path": "made-up.wav", "sha256": sha, "duration_s": SECONDS},
            "grid": {"bpm": 120.0, "bar1_s": 0.0, "ambiguous": False, "downbeat_flagged": False,
                     "check": {"verdict": "ok"}, "phrase_check": {"verdict": "ok", "offset_bars": 0}},
            "sections": [section(0, 0, "intro", 0.5), section(1, 4, "peak", 1.0)],
            "bars": [{"bar": i + 1, "start": 2.0 * i} for i in range(4)],
            "strength": [{"bar": i + 1, "power": i / 3} for i in range(4)], "unknowns": []}


def text(data):
    return json.dumps(data)


def test_confirmed_grid_is_stated_plainly():
    data = song_read_data(song())
    assert data["tempo"] == "120 BPM" and data["questions"] == []
    assert data["sections"][1]["bars"] == "bars 3 to 4"
    assert "not confirmed" not in text(data)
    assert "The loudest section" in data["sections"][1]["facts"]
    assert "3 dB darker than the song’s typical bar" in data["sections"][0]["facts"]


@pytest.mark.parametrize("change", [
    lambda s: s["grid"].update(downbeat_flagged=True),
    lambda s: s["grid"].update(ambiguous=True),
    lambda s: s["grid"]["check"].update(verdict="suspect"),
    lambda s: s["grid"]["phrase_check"].update(verdict="flagged"),
    lambda s: s["unknowns"].append({"what": "w", "question": "Is bar 1 right?"}),
])
def test_flagged_values_are_never_facts(change):
    doc = song()
    change(doc)
    data = song_read_data(doc)
    assert data["tempo"] == "about 120 BPM, not confirmed"
    assert all(s["bars"].endswith(", estimated") for s in data["sections"])
    assert all(s["time"].startswith("about ") for s in data["sections"])
    assert "Roughly 6 hits per bar (estimate)" in data["sections"][0]["facts"]
    assert data["summary"].startswith("About 2 sections") and "looks like" in data["summary"]
    assert data["unsure"]


def test_no_grid_means_no_bar_numbers():
    doc = song()
    doc["grid"].update(bpm=None, bar1_s=None, check=None, phrase_check=None, downbeat_flagged=None)
    data = song_read_data(doc)
    assert data["tempo"] == "no steady tempo found"
    assert [s["bars"] for s in data["sections"]] == ["", ""]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("page")
    audio = tmp / "made-up.wav"
    write_wav(audio)
    doc = song(audio)
    doc["unknowns"] = [{"what": "w", "question": "Is </script> bar 1?"}]
    (tmp / "song.json").write_text(json.dumps(doc))
    args = ["song-read", "--song", str(tmp / "song.json"), "--audio", str(audio), "--out", str(tmp / "out"),
            "--title", "<b>made up"]
    main(args)
    return tmp, args, (tmp / "out" / "index.html").read_text()


def payload(page):
    return json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S)[1])


def test_page_stands_alone(built):
    tmp, _, page = built
    assert (tmp / "out" / "audio" / "song.m4a").stat().st_size > 1000
    assert not re.search(r"https?:|@import|url\((?!data:|#)|AudioContext|\{\{", page)
    assert "font/woff2;base64," in page and "<b>made up" not in page
    assert payload(page)["questions"][0]["original"] == "Is </script> bar 1? (w)"


def test_energy_follows_the_audio(built):
    env = payload(built[2])["env"]
    low, mid, high = (np.array(env[k]) for k in ("low", "mid", "high"))
    half = len(low) // 2
    assert low[:half - 2].mean() > 80 and low[half + 2:].mean() < 5
    assert mid[half + 2:].mean() > 80 and mid[2:half - 2].mean() < 5
    assert high[2:-2].mean() < 5


def test_never_overwrites(built):
    tmp, args, page = built
    with pytest.raises(SystemExit, match="already exists"):
        main(args)
    assert (tmp / "out" / "index.html").read_text() == page


def test_refuses_other_audio(built, tmp_path):
    tmp, args, _ = built
    doc = copy.deepcopy(json.loads((tmp / "song.json").read_text()))
    doc["input"]["sha256"] = "1" * 64
    (tmp_path / "song.json").write_text(json.dumps(doc))
    with pytest.raises(SystemExit, match="not the audio"):
        main(["song-read", "--song", str(tmp_path / "song.json"), "--audio", args[4], "--out", str(tmp_path / "out")])
    assert not (tmp_path / "out").exists()


def test_repeat_is_hedged_when_the_grid_is_suspect():
    doc = song()
    doc["sections"][1]["repeats_section"] = 0
    doc["grid"]["check"]["verdict"] = "suspect"
    assert "Probably sounds like section 1 again" in song_read_data(doc)["sections"][1]["facts"]


def test_silence_is_silence_not_a_section():
    doc = song()
    doc["sections"][1]["repeats_section"] = 0
    doc["grid"]["bpm"] = 480                                     # half-second bars: what is left is two of them
    data = song_read_data(doc, [[5.0, 8.0]])                     # the second section is mostly silent
    assert [s["role"] for s in data["sections"]] == ["intro", "peak", "silence"]
    tail, quiet = data["sections"][1:]
    assert tail["end"] == 5.0 and tail["bars"] == "bars 3 to 3" and not any("%" in f for f in tail["facts"])
    assert (quiet["start"], quiet["end"], quiet["bars"], quiet["n"]) == (5.0, 8.0, "", None)
    assert not re.search(r"%|dB|hits|loud", " ".join(quiet["facts"]))
    assert "silent from 0:05 to 0:08" in data["summary"]
    assert all(v == 0 for a, b, v in data["power"] if a >= 5) and data["power"][-1][1] == 8.0
    gone = song_read_data(doc, [[4.0, 8.0]])["sections"]
    assert [s["role"] for s in gone] == ["intro", "silence"]


def test_silence_is_found_in_the_audio(tmp_path):
    write_wav(tmp_path / "a.wav", quiet_from=5)
    found = energy(tmp_path / "a.wav")
    assert found["silences"] == [[5.0, 8.0]]
    write_wav(tmp_path / "b.wav")
    assert energy(tmp_path / "b.wav")["silences"] == []


@pytest.mark.parametrize("what, question", [
    ("grid check suspect: kick IOI peak 0.620 beats; kick phases smeared", "Or give --bpm and --first-beat."),
    ("downbeat uncertain: bar phase wins by 0.1", "Is bar 1 at 1.20 s or one beat later at 1.70 s (or on another beat)?"),
    ("phrase start uncertain: changes", "Does the first phrase start at bar 1 (1.20 s) or one bar later (3.20 s)?"),
    ("half/double undecided (x); the grid uses 90", "Is the beat 90 or 180 BPM?"),
    ("tempo unresolved: walk; by onsets on sixteenths", "Give the tempo with --bpm."),
    ("no steady beat: pulse clarity 1.1", "If so, give its tempo with --bpm."),
    ("no beat grid: 2-second blocks", "Give the tempo with --bpm (and --first-beat)."),
    ("something new: IOI", "Run it with --bpm."),
])
def test_questions_are_in_plain_words(what, question):
    said = plain({"what": what, "question": question})
    assert not re.search(r"--|IOI|phase|sixteenth|clarity|grid uses", said["question"] + said["why"])
    assert said["original"] == f"{question} ({what})"
    for time in re.findall(r"(\d+)\.\d+ s", question):
        assert f"0:0{time}" in said["question"]
    if "90 or 180" in question:
        assert "90 or 180" in said["question"]


def test_colours_and_fonts_come_from_the_theme():
    for name in ("song-read.js", "record.js", "song-read.html"):
        found = re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|Michroma|Menlo|Helvetica|vec3\(\.\d{3}",
                           (ASSETS / name).read_text())
        assert found == [], name


PROBE = """<!doctype html><iframe id="f" src="index.html" width="WIDE" height="HIGH" style="border:0"></iframe>
<pre id="probe"></pre><script>
f.onload = () => setTimeout(() => {
  const d = f.contentDocument, all = s => [...d.querySelectorAll(s)], box = e => e.getBoundingClientRect();
  const main = box(d.querySelector('main')), bar = box(d.querySelector('.player'));
  const plots = all('.plot').map(box);
  const focus = d.activeElement.tagName, curve = box(d.getElementById('power'));
  const over = all('#powerplot *').filter(e => !e.closest('svg') && /loud|quiet/.test(e.textContent)).length;
  const clipped = all('#blocks button').flatMap(b => [...b.querySelectorAll('small, em, span')].filter(e => {
    const r = box(e), limit = Math.min(box(b).right, ...all('#blocks [data-role=silence]').filter(q => q !== b && box(q).left > box(b).left).map(q => box(q).left));
    return r.width && (r.right > limit + 0.5 || r.bottom > box(b).bottom + 0.5);
  })).length;
  d.querySelector('.player button').dispatchEvent(new f.contentWindow.KeyboardEvent('keydown', {key: 'PageDown', bubbles: true, cancelable: true}));
  // the pointer half way along the timeline, then gone again
  const line = d.getElementById('timeline'), across = box(d.getElementById('blocks'));
  const read = () => d.getElementById('stereo').textContent;
  line.dispatchEvent(new f.contentWindow.PointerEvent('pointermove', {bubbles: true, clientX: across.left + across.width / 2}));
  const pointed = read();
  line.dispatchEvent(new f.contentWindow.PointerEvent('pointerleave'));
  probe.textContent = JSON.stringify({pointed, focus, over, clipped, scrolled: d.querySelector('main').scrollTop,
    ask: f.contentWindow.getComputedStyle(d.getElementById('ask')).display,
    covered: main.bottom - bar.top, playerBottom: bar.bottom,
    shapeBottom: box(d.getElementById('high')).bottom, fold: bar.top,
    wide: d.querySelector('main').scrollWidth - WIDE,
    crossed: all('.lane > span').map(box).filter(l => plots.some(p => l.top < p.bottom - 1 && l.bottom > p.top + 1)).length,
    patch: all('#blocks small').map(e => f.contentWindow.getComputedStyle(e).backgroundColor),
    plots: plots.length, stereo: d.getElementById('stereo').textContent, keys: all('#key button').map(b => b.innerText)});
}, 300);
</script>"""


def look(folder, width, height):
    """The built page in headless Chrome at a given size; what the probe measured."""
    harness = folder / f"probe-{width}.html"
    harness.write_text(PROBE.replace("WIDE", str(width)).replace("HIGH", str(height)))
    run = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--no-first-run", "--allow-file-access-from-files",
                          f"--user-data-dir={folder / 'profile'}", "--window-size=1600,1100", "--virtual-time-budget=5000",
                          "--dump-dom", harness.as_uri()], capture_output=True, text=True, timeout=60)
    return json.loads(html.unescape(re.search(r'<pre id="probe">(.*?)</pre>', run.stdout, re.S)[1]))


@pytest.mark.skipif(not CHROME.exists(), reason="Google Chrome is not installed: the layout is not checked")
def test_layout_in_a_browser(built, tmp_path):
    tmp, args, _ = built
    wide, phone = look(tmp / "out", 1440, 900), look(tmp / "out", 390, 844)
    for seen, height in ((wide, 900), (phone, 844)):
        assert seen["ask"] != "none" and seen["covered"] <= 0.5 and seen["playerBottom"] <= height + 0.5
        assert seen["wide"] <= 0 and seen["crossed"] == 0 and seen["plots"] == 5
        assert len(seen["keys"]) == 2 and "0:04–0:08" in seen["keys"][1] and "bars 3–4?" in seen["keys"][1]
        assert set(seen["patch"]) == {"rgba(0, 0, 0, 0)"}             # the bar numbers on a block can be read
        assert "file is mono" in seen["stereo"]
    assert wide["shapeBottom"] <= wide["fold"]
    for seen in (wide, phone):                                       # keys scroll before any click, labels fit
        assert seen["focus"] == "MAIN" and seen["scrolled"] > 0
        assert seen["clipped"] == 0 and seen["over"] == 0
    tight = json.loads((tmp_path / "song.json").read_text()) if (tmp_path / "song.json").exists() else song(tmp / "made-up.wav")
    tight["sections"][0].update(end_s=0.3, loudness_rel=0.1)
    tight["sections"][1].update(start_s=0.3)
    (tmp_path / "tight.json").write_text(json.dumps(tight))
    main(["song-read", "--song", str(tmp_path / "tight.json"), "--audio", args[4], "--out", str(tmp_path / "tight")])
    assert look(tmp_path / "tight", 390, 844)["clipped"] == 0
    (tmp_path / "song.json").write_text(json.dumps(song(tmp / "made-up.wav")))
    main(["song-read", "--song", str(tmp_path / "song.json"), "--audio", args[4], "--out", str(tmp_path / "clean")])
    assert look(tmp_path / "clean", 1440, 900)["ask"] == "none"


def test_a_scrap_left_by_silence_is_not_a_section():
    doc = song()                                                 # 2-second bars: the 1 s left of section 2 is under one
    data = song_read_data(doc, [[5.0, 8.0]])
    assert [s["role"] for s in data["sections"]] == ["intro", "silence"]
    assert data["sections"][0]["end"] == 5.0 and data["sections"][0]["time"] == "0:00 to 0:05"
    assert data["summary"].startswith("1 section.")
    assert data["sections"][0]["bars"] == "bars 1 to 3"          # the times and the bars say the same


def test_tempo_is_rounded():
    doc = song()
    doc["grid"]["bpm"] = 120.018
    assert song_read_data(doc)["tempo"] == "120 BPM"


def test_out_of_phase_stereo_is_not_silence(tmp_path):
    t = np.arange(SR * SECONDS) / SR
    left = (0.3 * np.sin(2 * np.pi * 800 * t) * 32767).astype("<i2")
    with wave.open(str(tmp_path / "wide.wav"), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes(np.column_stack([left, -left]).astype("<i2").tobytes())
    found = energy(tmp_path / "wide.wav")
    assert found["silences"] == [] and np.mean(found["mid"]) > 80


def write_stretches(path, hard=False):
    """Noise, 4 s each: the same both sides, unrelated, inverted, panned left, silent."""
    rng = np.random.default_rng(1)
    a, b = rng.normal(0, 0.1, (2, SR * 4))
    pairs = [(a, a), (a, b), (a, -a), (a, a * (0 if hard else 0.3)), (a * 0, a * 0)]
    x = np.concatenate([np.column_stack(p) for p in pairs])
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def test_stereo_is_read_per_band(tmp_path):
    write_stretches(tmp_path / "s.wav")
    stereo = energy(tmp_path / "s.wav")["stereo"]
    assert not stereo["mono"] and stereo["slice"] == 1 and len(stereo["balance"]) == 20
    for name in ("low", "mid", "high"):
        band = stereo["bands"][name]
        said = [None if i is None else stereo["words"][i] for i in band["said"]]
        same, loose, against, left, gone = (slice(k + 1, k + 3) for k in range(0, 20, 4))   # away from the joins
        assert band["phase"][same] == [100, 100] and band["width"][same] == [0, 0]
        assert said[same] == ["near mono, holds up in mono"] * 2
        assert all(abs(v) < 20 for v in band["phase"][loose]) and all(38 < v < 62 for v in band["width"][loose])
        assert said[loose] == ["wide, loosely related"] * 2
        assert band["phase"][against] == [-100, -100] and band["width"][against] == [100, 100]
        assert said[against] == ["wide, cancels in mono"] * 2
        assert band["kind"][same] == [0, 0] and band["kind"][loose] == [1, 1] and band["kind"][against] == [2, 2]
        assert band["phase"][left] == [100, 100] and band["width"][left] == [0, 0]      # one source is not width
        assert said[left] == ["panned left, holds up in mono"] * 2
        assert band["phase"][gone] == band["width"][gone] == [None, None] and said[gone] == ["silent"] * 2
    assert stereo["balance"][1] == 0 and abs(stereo["balance"][5]) < 1
    assert 10 < stereo["balance"][13] < 11 and stereo["balance"][17] is None
    assert stereo["trouble"] == [{"says": says, "spans": [[8, 12]]} for says in
                                 ("Low end cancels in mono", "Mids cancel in mono", "Highs cancel in mono")]


def test_one_side_only_has_nothing_to_cancel(tmp_path):
    write_stretches(tmp_path / "h.wav", hard=True)
    stereo = energy(tmp_path / "h.wav")["stereo"]
    for band in stereo["bands"].values():
        assert band["phase"][13] == 100 and band["width"][13] == 0
        assert stereo["words"][band["said"][13]] == "panned left, holds up in mono"
    assert stereo["balance"][13] == 24


@pytest.mark.parametrize("phase, words, kind", [
    (0.5, "holds up in mono", 0), (0.49, "loosely related", 1), (-0.1, "loosely related", 1), (-0.2, "loosely related", 1),
    (-0.21, "partly cancels in mono", 2), (-0.51, "cancels in mono", 2),
])
def test_colour_and_words_share_their_thresholds(phase, words, kind):
    assert say(phase, 0.3) == f"wide, {words}" and step(phase) == kind


def write_pairs(path, *stretches):
    """4 s of noise per stretch: (level, correlation between the sides)."""
    rng = np.random.default_rng(2)
    parts = []
    for level, c in stretches:
        a, b = rng.normal(0, 0.1 * level, (2, SR * 4))
        parts.append(np.column_stack([a, c * a + np.sqrt(1 - c * c) * b]))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((np.clip(np.concatenate(parts), -1, 1) * 32767).astype("<i2").tobytes())


def test_barely_negative_and_near_silent_are_not_trouble(tmp_path):
    write_pairs(tmp_path / "p.wav", (1, 0.9), (1, -0.08), (0.025, -1), (1, 0.9))
    found = energy(tmp_path / "p.wav")["stereo"]
    assert found["trouble"] == [] and found["bands"]["high"]["kind"][9] == 2         # drawn as it is, not reported


def test_a_source_on_the_right_reads_right(tmp_path):
    t = np.arange(SR * SECONDS) / SR
    a = 0.3 * np.sin(2 * np.pi * 800 * t) * 32767
    with wave.open(str(tmp_path / "r.wav"), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes(np.column_stack([0.3 * a, a]).astype("<i2").tobytes())
    found = energy(tmp_path / "r.wav")["stereo"]
    assert found["words"][found["bands"]["mid"]["said"][3]] == "panned right, holds up in mono"


def test_a_mono_file_says_so(tmp_path):
    write_wav(tmp_path / "a.wav")
    assert energy(tmp_path / "a.wav")["stereo"] == {"mono": True}


@pytest.mark.skipif(not CHROME.exists(), reason="Google Chrome is not installed: the layout is not checked")
def test_the_stereo_strips_in_a_browser(tmp_path):
    write_stretches(tmp_path / "s.wav")
    doc = song(tmp_path / "s.wav")
    doc["input"]["duration_s"] = 20
    doc["sections"][0].update(end_s=8)
    doc["sections"][1].update(start_s=8, end_s=16)
    doc["bars"] = [{"bar": i + 1, "start": 4.0 * i} for i in range(4)]
    (tmp_path / "song.json").write_text(json.dumps(doc))
    main(["song-read", "--song", str(tmp_path / "song.json"), "--audio", str(tmp_path / "s.wav"), "--out", str(tmp_path / "out")])
    for width, height in ((1440, 900), (390, 844)):
        seen = look(tmp_path / "out", width, height)
        assert seen["plots"] == 9 and seen["wide"] <= 0 and seen["crossed"] == 0 and seen["covered"] <= 0.5
        assert "low: near mono, holds up in mono" in seen["stereo"] and "balance: centred" in seen["stereo"]
        assert "low: wide, cancels in mono" in seen["pointed"]      # 10 s of 20: the inverted stretch
        assert "Low end cancels in mono from 0:08 to 0:12" in seen["stereo"]
        if width == 1440:
            assert seen["shapeBottom"] <= seen["fold"]
