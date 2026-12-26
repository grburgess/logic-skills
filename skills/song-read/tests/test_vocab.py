"""The user's words for sections: recorded pairs, fitted patterns, and the 3-song rule in song.md."""
import json

import pytest

from songread import songmd, vocab
from test_bank import bank, make_truth, put  # noqa: F401  (bank is a fixture)


def pair(song, doc, i, word="crash"):
    s = next(x for x in doc["sections"] if x["index"] == i)
    return dict(word=word, song=song, section=i, features={k: s[k] for k in vocab.FEATURES}, quote="that bit is a crash")


def write_pairs(bank, doc, songs, i=1):
    for song in songs:
        folder = bank / song
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "words.jsonl").write_text(json.dumps(pair(song, doc, i)) + "\n")


def lines(doc, words):
    return songmd.render(doc, words)


def test_word_on_two_songs_never_appears(four_floor_song, bank, tmp_path):
    write_pairs(bank, four_floor_song, ["a", "b"])
    words = vocab.fit(bank, tmp_path / "v.json")
    assert words[0]["songs"] == ["a", "b"]
    assert "crash" not in lines(four_floor_song, words)


def test_word_on_three_songs_matches_only_its_pattern(four_floor_song, bank, tmp_path):
    secs = four_floor_song["sections"]
    assert len(secs) >= 2
    write_pairs(bank, four_floor_song, ["a", "b", "c"], i=1)
    words = vocab.fit(bank, tmp_path / "v.json")
    pat = words[0]["pattern"]
    assert set(pat) <= set(vocab.FEATURES) and "loudness_rel" in pat
    named = [s["index"] for s in secs if vocab.word_for(s, words) == "crash"]
    other = [s for s in secs if s["index"] != 1 and not vocab.matches(s, words[0])]
    assert 1 in named
    assert other, "the synthetic song needs a section outside the pattern"
    text = lines(four_floor_song, words)
    assert text.count('("crash")') == len(named)
    assert all(vocab.word_for(s, words) is None for s in other)


def test_fit_widens_ten_percent(bank, tmp_path):
    for song, v in (("a", 0.2), ("b", 0.6), ("c", 0.4)):
        (bank / song).mkdir(parents=True)
        f = {k: None for k in vocab.FEATURES} | {"loudness_rel": v}
        (bank / song / "words.jsonl").write_text(json.dumps(dict(word="hush", song=song, section=1, features=f, quote="q")) + "\n")
    (e,) = vocab.fit(bank, tmp_path / "v.json")
    assert e["word"] == "hush" and e["pattern"] == {"loudness_rel": [0.16, 0.64]}


def test_shipped_vocabulary_has_no_user_words():
    assert vocab.load(vocab.TEMPLATE) == []


def test_fit_writes_to_the_bank_and_load_reads_it_first(four_floor_song, bank):
    assert vocab.load() == []                                      # no learned words yet: the empty template
    write_pairs(bank, four_floor_song, ["a", "b", "c"])
    vocab.fit()
    assert (bank / "vocabulary.json").exists() and vocab.load()[0]["word"] == "crash"
    assert vocab.load(vocab.TEMPLATE) == []                        # the repo's file is untouched


def test_word_for_a_song_not_in_the_bank_needs_its_audio(four_floor, bank):
    with pytest.raises(SystemExit, match="give --audio"):
        vocab.record("fresh", "crash", 1, "q", bank)
    line = vocab.record("fresh", "crash", 1, "that is a crash", bank, audio=str(four_floor))
    assert line["song"] == "fresh" and (bank / "fresh" / "truth.json").exists()


def test_record_writes_the_pair(four_floor, four_floor_song, bank):
    put(bank, make_truth(four_floor, "syn"))
    line = vocab.record("syn", "Crash", 1, "that is a crash", bank)
    assert line["word"] == "crash" and set(line["features"]) == set(vocab.FEATURES)
    assert json.loads((bank / "syn" / "words.jsonl").read_text()) == line
    with pytest.raises(SystemExit):
        vocab.record("syn", "crash", 99, "q", bank)
