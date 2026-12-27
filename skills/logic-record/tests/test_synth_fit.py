"""synth_check.py when audio and MIDI do not belong together, and what it must not claim then."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]
from synth_case import Case, make, synth  # noqa: E402

LONG = [36, 43, 39, 48, 41, 46, 38, 44, 37, 45, 42]  # does not repeat on the bar


class Fit(Case):
    def shifted(self, beats, pitches):
        notes = make.part(pitches=pitches)
        moved = [(a + beats, b + beats, p) for a, b, p in notes]
        return self.run_on(make.play(notes, delay=12), moved), self.run_on(make.play(moved, delay=12), notes)

    def test_a_bar_or_a_beat_apart(self):
        for beats in (1, 4):
            for pitches in (LONG, make.RIFF, [40]):
                for r in self.shifted(beats, pitches):
                    with self.subTest((beats, pitches)):
                        self.assertEqual(r["edits"], [])
                        self.assertTrue(any("do not fit" in w for w in r["warnings"]))

    def test_an_empty_bar_in_front_of_the_midi_is_taken_off(self):
        """Logic 13 put one in front of an export of several regions, 2026-12-27; a repaired file was made by hand."""
        notes = make.part(pitches=LONG)
        moved = make.write_midi(self.folder / "late.mid", [(a + 4, b + 4, p) for a, b, p in notes], 100)
        audio = make.write(self.folder / "late.wav", make.play(notes, delay=12))
        plain = self.run_on(make.play(notes, delay=12), notes)
        r = synth.check(audio, moved, empty_bar=True)
        self.assertFalse([w for w in r["warnings"] if "do not fit" in w])
        self.assertEqual((r["notes"], r["delay"], r["trim"]), (plain["notes"], plain["delay"], plain["trim"]))
        self.assertAlmostEqual(r["tuning"]["offset_cents"], plain["tuning"]["offset_cents"], delta=0.3)

    def test_belonging_together_is_not_doubted(self):
        for kw in ({}, {"vibrato": 20}, {"detune": 12}, {"skip": (12, 30)}, {"transpose": -12}):
            with self.subTest(kw):
                self.assertFalse([w for w in self.take(delay=12, **kw)["warnings"] if "do not fit" in w])

    def test_a_long_release_belongs(self):
        for release in (0.4, 0.8):
            r = self.take(release=release, tail=6, part={"step": 2.0, "length": 0.4})
            self.assertFalse([w for w in r["warnings"] if "do not fit" in w])

    def test_another_tempo_with_few_notes(self):
        notes = make.part(step=2.0, length=0.2, bars=3)
        r = self.run_on(make.play(notes, bpm=100.3, delay=8), notes, 100)
        self.assertFalse([e for e in r["edits"] if e["kind"] == "delay"])
        r = self.run_on(make.play(notes, bpm=100, delay=8, jitter=0.7), notes, 100)
        self.assertEqual([e["kind"] for e in r["edits"]], ["delay"])

    def test_another_tempo_is_not_a_delay(self):
        notes = make.part(bars=16)
        r = self.run_on(make.play(notes, bpm=100.1), notes, 100)
        self.assertFalse([e for e in r["edits"] if e["kind"] == "delay"])
        self.assertTrue(any("grows" in w for w in r["warnings"]))


class Unsure(Case):
    def test_no_number_and_no_yes_when_unsure(self):
        r = self.take(vibrato=30, drift=20, part={"step": 1.0, "length": 0.9})
        self.assertIsNone(r["tuning"]["drift_cents"])
        self.assertFalse(r["tuning"]["drifts"])
        self.assertTrue(any("drift" in w for w in r["warnings"]))


if __name__ == "__main__":
    unittest.main()
