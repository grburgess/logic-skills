"""Known-answer tests. Every expected number is worked out by hand in the comments, not by the scripts."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from loudness_plan import LOGIC_MIX, plan, trim  # noqa: E402

SR = 48000
T = np.arange(10 * SR) / SR


def write(path, mono):
    wavfile.write(path, SR, np.column_stack([mono, mono]).astype(np.float32))
    return str(path)


def silence(seconds):
    return np.zeros(int(seconds * SR))


def quiet_mix(seconds=10):
    # quiet tone (about -20 LUFS) with a short -6 dB hit each second, ending in 0.1 s of silence
    t = np.arange(int(seconds * SR)) / SR
    x = 0.1 * np.sin(2 * np.pi * 1000 * t)
    x[(t % 1) < 0.005] *= 5
    x[-SR // 10:] = 0
    return x


def verdict(out):
    return out.stdout.strip().splitlines()[-1]


def run(script, *args):
    return subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *args], capture_output=True, text=True)


def logic_ax():
    spec = importlib.util.spec_from_file_location("logic_ax", LOGIC_MIX / "logic_ax.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_null_plant():
    # C2: gain = -14 - -14 = 0; peak stays -3, under -1; reduction = max(0, 0 + -3 - -1 = -2) = 0; gap = -3 - -14 = 11
    assert plan(-14, -3, -14, -1) == {"gain_db": 0, "reduction_db": 0, "gap_db": 11}


def test_positive_plant():
    # C3: gain = -10 - -14 = +4; peak would be +1; reduction = 1 - -1 = 2; gap = -1 - -10 = 9
    assert plan(-14, -3, -10, -1) == {"gain_db": 4, "reduction_db": 2, "gap_db": 9}


def test_turn_down_needs_no_limiting():
    # gain = -16 - -14 = -2; peak -5; reduction 0; gap = -5 - -16 = 11
    assert plan(-14, -3, -16, -1) == {"gain_db": -2, "reduction_db": 0, "gap_db": 11}


def test_command_line_numbers_and_estimate_warning():
    out = run("loudness_plan.py", "--lufs", "-14", "--peak", "-3", "--target", "-10", "--ceiling", "-1")
    assert out.returncode == 0, out.stderr
    assert "gain needed: +4.00 dB" in out.stdout
    assert "limiter peak reduction: 2.00 dB" in out.stdout
    assert "peak-to-loudness gap: 9.00 dB" in out.stdout
    assert "estimate" in out.stdout
    assert "optimistic under heavy limiting" in out.stdout
    assert "-8.2" in out.stdout and "-9.7" in out.stdout
    assert "Measure again after limiting" in out.stdout


@pytest.mark.parametrize("args", [[], ["--lufs", "-14"], ["x.wav", "--lufs", "-14", "--peak", "-3"]])
def test_command_line_needs_one_source(args):
    assert run("loudness_plan.py", *args, "--target", "-10", "--ceiling", "-1").returncode == 2


@pytest.mark.parametrize("lufs, expected", [
    (-23.41, 8.5),  # -15 - -23.41 = 8.41, nearest half is 8.5
    (-23.4, 8.5),   # 8.4
    (-15, 0),
    (-13.1, -2),    # -1.9: a loud mix is turned down
    (-16.2, 1),     # 1.2
])
def test_trim(lufs, expected):
    assert trim(lufs) == expected


def test_trim_option_splits_the_same_total_gain():
    # gain needed = -12 - -23.41 = 11.41; trim 8.5; left for limiter 1 = 2.91
    args = ["--lufs", "-23.41", "--peak", "-5.94", "--target", "-12", "--ceiling", "-1"]
    with_trim, without = run("loudness_plan.py", *args, "--trim"), run("loudness_plan.py", *args)
    assert with_trim.returncode == 0, with_trim.stderr
    assert "gain needed: +11.41 dB" in with_trim.stdout
    assert "input trim: +8.5 dB" in with_trim.stdout and "our inference" in with_trim.stdout
    assert "gain left after trim: +2.91 dB" in with_trim.stdout
    assert with_trim.stdout.splitlines()[:3] == without.stdout.splitlines()[:3]
    assert "trim" not in without.stdout


def test_measures_a_file(tmp_path):
    # BS.1770: a 1 kHz sine of amplitude 0.1 on both channels is -20 LUFS with a -20 dBTP peak.
    # target -10, ceiling -12: gain +10; peak would be -10; reduction 2; gap = -12 - -10 = -2
    path = write(tmp_path / "sine.wav", 0.1 * np.sin(2 * np.pi * 1000 * T))
    out = run("loudness_plan.py", path, "--target", "-10", "--ceiling", "-12")
    assert out.returncode == 0, out.stderr
    values = {line.split(":")[0]: float(line.split(":")[1].split()[0]) for line in out.stdout.splitlines()[:3]}
    assert values["gain needed"] == pytest.approx(10, abs=0.1)
    assert values["limiter peak reduction"] == pytest.approx(2, abs=0.1)
    assert values["peak-to-loudness gap"] == pytest.approx(-2, abs=0.1)


def test_silent_file_is_refused(tmp_path):
    out = run("loudness_plan.py", write(tmp_path / "silent.wav", 0 * T), "--target", "-10", "--ceiling", "-1")
    assert out.returncode == 1
    assert "silent" in out.stderr


def test_clipped_mix_is_sent_back(tmp_path):
    out = run("check_intake.py", write(tmp_path / "clipped.wav", np.clip(1.5 * np.sin(2 * np.pi * 220 * T), -1, 1)))
    assert out.returncode == 1
    assert "FAIL: " in out.stdout and "clipped samples" in out.stdout
    assert verdict(out) == "FAIL"


def test_heavily_limited_mix_warns_without_failing(tmp_path):
    # flat-topped tones held at half scale: peak and loudness are within a few dB of each other
    tones = sum(np.sin(2 * np.pi * f * T) for f in (110, 277, 523))
    path = write(tmp_path / "limited.wav", 0.5 * np.clip(3 * tones, -1, 1))
    out = run("check_intake.py", path, "--expect-seconds", "10")
    assert out.returncode == 0, out.stdout
    assert "peak-to-loudness gap" in out.stdout and "rule of thumb" in out.stdout
    assert verdict(out) == "PASS WITH WARNINGS"


def test_good_mix_passes_clean(tmp_path):
    out = run("check_intake.py", write(tmp_path / "good.wav", quiet_mix()), "--expect-seconds", "10")
    assert out.returncode == 0, out.stdout
    assert verdict(out) == "PASS"
    assert "WARN" not in out.stdout and "FAIL" not in out.stdout
    assert "codec: pcm_f32le" in out.stdout and "sample rate: 48000 Hz" in out.stdout


def test_missing_length_is_a_warning(tmp_path):
    out = run("check_intake.py", write(tmp_path / "good.wav", quiet_mix()))
    assert out.returncode == 0
    assert "length not checked" in out.stdout
    assert verdict(out) == "PASS WITH WARNINGS"


def test_cut_tail_is_a_warning(tmp_path):
    path = write(tmp_path / "cut.wav", 0.1 * np.sin(2 * np.pi * 1000 * T))
    out = run("check_intake.py", path, "--expect-seconds", "10")
    assert "tail may be cut" in out.stdout
    assert verdict(out) == "PASS WITH WARNINGS"


def test_long_silence_at_both_ends_is_reported(tmp_path):
    # 3 s before and 6 s after 10 s of sound: 19 s, under half silent
    path = write(tmp_path / "padded.wav", np.concatenate([silence(3), quiet_mix(), silence(6)]))
    out = run("check_intake.py", path, "--expect-seconds", "19")
    assert out.returncode == 0, out.stdout
    assert "silence at the start: 3.0 s" in out.stdout
    assert "silence at the end: 6.1 s" in out.stdout  # 6 s plus the 0.1 s inside quiet_mix
    assert verdict(out) == "PASS WITH WARNINGS"


def test_missing_file_fails(tmp_path):
    out = run("check_intake.py", str(tmp_path / "absent.wav"))
    assert out.returncode == 1
    assert "FAIL: " in out.stdout
    assert verdict(out) == "FAIL"


# --- master copy on disk, always with a fake template ---

def fake_template(tmp_path):
    template = tmp_path / "templates" / "master session.logicx"
    (template / "Alternatives").mkdir(parents=True)
    (template / "Alternatives" / "ProjectData").write_text("template data")
    (tmp_path / "mixes").mkdir()
    (tmp_path / "logic").mkdir()
    return template, write(tmp_path / "mixes" / "song mix v1.wav", silence(0.1))


def make_copy(template, mix, version="1", song="song", dest=None):
    dest = dest or template.parents[1] / "logic"  # never the real Music folder
    return run("make_master_copy.py", mix, "--song", song, "--version", version, "--template", str(template),
               "--dest", str(dest), "--work", str(template.parents[1] / "work"))


def test_master_copy_and_record(tmp_path):
    template, mix = fake_template(tmp_path)
    out = make_copy(template, mix)
    assert out.returncode == 0, out.stderr
    folder = (tmp_path / "work").resolve() / "song" / "master v1"
    copy = (tmp_path / "logic").resolve() / "song" / "song - master v1.logicx"
    assert (copy / "Alternatives" / "ProjectData").read_text() == "template data"
    record = json.loads((folder / "copy-record.json").read_text())
    assert record == {"original": str(template.resolve()), "copy": str(copy)}

    # logic-mix's own guard accepts the record, and only for the copy
    check_copy = logic_ax().check_copy
    assert check_copy(folder / "copy-record.json", [str(copy)]) == copy
    with pytest.raises(SystemExit, match="original is open"):
        check_copy(folder / "copy-record.json", [str(template)])


def test_master_copy_never_overwrites(tmp_path):
    template, mix = fake_template(tmp_path)
    assert make_copy(template, mix).returncode == 0
    data = tmp_path / "logic" / "song" / "song - master v1.logicx" / "Alternatives" / "ProjectData"
    data.write_text("the user's work")
    out = make_copy(template, mix)
    assert out.returncode == 1 and "already exists" in out.stderr
    assert data.read_text() == "the user's work"


@pytest.mark.parametrize("missing", ["template", "mix"])
def test_master_copy_needs_template_and_mix(tmp_path, missing):
    template, mix = fake_template(tmp_path)
    if missing == "template":
        template = tmp_path / "none.logicx"
    else:
        mix = str(tmp_path / "mixes" / "none.wav")
    out = make_copy(template, mix)
    assert out.returncode == 1 and "not found" in out.stderr
    assert listing(tmp_path / "logic") == [] and not (tmp_path / "work").exists()


def listing(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


@pytest.mark.parametrize("song", ["a/b", "a\\b", "a:b", "a..b", "..", ".hidden", "../up", "/abs"])
def test_master_copy_refuses_unsafe_song_names(tmp_path, song):
    template, mix = fake_template(tmp_path)
    before = listing(tmp_path)
    out = make_copy(template, mix, song=song)
    assert out.returncode == 1 and "song name" in out.stderr, out.stderr
    assert listing(tmp_path) == before


@pytest.mark.parametrize("sub", [".", "inner"])
def test_master_copy_refuses_a_mix_inside_the_template(tmp_path, sub):
    template, _ = fake_template(tmp_path)
    (template / sub).mkdir(exist_ok=True)
    mix = write(template / sub / "mix.wav", silence(0.1))
    before = listing(tmp_path)
    out = make_copy(template, mix)
    assert out.returncode == 1 and "inside the template" in out.stderr, out.stderr
    assert listing(tmp_path) == before


def test_copy_that_fails_partway_leaves_no_partial_project(tmp_path):
    template, mix = fake_template(tmp_path)
    locked = template / "Alternatives" / "zz-unreadable"
    locked.write_text("x")
    folder = tmp_path / "work" / "song" / "master v1"
    folder.mkdir(parents=True)
    (folder / "digest.md").write_text("earlier file work")
    locked.chmod(0)
    try:
        out = make_copy(template, mix)
    finally:
        locked.chmod(0o600)
    assert out.returncode == 1 and "copy failed" in out.stderr, out.stderr
    assert "Traceback" not in out.stderr
    assert listing(folder) == ["digest.md"] and listing(tmp_path / "logic" / "song") == []
    assert make_copy(template, mix).returncode == 0  # the same N still works


def in_process(monkeypatch, template, mix):
    import make_master_copy
    monkeypatch.setattr(sys, "argv", ["make_master_copy.py", mix, "--song", "song", "--version", "1",
                                      "--template", str(template), "--dest", str(template.parents[1] / "logic"),
                                      "--work", str(template.parents[1] / "work")])
    return make_master_copy


def test_copy_goes_to_a_temporary_name_and_record_is_written_before_rename(tmp_path, monkeypatch):
    template, mix = fake_template(tmp_path)
    module = in_process(monkeypatch, template, mix)
    folder = (tmp_path / "work").resolve() / "song" / "master v1"
    final = (tmp_path / "logic").resolve() / "song" / "song - master v1.logicx"
    seen = {}
    real_rename = Path.rename

    def rename(source, target):
        seen.update(source=source, target=target, record=(folder / "copy-record.json").exists(),
                    final_existed=final.exists())
        return real_rename(source, target)

    monkeypatch.setattr(Path, "rename", rename)
    module.main()
    assert seen["source"].parent == final.parent and seen["source"] != final
    assert seen["target"] == final
    assert seen["record"] and not seen["final_existed"]


def test_failed_rename_removes_only_what_this_run_made(tmp_path, monkeypatch):
    template, mix = fake_template(tmp_path)
    module = in_process(monkeypatch, template, mix)
    other = tmp_path / "logic" / "song" / ".partial-someone-else.logicx"
    other.mkdir(parents=True)

    def rename(source, target):
        raise OSError("disk trouble")

    monkeypatch.setattr(Path, "rename", rename)
    with pytest.raises(SystemExit, match="copy failed"):
        module.main()
    assert listing(other.parent) == [other.name]
    assert (template / "Alternatives" / "ProjectData").read_text() == "template data"


# --- destination of the master folder ---

def test_default_folders(tmp_path, monkeypatch):
    import make_master_copy
    folders = make_master_copy.folders
    assert folders.PROJECTS == Path.home() / "Music/Logic" and folders.WORK == Path.home() / "logic-work"
    template, mix = fake_template(tmp_path)
    monkeypatch.setattr(folders, "PROJECTS", tmp_path / "logic")  # stand-ins for the real folders
    monkeypatch.setattr(folders, "WORK", tmp_path / "work")
    monkeypatch.setattr(sys, "argv", ["make_master_copy.py", mix, "--song", "song", "--version", "1",
                                      "--template", str(template)])
    make_master_copy.main()
    assert listing(tmp_path / "logic")[:2] == ["song", "song/song - master v1.logicx"]
    assert listing(tmp_path / "work") == ["song", "song/master v1", "song/master v1/copy-record.json"]


def test_a_throwaway_master_stays_out_of_the_logic_folder(tmp_path):
    template, mix = fake_template(tmp_path)
    assert make_copy(template, mix, song="throwaway").returncode == 0
    assert listing(tmp_path / "logic") == []
    folder = tmp_path / "work" / "throwaway" / "throwaway - master v1"
    assert (folder / "throwaway - master v1.logicx").is_dir() and (folder / "copy-record.json").is_file()


def test_mix_is_left_alone_and_nothing_is_made_beside_it(tmp_path):
    template, mix = fake_template(tmp_path)
    before = Path(mix).read_bytes()
    assert make_copy(template, mix).returncode == 0
    assert Path(mix).read_bytes() == before
    assert listing(tmp_path / "mixes") == ["song mix v1.wav"]


@pytest.mark.parametrize("dest, message", [("none", "destination folder not found"),
                                           ("templates/master session.logicx/Alternatives", "inside the template")])
def test_master_copy_refuses_a_bad_destination(tmp_path, dest, message):
    template, mix = fake_template(tmp_path)
    before = listing(tmp_path)
    out = make_copy(template, mix, dest=tmp_path / dest)
    assert out.returncode == 1 and message in out.stderr, out.stderr
    assert listing(tmp_path) == before


def test_master_copy_refuses_a_master_folder_that_links_into_the_template(tmp_path):
    template, mix = fake_template(tmp_path)
    (tmp_path / "logic" / "song").symlink_to(template / "Alternatives")
    out = make_copy(template, mix)
    assert out.returncode == 1 and "inside the template" in out.stderr, out.stderr
    assert listing(template) == ["Alternatives", "Alternatives/ProjectData"]


def test_an_existing_record_is_never_replaced(tmp_path):
    template, mix = fake_template(tmp_path)
    folder = tmp_path / "work" / "song" / "master v1"
    folder.mkdir(parents=True)
    (folder / "copy-record.json").write_text("earlier record")
    out = make_copy(template, mix)
    assert out.returncode == 1 and "already exists" in out.stderr
    assert listing(folder) == ["copy-record.json"]
    assert (folder / "copy-record.json").read_text() == "earlier record"


# --- delivering the approved file ---

def deliver(final, dest, song="song"):
    return run("deliver_master.py", str(final), "--song", song, "--dest", str(dest))


def test_delivery_never_overwrites_and_adds_a_version(tmp_path):
    dest = tmp_path / "master"
    dest.mkdir()
    final = tmp_path / "final.wav"
    for content, name in [(b"one", "song_master.wav"), (b"two", "song_master_v2.wav"),
                          (b"three", "song_master_v3.wav")]:
        final.write_bytes(content)
        out = deliver(final, dest)
        assert out.returncode == 0, out.stderr
        assert out.stdout.strip() == f"delivered: {(dest / name).resolve()}"
    assert [(p.name, p.read_bytes()) for p in sorted(dest.iterdir())] == [
        ("song_master.wav", b"one"), ("song_master_v2.wav", b"two"), ("song_master_v3.wav", b"three")]
    assert final.read_bytes() == b"three"


def test_delivery_does_not_write_through_a_dangling_link(tmp_path):
    dest = tmp_path / "master"
    dest.mkdir()
    (dest / "song_master.wav").symlink_to(tmp_path / "elsewhere.wav")
    final = tmp_path / "final.wav"
    final.write_bytes(b"new")
    assert deliver(final, dest).returncode == 0
    assert not (tmp_path / "elsewhere.wav").exists()
    assert (dest / "song_master_v2.wav").read_bytes() == b"new"


@pytest.mark.parametrize("case, message", [("song", "song name"), ("file", "not found"), ("dest", "not found")])
def test_delivery_refuses_bad_input(tmp_path, case, message):
    dest = tmp_path / "master"
    dest.mkdir()
    final = tmp_path / "final.wav"
    final.write_bytes(b"x")
    out = deliver(tmp_path / "none.wav" if case == "file" else final,
                  tmp_path / "none" if case == "dest" else dest,
                  song="../up" if case == "song" else "song")
    assert out.returncode == 1 and message in out.stderr, out.stderr
    assert listing(dest) == []


def test_side_mid_by_section(tmp_path):
    # left = tone, right = 0: mid = side = tone / 2, so side/mid = 0 dB in all 8 sections.
    # left = right: no side at all, printed as "none"
    tone = 0.1 * np.sin(2 * np.pi * 1000 * T)
    wide = tmp_path / "wide.wav"
    wavfile.write(wide, SR, np.column_stack([tone, 0 * tone]).astype(np.float32))
    out = run("side_mid.py", str(wide), write(tmp_path / "mono.wav", tone))
    assert out.returncode == 0, out.stderr
    rows = [line.split() for line in out.stdout.strip().splitlines()[1:]]
    assert len(rows) == 8
    assert [row[0] for row in rows][:3] == ["0.0", "1.2", "2.5"]  # 10 s in 8 slices of 1.25 s
    assert all(row[1] == "0.0" and row[2] == "none" for row in rows)
