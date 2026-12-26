"""Truth bank, matcher, scoring, eval and corrections: synthetic songs, the bank in a tmp folder."""
import json
import os
from pathlib import Path

import pytest

from songread import bank as bk
from songread import scoring as sc
from songread.evaluate import cached_or_run, predicted_sections, run, score

BAR = 4 * 60 / 128      # 1.875 s
BAR1 = 0.25


def src(key="x"):
    return dict(file="data/audio.json", key=key)


def make_truth(wav, song_id="syn", held_out=False, bpm=128.0, sections=(0.0, 8, 16, 24), decision=None):
    secs = [dict(name=f"s{i}", start_s=round(BAR1 + (b * BAR if b else 0) if b else 0.0, 4), musical=True, source=src(), date="2026-12-01", note="")
            for i, b in enumerate(sections)]
    return dict(id=song_id, stems=None, held_out=held_out, sections=secs,
                audio=dict(path=str(wav), sha256=bk._sha256(wav), note="synthetic"),
                tempo=dict(bpm=bpm, steady_beat=True, decision=decision, source=src("bpm"), date="2026-12-01"),
                first_downbeat_s=dict(value=BAR1, source=src("bar0"), date="2026-12-01"))


@pytest.fixture
def bank(tmp_path, monkeypatch):
    monkeypatch.setenv("SONG_READ_BANK", str(tmp_path / "bank"))
    return tmp_path / "bank"


def put(bank, truth):
    folder = bank / truth["id"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "truth.json").write_text(json.dumps(truth))
    return folder


def fake_doc(truth, bpm=None, bar1=None, sections=None, ambiguous=False):
    t = truth["tempo"]
    return dict(input=dict(duration_s=60.0), grid=dict(
        bpm=bpm if bpm is not None else t["bpm"], steady_beat=t["steady_beat"], ambiguous=ambiguous, beats=[0.1],
        bar1_s=bar1 if bar1 is not None else (truth["first_downbeat_s"] or {}).get("value")),
        **({"sections": sections} if sections is not None else {}))


# ---- matcher ----------------------------------------------------------------------------------------------

def test_match_exact():
    assert len(sc.match([10.0, 20.0], [10.0, 20.0], 0.0)) == 2


def test_match_one_bar_edge():
    assert len(sc.match([10.0], [10.0 + BAR], BAR)) == 1
    assert sc.match([10.0], [10.0 + BAR + 0.01], BAR) == []


def test_match_is_one_to_one():
    pairs = sc.match([10.0], [9.9, 10.2], 2.0)
    assert pairs == [(10.0, 9.9)]                       # the nearer wins; the other prediction matches nothing
    r = sc.prf([10.0], [9.9, 10.2], 2.0)
    assert r["tp"] == 1 and r["p"] == 0.5 and r["r"] == 1.0


def test_baseline_every_eight_bars():
    b = sc.baseline(BAR1, BAR, 60.0)
    assert b[0] == BAR1 and abs(b[1] - (BAR1 + 8 * BAR)) < 1e-9 and b[-1] < 60.0
    assert sc.baseline(0.0, BAR, 40.0)[0] == pytest.approx(8 * BAR)   # bar 1 at the song start is not a boundary


# ---- scoring ------------------------------------------------------------------------------------------------

def test_null_control_truth_against_itself(four_floor):
    t = make_truth(four_floor)
    pred = [s["start_s"] for s in t["sections"]]
    row = score(t, fake_doc(t, sections=[dict(start=p) for p in pred]))
    assert row["tempo"] == "pass" and row["downbeat_ok"]
    assert row["sections"]["f1"] == 1.0 and row["sections"]["p"] == 1.0 and row["sections"]["r"] == 1.0


def test_truth_shifted_one_bar_reports_the_bar_number_off_by_one(four_floor):
    from songread.evaluate import table
    t = make_truth(four_floor)
    shifted = [s["start_s"] + BAR for s in t["sections"][1:]]       # exactly one bar late, bar 1 too
    row = score(t, fake_doc(t, bar1=BAR1 + BAR, sections=shifted))
    assert row["tempo"] == "pass"
    assert row["downbeat_ok"]                                       # modulo one bar the shift is invisible...
    assert row["bar_off"] == 1                                      # ...as a bar position it is not
    assert any("bar number off by +1 bar" in l for l in table([row]))
    assert score(t, fake_doc(t, bar1=BAR1 - BAR + 60))["bar_off"] == 31   # absolute, not wrapped


