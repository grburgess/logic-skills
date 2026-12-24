"""Stereo Pan strips name their pan slider "stereo pan" (seen live 2026-12-22)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import logic_ax


class Fake:
    def control(self, strip, description):
        return strip.get(description)


def test_finds_either_pan_control():
    assert logic_ax.pan_control(Fake(), {"pan": 1}) == (1, "pan")
    assert logic_ax.pan_control(Fake(), {"stereo pan": 2}) == (2, "stereo pan")
    assert logic_ax.pan_control(Fake(), {}) == (None, None)
