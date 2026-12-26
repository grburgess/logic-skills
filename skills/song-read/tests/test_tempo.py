"""Tempo search, half/double decision, edge guard, beatless input."""
import numpy as np
import pytest

from conftest import write
from songread import tempo
from songread.song import analyze


def test_four_floor_tempo_and_downbeat(four_floor_song):
    g = four_floor_song["grid"]
    assert abs(g["bpm"] - 128) < 0.05
    assert abs(g["downbeats"][0] - 0.25) < 0.02
    assert abs(g["bar1_s"] - 0.25) < 0.02
    assert g["steady_beat"] and not g["ambiguous"]
    assert g["check"]["verdict"] == "ok"
    rel = {c["relation"] for c in g["candidates"]}
    assert {"best", "x2", "x1/2"} <= rel                 # the best and its double and half, with scores
    assert all("score" in c for c in g["candidates"])


def test_half_time_is_ambiguous_with_both_candidates(half_time):
    """Kick on 1 and 3 only: 70 and 140 both fit. The guard must say so, not pick one silently."""
    g = analyze(half_time)["grid"]
    bpms = [c["bpm"] for c in g["candidates"]]
    assert g["ambiguous"] is True
    assert any(abs(b - 70) < 0.1 for b in bpms) and any(abs(b - 140) < 0.1 for b in bpms)
    assert min(abs(g["bpm"] - 70), abs(g["bpm"] - 140)) < 0.1     # the grid uses one of the two


def test_tempo_outside_range_offers_the_credible_tempo_inside(too_fast):
    """The evidence walks to 230 (past the edge); 115 inside the range carries the onsets on its sixteenths, so the
    read is ambiguous with a grid on 115 and asks about the candidates, not about 'outside 60-200'."""
    doc = analyze(too_fast)
    g = doc["grid"]
    assert any(abs(c["bpm"] - 230) < 0.1 for c in g["candidates"])   # the evidence walked to 230 ...
    assert "edge" in g["decision"]                                     # ... which the guard refuses
    assert g["decision"].startswith("the grid uses 115") and "asks 115 or" in g["decision"]   # says what the grid does
    assert g["ambiguous"] and abs(g["bpm"] - 115) < 0.1 and g["beats"]
    q = [u["question"] for u in doc["unknowns"] if "BPM?" in u["question"]]
    assert q and "115" in q[0] and "230" in q[0] and "outside" not in q[0]


def test_outside_question_only_without_a_credible_tempo_inside(too_fast, monkeypatch):
    from songread import grid
    monkeypatch.setattr(grid, "in_range_candidates", lambda *a, **k: [])
    doc = analyze(too_fast)
    g = doc["grid"]
    assert g["bpm"] is None and g["steady_beat"] and not g["ambiguous"]
    assert any("outside" in u["question"] for u in doc["unknowns"])
    assert doc["bars"] and doc["bars"][1]["start"] == 2.0               # 2-s blocks without a grid


def test_in_range_candidates_need_onsets_on_their_sixteenths():
    from songread.grid import in_range_candidates
    P = 60 / 120
    on_grid = np.arange(0, 60, P / 2)
    rng = np.random.default_rng(0)
    smeared = np.sort(rng.uniform(0, 60, 240))

    def get(bpm, relation=None):
        return dict(bpm=bpm, phase=0.0, score=1.0)

    cands = [dict(bpm=240.0), dict(bpm=60.0)]                         # both have 120 as their prior octave
    peaks = [(80.0, 0.6)]
    ons = lambda t: {"kick": (t, np.ones(len(t)))}
    got = in_range_candidates(get, cands, peaks, ons(on_grid), 4)
    assert got[0]["bpm"] == 120.0 and got[0]["sharpness"] > 0.9       # 120 first; 160 (80's octave) only if credible
    assert in_range_candidates(get, cands, peaks, ons(smeared), 4) == []


def test_on_edge():
    assert tempo.on_edge(60.3) and tempo.on_edge(199.6) and tempo.on_edge(230)
    assert not tempo.on_edge(60.5) and not tempo.on_edge(128)


@pytest.mark.parametrize("colour", ["white", "pink"])
def test_noise_has_no_steady_beat(colour, tmp_path):
    rng = np.random.default_rng(3)
    x = rng.standard_normal(44100 * 30)
    if colour == "pink":
        f = np.fft.rfft(x)
        f[1:] /= np.sqrt(np.arange(1, len(f)))
        x = np.fft.irfft(f)
    p = write(tmp_path / f"{colour}.wav", (0.5 * x / np.abs(x).max()).astype(np.float32))
    doc = analyze(p)
    assert doc["grid"]["bpm"] is None and doc["grid"]["steady_beat"] is False
    assert any("steady beat" in u["what"] for u in doc["unknowns"])
    assert len(doc["bars"]) == 15 and len(doc["strength"]) == 15   # 2-second blocks