def test_truth_shifted_two_bars_drops_sections(four_floor):
    t = make_truth(four_floor)
    shifted = [s["start_s"] + 2 * BAR for s in t["sections"][1:]]   # two bars off: outside the one-bar window
    assert score(t, fake_doc(t, sections=shifted))["sections"]["f1"] == 0.0


def test_truth_tempo_doubled_is_octave_error(four_floor):
    t = make_truth(four_floor, bpm=256.0)
    row = score(t, fake_doc(t, bpm=128.0))
    assert row["tempo"] == "octave"


def test_recorded_x2_decision_makes_half_fit_pass(four_floor):
    t = make_truth(four_floor, bpm=130.0, decision=dict(kind="x2", text="double-time"))
    assert score(t, fake_doc(t, bpm=65.0))["tempo"] == "pass"


def test_flagged_and_confident_wrong(four_floor):
    t = make_truth(four_floor)
    assert score(t, fake_doc(t, bpm=100.0, ambiguous=True))["tempo"] == "flagged"
    assert score(t, fake_doc(t, bpm=100.0))["tempo"] == "wrong"


def test_beatless_truth_passes_only_without_steady_beat(four_floor):
    t = make_truth(four_floor)
    t["tempo"].update(bpm=None, steady_beat=False)
    t["first_downbeat_s"] = None
    doc = fake_doc(t, bpm=100.0)
    doc["grid"].update(steady_beat=False, bpm=None)
    assert score(t, doc)["tempo"] == "pass"
    doc["grid"].update(steady_beat=True, bpm=100.0)
    assert score(t, doc)["tempo"] == "wrong"


def test_downbeat_is_modulo_one_bar(four_floor):
    t = make_truth(four_floor)
    assert score(t, fake_doc(t, bar1=BAR1 + 3 * BAR + 0.03))["downbeat_ok"]
    assert not score(t, fake_doc(t, bar1=BAR1 + 0.05))["downbeat_ok"]


def test_no_sections_yet(four_floor):
    t = make_truth(four_floor)
    assert score(t, fake_doc(t))["sections"] is None and predicted_sections(fake_doc(t)) is None


def test_excluded_boundary_is_counted_with_reason(four_floor):
    t = make_truth(four_floor)
    t["sections"][2].update(musical=False, note="a spoken cut, not musical")
    row = score(t, fake_doc(t))
    assert row["n_truth"] == 2 and "not musical" in row["excluded"][0]


# ---- bank: eval, held out, corrections, seed, path ---------------------------------------------------------

def test_eval_reads_and_reuses(four_floor, bank, capsys):
    put(bank, make_truth(four_floor))
    rows, held, ledger = run()
    assert rows[0]["tempo"] == "pass" and rows[0]["downbeat_ok"] and rows[0]["fresh"] and not held
    assert rows[0]["sections"]["n_pred"] >= 1           # the read proposes sections
    rows2, _, _ = run()
    assert not rows2[0]["fresh"]                        # the cached read is reused, not rewritten
    assert len(list((bank / "syn" / "out").glob("song*.json"))) == 1
    assert "sections (song-read), pooled over 1 songs" in capsys.readouterr().out


def test_held_out_refused_without_flag(four_floor, bank, capsys):
    put(bank, make_truth(four_floor, held_out=True))
    rows, held, ledger = run()
    out = capsys.readouterr().out
    assert not rows and not held and any("held out" in l for l in ledger)
    assert "HELD-OUT" not in out and "128.000" not in out
    rows, held, _ = run(include_held_out=True)
    assert held and held[0]["tempo"] == "pass"


def test_correction_applied_on_top_of_truth(four_floor, bank):
    folder = put(bank, make_truth(four_floor))
    bk.correct("syn", "sections", str(BAR1 + 8 * BAR), "50.0", "logic-mix", "moved")
    bk.correct("syn", "tempo", "128", "64", "logic-mix", "half")
    lines = (folder / "corrections.jsonl").read_text().splitlines()
    assert len(lines) == 2 and set(json.loads(lines[0])) == {"date", "field", "was", "now", "by", "note"}
    t = bk.load_truth("syn", bank)
    starts = [round(s["start_s"], 3) for s in t["sections"]]
    assert 50.0 in starts and round(BAR1 + 8 * BAR, 3) not in starts and t["tempo"]["bpm"] == 64.0


