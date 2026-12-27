"""synth_check.py: silent, dead, doubled, clipped and quiet inputs."""
import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]
from synth_case import Case, make  # noqa: E402


class Input(Case):
    def problems(self, x, notes=None):
        return " | ".join(self.run_on(x, notes)["input"]["problems"])

    def setUp(self):
        super().setUp()
        self.notes = make.part()
        self.good = make.play(self.notes)

    def test_good_mono(self):
        for shape in ("saw", "square", "sine"):
            with self.subTest(shape):
                self.assertEqual(self.problems(make.play(self.notes, shape=shape), self.notes), "")

    def test_silent(self):
        self.assertIn("silent", self.problems(np.random.default_rng(1).normal(size=make.RATE * 5) * 1e-5))
        self.assertIn("silent", self.problems(np.zeros(make.RATE * 5), self.notes))

    def test_dead_side(self):
        hiss = np.random.default_rng(1).normal(size=len(self.good)) * 1e-5
        self.assertIn("dead right", self.problems([self.good, hiss], self.notes))
        self.assertIn("dead left", self.problems([hiss, self.good], self.notes))

    def test_same_on_both_sides(self):
        self.assertIn("same signal", self.problems([self.good, self.good], self.notes))

    def test_a_faint_difference_between_the_sides_is_not_stereo(self):
        """A finished mono synth in a stereo file had sides that differed by 39 dB less than the sound."""
        other = make.play(make.part(pitches=[41, 46, 38]))
        other = np.resize(other, len(self.good)) * np.sqrt(np.mean(self.good ** 2) / np.mean(other ** 2))
        self.assertIn("same signal", self.problems([self.good, self.good + other * 10 ** (-39 / 20)], self.notes))
        for db in (-25, -10, 0):
            with self.subTest(db):
                self.assertIn("true stereo", self.problems([self.good, self.good + other * 10 ** (db / 20)], self.notes))

    def test_doubled(self):
        self.notes = make.part(pitches=[36, 43, 39, 48, 41, 46, 38, 44])
        for lag in (3, 8, 15, 23, 37, 50):
            for shape in ("saw", "square"):
                with self.subTest((lag, shape)):
                    x = make.play(self.notes, shape=shape, seed=lag)
                    k = lag * make.RATE // 1000
                    r = self.run_on(x + 0.8 * np.r_[np.zeros(k), x[:-k]], self.notes)
                    self.assertIn("twice", " ".join(r["input"]["problems"]))
                    self.assertAlmostEqual(r["echo"]["lag_ms"], lag, delta=0.5)

    def test_chords_of_the_riff_are_not_doubled(self):
        for pitches in ([72, 76, 79, 84, 91], [36, 43, 48, 52, 55], [48, 60, 72, 67]):
            for length in (0.5, 1.0):
                with self.subTest((pitches, length)):
                    notes = make.part(pitches=pitches, length=length)
                    self.assertNotIn("twice", self.problems(make.play(notes, cutoff=8000), notes))

    def test_without_midi_it_says_what_was_not_looked_for(self):
        self.assertTrue(any("doubled" in w for w in self.run_on(self.good)["warnings"]))

    def test_six_pitches_give_at_least_a_perhaps(self):
        for lag in (5, 20, 40):
            x, k = self.good, lag * make.RATE // 1000
            r = self.run_on(x + 0.8 * np.r_[np.zeros(k), x[:-k]], self.notes)
            self.assertIn("same sound comes twice", " ".join(r["input"]["problems"] + r["warnings"]))

    def test_few_pitches_and_a_faint_copy_are_not_sure(self):
        notes = make.part(pitches=[36, 43, 39, 46])
        x = make.play(notes)
        r = self.run_on(x + 0.15 * np.r_[np.zeros(480), x[:-480]], notes)
        self.assertNotIn("twice", " ".join(r["input"]["problems"]))
        self.assertTrue(any("perhaps" in w for w in r["warnings"]))

    def test_a_square_wave_is_not_clipping_but_full_scale_is(self):
        square = make.play(self.notes, shape="square", cutoff=20000, level=0.9)
        self.assertEqual(self.run_on(square)["input"]["clipped_samples"], 0)
        self.assertIn("clipping", self.problems(np.clip(6 * self.good, -1, 1)))

    def test_low_level(self):
        self.assertIn("low level", self.problems(0.05 * self.good))


if __name__ == "__main__":
    unittest.main()
