"""The user's own words for sections (C9). `word` records a pair (word, one section of one bank song) in
<bank>/<id>/words.jsonl; `fit` rebuilds <bank>/vocabulary.json from all pairs (local: the user's words never go in the
repo, whose references/vocabulary.json is an empty template). song.md may use a word for a section only when the word
rests on at least MIN_SONGS songs and the section matches its pattern."""
import json
from datetime import date
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "references" / "vocabulary.json"
FEATURES = ("loudness_rel", "low_end", "brightness", "density", "vocal", "power_change")
MIN_SONGS = 3
WIDEN = 0.10
ABOUT = ("The user's own words for sections (local, never in the repo). word: the word; pattern: per song.json section feature, [min, max] over "
         "the sections it was said of, widened 10 %; songs: bank ids it rests on; quotes: the user's words. song.md "
         "uses a word only with 3 or more songs and a section inside every range of its pattern.")


def learned(bank=None):
    """<bank>/vocabulary.json, where `fit` writes."""
    from .bank import bank_path
    return Path(bank or bank_path()) / "vocabulary.json"


def load(path=None):
    """The entries of path; by default the bank's learned vocabulary, else the repo's empty template."""
    if path is None:
        path = learned() if learned().exists() else TEMPLATE
    path = Path(path)
    return json.loads(path.read_text())["words"] if path.exists() else []


def matches(section, entry):
    """True when every feature of the pattern is present in the section and inside its range."""
    pat = entry["pattern"]
    return bool(pat) and all(section.get(k) is not None and lo <= section[k] <= hi for k, (lo, hi) in pat.items())


def word_for(section, words):
    """The word for a section: an entry resting on at least MIN_SONGS songs whose pattern the section matches."""
    hits = [w for w in words if len(set(w["songs"])) >= MIN_SONGS and matches(section, w)]
    return min(hits, key=lambda w: w["word"])["word"] if hits else None


def record(song_id, word, index, quote, bank=None, audio=None):
    """Append one pair to <bank>/<id>/words.jsonl with the section's numbers from the song's cached read. A song not
    yet in the bank needs its audio (bank.add_song)."""
    from .bank import add_song, bank_path, load_truth
    from .evaluate import cached_or_run
    bank = bank or bank_path()
    add_song(song_id, audio, bank)
    truth = load_truth(song_id, bank)
    doc, _ = cached_or_run(song_id, truth, bank)
    sec = next((s for s in doc["sections"] if s["index"] == index), None)
    if sec is None:
        raise SystemExit(f"{song_id} has no section {index}; it has 1-{len(doc['sections'])}")
    line = dict(date=date.today().isoformat(), word=word.strip().lower(), song=song_id, section=index,
                features={k: sec[k] for k in FEATURES}, quote=quote)
    with (bank / song_id / "words.jsonl").open("a") as f:
        f.write(json.dumps(line) + "\n")
    return line


def pairs(bank):
    out = []
    for p in sorted(Path(bank).glob("*/words.jsonl")):
        out += [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
    return out


def fit(bank=None, path=None):
    """Rebuild <bank>/vocabulary.json (or path) from every recorded pair: per feature min / max over the matched
    sections, widened 10 %."""
    from .bank import bank_path
    bank = bank or bank_path()
    by_word = {}
    for p in pairs(bank):
        by_word.setdefault(p["word"], []).append(p)
    words = []
    for w, ps in sorted(by_word.items()):
        pattern = {}
        for k in FEATURES:
            xs = [p["features"][k] for p in ps]
            if any(x is None for x in xs):
                continue
            lo, hi = min(xs), max(xs)
            pad = WIDEN * (hi - lo)
            pattern[k] = [round(lo - pad, 4), round(hi + pad, 4)]
        words.append(dict(word=w, pattern=pattern, songs=sorted({p["song"] for p in ps}), quotes=[p["quote"] for p in ps]))
    Path(path or learned(bank)).write_text(json.dumps(dict(about=ABOUT, words=words), indent=1) + "\n")
    return words