def test_correction_values_must_be_numbers(four_floor, bank):
    put(bank, make_truth(four_floor))
    for was, now in (("abc", "50.0"), ("12", "soon"), ("true", "1"), ("[1]", "2"), ("NaN", "1")):
        with pytest.raises(SystemExit, match="must be a number"):
            bk.correct("syn", "sections", was, now, "logic-mix", "x")
    with pytest.raises(SystemExit, match="--now must be a number"):
        bk.correct("syn", "tempo", "128", "null", "logic-mix", "x")      # a tempo correction needs a tempo
    line = bk.correct("syn", "sections", "null", "12.5", "logic-mix", "added")
    assert line["was"] is None and line["now"] == 12.5
    assert len((bank / "syn" / "corrections.jsonl").read_text().splitlines()) == 1   # refused ones wrote nothing


def test_downbeat_tally_counts_songs_without_a_grid_as_misses(four_floor):
    from songread.evaluate import table
    t = make_truth(four_floor)
    hit = score(t, fake_doc(t))
    nogrid = score(t, dict(fake_doc(t), grid=dict(bpm=None, steady_beat=True, ambiguous=False, beats=[], bar1_s=None)))
    beatless = dict(hit, bpm_truth=None, downbeat_ok=None, downbeat_scored=False)
    assert nogrid["downbeat_ok"] is None
    line = next(l for l in table([hit, nogrid, beatless]) if l.startswith("first downbeat"))
    assert "1 of 2 songs with a known bar 1" in line


def test_invalid_truth_rejected(four_floor, bank):
    t = make_truth(four_floor)
    del t["tempo"]["source"]
    put(bank, t)
    with pytest.raises(Exception):
        bk.load_truth("syn", bank)


def test_seed_list_is_written_once_from_the_template(bank):
    with pytest.raises(SystemExit, match="from the template"):
        bk.seed(bank=bank)
    assert json.loads((bank / "seed.json").read_text())["songs"] == {}
    with pytest.raises(SystemExit, match="lists no songs"):
        bk.seed(bank=bank)


def test_seed_refuses_to_overwrite(bank, tmp_path):
    videos = tmp_path / "videos"
    p = videos / "proj"
    bank.mkdir(parents=True)
    (bank / "seed.json").write_text(json.dumps(dict(about="", videos=str(videos), songs=dict(
        syn=dict(project="proj", audio="audio/track.wav", held_out=False, stems=None)))))
    (p / "data").mkdir(parents=True)
    (p / "analysis").mkdir()
    (p / "audio").mkdir()
    import numpy as np, soundfile as sf
    sf.write(str(p / "audio" / "track.wav"), np.zeros(4410, dtype="float32"), 44100)
    (p / "analysis" / "common.py").write_text('AUDIO = PROJECT / "audio" / "track.wav"\n')
    (p / "data" / "audio.json").write_text(json.dumps(dict(bpm=130.0, bar0=1.0, duration=10.0, sections=[dict(name="a", start=0.0), dict(name="b", start=5.0)])))
    with pytest.raises(SystemExit, match="not usable as truth"):      # files written today are refused
        bk.seed(["syn"], bank=bank)
    for f in p.rglob("*.*"):
        os.utime(f, (1793000000, 1793000000))                          # 2026-10-26
    bk.seed(["syn"], bank=bank)
    t = bk.load_truth("syn", bank)
    assert t["tempo"]["bpm"] == 130.0 and t["sections"][1]["source"]["key"] == "sections[1].start" and t["tempo"]["date"] < bk.CUTOFF
    with pytest.raises(SystemExit):
        bk.seed(["syn"], bank=bank)
    bk.seed(["syn"], bank=bank, force=True)
    with pytest.raises(SystemExit, match="not in"):
        bk.seed(["other"], bank=bank)


def test_bank_path_is_outside_the_repo(monkeypatch):
    monkeypatch.delenv("SONG_READ_BANK", raising=False)
    path = bk.bank_path()
    assert bk.REPO not in path.parents and path != bk.REPO and path == Path.home() / ".claude" / "song-read" / "bank"
    monkeypatch.setenv("SONG_READ_BANK", str(bk.REPO / "skills" / "bank"))
    with pytest.raises(SystemExit):
        bk.bank_path()


