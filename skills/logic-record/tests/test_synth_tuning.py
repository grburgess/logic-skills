"""synth_check.py: planted drift, against vibrato, detune, tracking and transposition."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]
from synth_case import Case, make  # noqa: E402


class Tuning(Case):
    def test_planted_drifts(self):
        for i, planted in enumerate([0, 7, 12, 20, 30, -15, -30]):
            with self.subTest(planted):
                t = self.take(drift=planted, seed=i)["tuning"]
                self.assertAlmostEqual(t["drift_cents"], planted, delta=5)
                self.assertEqual(t["drifts"], planted != 0)

    def test_vibrato_and_detune_are_not_drift(self):
        for kw in ({"vibrato": 15}, {"vibrato": 40}, {"detune": 8}, {"detune": 20}):
            for part in ({}, {"step": 2.0, "length": 0.9}):
                with self.subTest((kw, part)):
                    self.assertFalse(self.take(part=part, **kw)["tuning"].get("drifts", False))

    def test_drift_under_vibrato_and_detune(self):
        for kw in ({"detune": 8}, {"vibrato": 10}):
            with self.subTest(kw):
                t = self.take(drift=25, part={"step": 2.0, "length": 0.9, "bars": 16}, **kw)["tuning"]
                if t["drift_cents"] is None:  # may say that vibrato hides it, never something wrong
                    self.assertIn("vibrato", kw)
                    self.assertFalse(t["drifts"])
                else:
                    self.assertAlmostEqual(t["drift_cents"], 25, delta=5)

    def test_tracking_error_is_not_drift(self):
        t = self.take(tracking=10)["tuning"]
        self.assertAlmostEqual(t["tracking_cents_per_octave"], 10, delta=2)
        self.assertFalse(t["drifts"])

    def test_octave_switch(self):
        for shift in (-12, 12):
            t = self.take(transpose=shift, drift=15, part={"step": 1.0})["tuning"]
            self.assertEqual(t["transposed_semitones"], shift)
            self.assertAlmostEqual(t["drift_cents"], 15, delta=5)

    def test_one_loose_note(self):
        r = self.take(loose={20: 30})
        self.assertEqual([e["where"] for e in r["edits"]], ["bar 3 beat 3.1"])


if __name__ == "__main__":
    unittest.main()
