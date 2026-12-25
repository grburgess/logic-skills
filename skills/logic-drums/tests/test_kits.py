"""The kits as they are on this Mac. The expected notes come from Apple's mapping picture and the user's own LinnDrum pads."""
import re
from pathlib import Path

import pytest
from make_song import kits

import drum_part
import preview

installed = pytest.mark.skipif(not kits.MACHINE.is_dir(), reason="Logic's sound library is not on this computer")


@installed
def test_motown_notes():
    kit = kits.load("motown")
    wanted = {"kick": 36, "rim": 37, "snare": 38, "clap": 39, "rimshot": 40, "hat": 42, "hat_foot": 44, "hat_open": 46,
              "tom_low": 43, "tom_mid": 47, "tom_high": 48, "crash": 49, "crash2": 57, "ride": 51, "ride_bell": 53,
              "tamb": 54, "cowbell": 56, "shaker": 70}
    assert kit.acoustic and {lane: kit.note(lane) for lane in wanted} == wanted


@installed
def test_linndrum_notes():
    kit = kits.load("LinnDrum")
    wanted = {"kick": 36, "kick2": 53, "snare": 38, "snare2": 40, "rim": 37, "clap": 39, "hat": 42, "hat_foot": 44,
              "hat_open": 46, "tom_low": 41, "tom_mid": 43, "tom_high": 45, "crash": 49, "ride": 51, "cowbell": 50,
              "shaker": 54, "tamb": 56, "conga_low": 47, "conga_high": 48}
    assert not kit.acoustic and {lane: kit.note(lane) for lane in wanted} == wanted


@installed
def test_soft_and_loud_hits_use_other_samples_and_the_open_hat_is_open():
    kit = kits.load("motown")
    assert kit.zone("snare", 20) != kit.zone("snare", 120)
    after = lambda lane: abs(preview.one_shot(kit.zone(lane, 90), 0)[:, 9000:12000]).max()  # 0.2 to 0.27 s
    assert after("hat_open") > 5 * after("hat")


@installed
def test_a_lane_the_kit_does_not_have_is_missing():
    assert "clap" not in kits.load("Hardwired").lanes and "rim" not in kits.load("Overdrive Bump").lanes


def test_unknown_kit_is_said():
    with pytest.raises(SystemExit, match='no kit "Nonsense"'):
        kits.load("Nonsense")


@installed
def test_the_example_in_the_designers_instructions_is_a_valid_part():
    text = (Path(__file__).resolve().parents[3] / "agents/drum-designer.md").read_text()
    part = drum_part.read(re.search(r"```\n(idea:.*?)```", text, re.S)[1])
    named = re.findall(r"^- `(motown|linndrum)`.*?: (.+)$", text, re.M)
    assert len(part.hits) == 2 and len(named) == 2
    for kit, lanes in named:
        assert set(lanes.split()) == set(kits.load(kit).lanes)