def test_eval_counts_unflagged_downbeat_misses(four_floor):
    from songread.evaluate import table
    t = make_truth(four_floor)
    flagged_miss = score(t, fake_doc(t, bar1=BAR1 + 0.3))
    flagged_miss["downbeat_flagged"] = True
    silent_miss = score(t, fake_doc(t, bar1=BAR1 + 0.3))
    hit = score(t, fake_doc(t))
    assert silent_miss["downbeat_flagged"] is None and not silent_miss["downbeat_ok"]
    lines = table([flagged_miss, silent_miss, hit])
    assert "flagged" in lines[0]
    line = next(l for l in lines if l.startswith("unflagged songs"))
    assert "> 40 ms: 1 (target 0)" in line and "flagged on 1 misses and 0 correct songs" in line


# ---- corrections: what --was means (2.4) ---------------------------------------------------------------------

B8, B16 = BAR1 + 8 * BAR, BAR1 + 16 * BAR


def starts(bank):
    return [round(s["start_s"], 3) for s in bk.load_truth("syn", bank)["sections"]]


def test_was_moves_the_nearest_boundary_within_one_bar(four_floor, bank):
    put(bank, make_truth(four_floor))
    out = bk.correct("syn", "sections", str(B8 + 0.6), str(B8 + 0.5), "music-to-film", "the drop is a beat later")
    assert "moved the boundary" in out["effect"]
    s = starts(bank)
    assert round(B8 + 0.5, 3) in s and round(B8, 3) not in s and len(s) == 4      # moved, never both
    moved = next(x for x in bk.load_truth("syn", bank)["sections"] if abs(x["start_s"] - (B8 + 0.5)) < 1e-6)
    assert moved["source"] == dict(file="corrections.jsonl", key="music-to-film") and moved["note"] == "the drop is a beat later"
    assert bk.confirmed(moved) and moved["date"]


def test_was_picks_the_nearer_of_two(four_floor, bank):
    put(bank, make_truth(four_floor, sections=(0.0, 8, 9, 24)))
    bk.correct("syn", "sections", str(BAR1 + 8.6 * BAR), str(BAR1 + 8.7 * BAR), "logic-mix", "q")
    s = starts(bank)
    assert round(BAR1 + 8 * BAR, 3) in s and round(BAR1 + 9 * BAR, 3) not in s and round(BAR1 + 8.7 * BAR, 3) in s


def test_was_with_no_boundary_near_adds_and_says_so(four_floor, bank):
    put(bank, make_truth(four_floor))
    out = bk.correct("syn", "sections", str(B8 + 1.5 * BAR), "20.0", "logic-mix", "q")
    assert "added a boundary at 20 s" in out["effect"] and "no boundary within one bar" in out["effect"]
    assert len(starts(bank)) == 5 and round(B8, 3) in starts(bank)


def test_was_null_adds_and_now_null_removes(four_floor, bank):
    put(bank, make_truth(four_floor))
    assert "added" in bk.correct("syn", "sections", "null", "20.0", "logic-mix", "q")["effect"]
    assert 20.0 in starts(bank)
    out = bk.correct("syn", "sections", str(B16 - 0.3), "null", "logic-mix", "no change there")
    assert "removed the boundary" in out["effect"] and round(B16, 3) not in starts(bank) and len(starts(bank)) == 4
    with pytest.raises(SystemExit, match="nothing to remove"):
        bk.correct("syn", "sections", "5.0", "null", "logic-mix", "q")
    with pytest.raises(SystemExit, match="both be null"):
        bk.correct("syn", "sections", "null", "null", "logic-mix", "q")
    assert len((bank / "syn" / "corrections.jsonl").read_text().splitlines()) == 2


# ---- corrections for a song not in the bank (2.4) ------------------------------------------------------------

def test_new_song_needs_audio(bank):
    with pytest.raises(SystemExit, match="give --audio"):
        bk.correct("new", "tempo", "null", "120", "logic-mix", "q")
    with pytest.raises(SystemExit, match="letters, digits"):
        bk.correct("../new", "tempo", "null", "120", "logic-mix", "q", audio="x.wav")
    assert not bank.exists() or not any(bank.iterdir())