def test_given_bpm_and_first_beat(four_floor):
    g = analyze(four_floor, bpm=128.0, first_beat=0.25)["grid"]
    assert g["source"] == "given" and g["bpm"] == 128.0
    assert abs(g["bar1_s"] - 0.25) < 0.002 and g["check"]["verdict"] == "ok"


def test_grid_scores_vectorised_matches_direct():
    rng = np.random.default_rng(0)
    o, ofps, dur = rng.random(20000), 22050 / 32, 20000 / (22050 / 32)
    s, ph = tempo.grid_scores(o, ofps, dur, np.array([97.3]), 0.004)
    assert abs(s[0] - tempo.comb_at(o, ofps, dur, 60 / 97.3, ph[0])) < 1e-9


# --- the prior-octave decision (1.3) -------------------------------------------------------------------------------

def _cand(bpm, score=1.0, **ev):
    e = dict(onbeat=None, half=0.0, kick_ioi_beats=None, backbeat=None, hats_per_beat=None, repetition=None)
    return dict(bpm=bpm, score=score, phase=0.0, evidence=dict(e, **ev))


def _getter(cands):
    def get(bpm):
        return min(cands, key=lambda c: abs(np.log2(c["bpm"] / bpm)))
    return get


def test_prior_octave_is_the_one_nearest_120():
    assert tempo.prior_octave(65.0) == 130.0 and tempo.prior_octave(75.0) == 150.0
    assert tempo.prior_octave(52.5) == 105.0 and tempo.prior_octave(168.0) == 168.0
    assert tempo.prior_octave(250.0) == 125.0


def test_no_evidence_takes_the_prior_octave_not_the_comb_best():
    """The comb favours the slowest octave (its best phase picks the stronger of two interleaved beats). With no
    drum evidence either way the read is the octave nearest 120, and it is not a question."""
    get = _getter([_cand(32.5, 0.82), _cand(65.0, 0.80), _cand(130.0, 0.58), _cand(260.0, 0.3)])
    chosen, amb, alt, reason, _ = tempo.decide(get, 65.0)
    assert chosen["bpm"] == 130.0 and not amb and alt is None


def test_split_evidence_against_the_prior_octave_is_a_question():
    """A kick on every beat at 80 (= kicks on 1 and 3 at 160) and nothing for 160: ambiguous, the grid uses 160."""
    get = _getter([_cand(40.0), _cand(80.0, 1.6, kick_ioi_beats=1.0), _cand(160.0, 1.1, kick_ioi_beats=2.0), _cand(320.0, 0.7)])
    chosen, amb, alt, _, _ = tempo.decide(get, 80.0)
    assert chosen["bpm"] == 160.0 and amb and alt["bpm"] == 80.0


def test_votes_ignore_mid_beats_and_hats_denser_than_sixteenths():
    slow, fast = _cand(105.0, half=0.9, hats_per_beat=5.0), _cand(210.0)
    assert tempo.votes(slow, fast) == ([], [])
    slow = _cand(60.0, half=0.9, hats_per_beat=4.0)
    assert len(tempo.votes(slow, _cand(120.0))[1]) == 1          # sixteenths at 60 = eighths at 120


# --- downbeat parity (1.3) -----------------------------------------------------------------------------------------

def test_backbeat_parity_only_from_an_evident_backbeat():
    from songread.grid import backbeat_parity
    P = 0.5
    beats = P * np.arange(64)
    two_four = beats[1::2]                                       # snares on beats 2 and 4 (odd indices)
    assert backbeat_parity(two_four, beats, 0.0, P) == 1
    three_only = beats[2::4]                                      # half-time feel: a snare on beat 3 alone
    assert backbeat_parity(three_only, beats, 0.0, P) is None


