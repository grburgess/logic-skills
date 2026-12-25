"""synth_check.py: planted delays, late and missing notes, and nothing changed on disk."""
import hashlib
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]
from synth_case import Case, make  # noqa: E402


class Delay(Case):
    def test_planted_delays_on_sharp_attacks(self):
        shapes = ["saw", "square", "sine"]
        for i, planted in enumerate([0, 2, 5, 9, 14, 20, 27, 33, 40, -8]):
            with self.subTest(planted):
                r = self.take(delay=planted, shape=shapes[i % 3], seed=i)
                self.assertAlmostEqual(r["delay"]["median_ms"], planted, delta=1)
                self.assertGreater(r["delay"]["used"], 55)

    def test_soft_attacks(self):
        for attack in (0.03, 0.08):
            for planted in (0, 12, 35):
                with self.subTest((attack, planted)):
                    r = self.take(delay=planted, attack=attack, part={"step": 1.0, "length": 0.4})
                    self.assertAlmostEqual(r["delay"]["median_ms"], planted, delta=5)
                    self.assertTrue(any("slow attack" in w for w in r["warnings"]))

    def test_the_correction_goes_against_the_delay(self):
        late = [e for e in self.take(delay=20)["edits"] if e["kind"] == "delay"]
        self.assertAlmostEqual(late[0]["amount"], -20, delta=1)
        early = [e for e in self.take(delay=-8)["edits"] if e["kind"] == "delay"]
        self.assertAlmostEqual(early[0]["amount"], 8, delta=1)

    def test_no_delay_no_correction(self):
        self.assertEqual(self.take()["edits"], [])

    def test_faster_than_the_default_tempo(self):
        r = self.take(bpm=125, delay=7, release=0.008, part={"step": 0.25})
        self.assertAlmostEqual(r["delay"]["median_ms"], 7, delta=1)
        self.assertEqual([e["kind"] for e in r["edits"]], ["delay"])

    def test_one_late_note_is_named(self):
        r = self.take(delay=10, late={9: 40})
        self.assertEqual([(e["where"]) for e in r["edits"] if e["kind"] == "timing"], ["bar 2 beat 1.3"])
        self.assertAlmostEqual(r["delay"]["median_ms"], 10, delta=1)

    def test_every_note_is_counted(self):
        r = self.take(delay=10, skip=(12, 30))
        self.assertEqual(r["delay"]["used"] + sum(r["delay"]["skipped"].values()), r["notes"])
        self.assertEqual([e["where"] for e in r["edits"] if e["kind"] == "missing"], ["bar 2 beat 3.1", "bar 4 beat 4.1"])

    def test_tied_notes_are_not_guessed(self):
        r = self.take(delay=20, part={"length": 1.0})
        self.assertIsNone(r["delay"]["median_ms"])
        self.assertTrue(any("not measured" in w for w in r["warnings"]))

    def test_the_wrong_midi_gives_no_correction(self):
        other = make.part(step=0.75, length=0.3)
        r = self.run_on(make.play(make.part(), bpm=100), other, 100)
        self.assertFalse([e for e in r["edits"] if e["kind"] == "delay"])
        self.assertTrue(r["warnings"])


class File(Case):
    def test_nothing_is_changed_and_no_report_replaced(self):
        notes = make.part()
        wav, mid = make.write(self.folder / "a.wav", make.play(notes)), make.write_midi(self.folder / "a.mid", notes)
        out = self.folder / "r.json"
        before = [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in (wav, mid)]
        command = [sys.executable, "-B", str(HERE.parent / "scripts/synth_check.py"), wav, "--midi", mid, "--json", str(out)]
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
        text = out.read_bytes()
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.assertEqual(out.read_bytes(), text)
        self.assertEqual(before, [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in (wav, mid)])


if __name__ == "__main__":
    unittest.main()