def test_new_song_starts_unconfirmed_and_corrections_confirm(four_floor, bank, tmp_path, capsys):
    out = bk.correct("new", "tempo", "null", "128", "music-to-film", "it's 128", audio=str(four_floor))
    assert out["effect"] == "tempo 128 BPM"
    folder = bank / "new"
    raw = json.loads((folder / "truth.json").read_text())
    assert raw["audio"] == dict(raw["audio"], path=str(four_floor.resolve()), sha256=bk._sha256(four_floor))
    facts = [raw["tempo"], raw["first_downbeat_s"]] + raw["sections"]
    assert all(f["source"]["file"].startswith("song-read ") and f["source"]["file"].endswith("(unconfirmed)") for f in facts)
    assert list((folder / "out").glob("song.json"))                    # the read the truth came from
    t = bk.load_truth("new", bank)
    assert bk.confirmed(t["tempo"]) and not bk.confirmed(t["first_downbeat_s"])
    secs_read = [s["start_s"] for s in t["sections"] if s["start_s"] > 0.01]
    assert secs_read, "the read proposes boundaries"
    rows, _, ledger = run()
    (row,) = rows
    assert row["tempo"] == "pass" and row["downbeat_ok"] is None and row["bar_off"] is None   # bar 1 unconfirmed
    assert row["sections"] is None and row["n_unconfirmed"] == len(secs_read)            # never scored against itself
    text = capsys.readouterr().out
    assert f"new: truth boundaries {len(secs_read)}, scored 0, excluded {len(secs_read)} ({len(secs_read)} unconfirmed" in text
    bk.correct("new", "sections", str(secs_read[0]), str(secs_read[0]), "music-to-film", "yes, there")   # confirmed as is
    (row,), _, _ = run()
    assert row["n_truth"] == 1 and row["sections"]["tp"] == 1 and row["sections"]["n_pred"] == 1
    assert row["n_pred_unscored"] == len(secs_read) - 1


def test_song_with_no_confirmed_fact_is_skipped_in_the_ledger(four_floor, bank):
    bk.add_song("only-read", str(four_floor), bank)
    rows, held, ledger = run()
    assert not rows and not held
    assert any(l.startswith("skipped only-read: unconfirmed") for l in ledger)


def test_known_song_refuses_other_audio(four_floor, bank, tmp_path):
    put(bank, make_truth(four_floor))
    other = tmp_path / "other.wav"
    other.write_bytes(four_floor.read_bytes() + b"x")
    with pytest.raises(SystemExit, match="use a new id"):
        bk.correct("syn", "tempo", "null", "128", "logic-mix", "q", audio=str(other))
    bk.correct("syn", "tempo", "null", "128", "logic-mix", "q", audio=str(four_floor))


def test_downbeat_correction_sets_bar_1(four_floor, bank):
    put(bank, make_truth(four_floor))
    assert bk.correct("syn", "downbeat", "0.25", "2.125", "logic-mix", "one bar later")["effect"] == "bar 1 at 2.125 s"
    assert bk.load_truth("syn", bank)["first_downbeat_s"]["value"] == 2.125


def test_ledger_lists_what_each_score_rests_on(four_floor, bank, capsys):
    t = make_truth(four_floor)
    t["sections"][2].update(musical=False, note="a spoken cut")
    put(bank, t)
    rows, _, _ = run()
    line = next(l for l in capsys.readouterr().out.splitlines() if l.strip().startswith("syn: truth boundaries"))
    assert "truth boundaries 3, scored 2, excluded 1 (" in line and "a spoken cut" in line
    assert f"predicted {rows[0]['n_pred']}" in line and "bar number off by +0 bars" in line


# ---- privacy: no song names or user words in the repo (2.4) ----------------------------------------------------

def test_repo_holds_no_song_id_from_the_bank():
    import re
    real = Path(bk._folders().SONG_BANK).expanduser()
    ids = sorted({p.name for p in real.iterdir() if p.is_dir()} | set(
        json.loads((real / "seed.json").read_text())["songs"] if (real / "seed.json").exists() else [])) if real.exists() else []
    ids = sorted(set(ids) | {re.sub(r"-p\d+$", "", i) for i in ids})      # a multi-part project's own name too
    skill = Path(bk.__file__).resolve().parents[2]
    files = [f for d in ("references", "scripts", "tests") for f in (skill / d).rglob("*") if f.is_file()
             and f.suffix in (".json", ".md", ".py")] + [skill / "SKILL.md"]
    assert any(f.parent.name == "references" for f in files)
    hits = [(f.name, i) for f in files for i in ids if re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", f.read_text())]
    assert not hits, hits
    assert json.loads(bk.SEED_TEMPLATE.read_text())["songs"] == {}