def _bar_env(n_beats, P, ph, bars=1, fps=100):
    """An envelope whose level toggles every `bars` bars on the beats of phase ph."""
    t = np.arange(int(n_beats * P * fps) + fps) / fps
    bi = np.floor(t / P).astype(int)
    return np.where(((bi - ph) // (4 * bars)) % 2 == 0, 1.0, 0.3)


def test_strong_hats_on_one_and_three_do_not_move_the_mix_downbeat():
    """Mix only: the downbeat is where the energy changes (phase 0); strong hats on beats 1 and 3 used to set a
    backbeat parity that ruled phase 0 out."""
    from songread.grid import fit_grid
    P, nb = 0.5, 128
    beats = P * np.arange(nb)
    envs = {k: _bar_env(nb, P, 0) for k in ("low", "mid", "high")}
    ons = {"kick": (beats[0::4], np.ones(nb // 4)), "snare": (np.zeros(0), np.zeros(0)),
           "hat": (beats[0::2], np.ones(nb // 2))}
    o = np.zeros(int(nb * P * 22050 / 32) + 100)
    g, _ = fit_grid(o, 22050 / 32, nb * P, ons, envs, bpm=120.0, stems=False)
    assert abs(g["downbeats"][0] - 0.0) < 0.01


def test_stems_downbeat_uses_an_evident_backbeat():
    """Stems: three stems change every 2 bars on beat 4, one every bar on beat 1, so the energy change points at
    beat 4; snares on 2 and 4 rule the odd phases out and the downbeat is beat 1."""
    from songread.grid import fit_grid
    P, nb = 0.5, 128
    beats = P * np.arange(nb)
    envs = {k: _bar_env(nb, P, 3, bars=2) for k in ("bass", "drums", "other")} | {"vocals": _bar_env(nb, P, 0)}
    ons = {"kick": (beats[0::2], np.ones(nb // 2)), "snare": (beats[1::2], np.ones(nb // 2)),
           "hat": (np.zeros(0), np.zeros(0))}
    o = np.zeros(int(nb * P * 22050 / 32) + 100)
    from songread import grid
    change = grid.beat_change([envs[k] for k in ("bass", "drums", "vocals", "other")], beats, nb * P)
    _, sc = grid.bar_phase(change, 4)
    assert sc[3] > sc[0]                                          # the energy alone would pick beat 4
    g, _ = fit_grid(o, 22050 / 32, nb * P, ons, envs, bpm=120.0, stems=True)
    assert abs(g["downbeats"][0] - 0.0) < 0.01


# --- downbeat confidence (2.1) -------------------------------------------------------------------------------------

def _jitter(env, P=0.5, seed=0, fps=100):
    """The envelope with its level varied +-20 % from beat to beat (real bars never repeat exactly)."""
    beat = np.arange(len(env)) // int(P * fps)
    return env * np.random.default_rng(seed).uniform(0.8, 1.2, beat[-1] + 1)[beat]


def _grid_from_envs(envs, nb=128, P=0.5):
    from songread.grid import fit_grid
    beats = P * np.arange(nb)
    ons = {"kick": (beats[0::4], np.ones(nb // 4)), "snare": (np.zeros(0), np.zeros(0)), "hat": (np.zeros(0), np.zeros(0))}
    o = np.zeros(int(nb * P * 22050 / 32) + 100)
    return fit_grid(o, 22050 / 32, nb * P, ons, envs, bpm=120.0, stems=False)


def test_clear_bar_phase_is_not_flagged():
    """Every band changes every bar on beat 1: the bar phase wins by far, no downbeat question."""
    P, nb = 0.5, 128
    g, unknowns = _grid_from_envs({k: _jitter(_bar_env(nb, P, 0), P, seed) for seed, k in enumerate(("low", "mid", "high"))})
    assert g["check"]["verdict"] == "ok" and not g["ambiguous"]
    assert g["downbeat_flagged"] is False and g["downbeat_margin"] > 3
    assert not any("bar 1" in u["question"] for u in unknowns)


def test_unclear_bar_phase_is_flagged_with_both_times():
    """The low band changes every bar on beat 1, the mid band is the same envelope two beats later, the high band is
    flat: beats 1 and 3 change equally, so bar 1 is flagged and the question names the chosen time and the runner-up,
    two beats apart."""
    P, nb = 0.5, 128
    low = _jitter(_bar_env(nb, P, 0), P)
    g, unknowns = _grid_from_envs({"low": low, "mid": np.roll(low, int(2 * P * 100)), "high": np.ones(len(low))})
    assert g["downbeat_flagged"] is True and g["downbeat_margin"] < 0.3
    q = [u["question"] for u in unknowns if u["what"].startswith("downbeat uncertain")]
    assert len(q) == 1
    other = g["bar1_s"] + 2 * P
    assert f"Is bar 1 at {g['bar1_s']:.2f} s or 2 beats later at {other:.2f} s" in q[0]


def test_given_first_beat_is_never_flagged():
    from songread.grid import fit_grid
    P, nb = 0.5, 128
    beats = P * np.arange(nb)
    envs = {"low": _bar_env(nb, P, 0), "mid": _bar_env(nb, P, 2), "high": np.ones(nb * 50 + 100)}
    ons = {"kick": (beats[0::4], np.ones(nb // 4)), "snare": (np.zeros(0), np.zeros(0)), "hat": (np.zeros(0), np.zeros(0))}
    g, _ = fit_grid(np.zeros(int(nb * P * 22050 / 32) + 100), 22050 / 32, nb * P, ons, envs, bpm=120.0, first_beat=0.0)
    assert g["downbeat_flagged"] is False
