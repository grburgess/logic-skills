"""What the synth_check tests share. The planted values come from the generator."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]
import make_synth as make  # noqa: E402
import synth_check as synth  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def run_on(self, x, notes=None, bpm=100, **kw):
        midi = make.write_midi(self.folder / "a.mid", notes, bpm, **kw) if notes else None
        return synth.check(make.write(self.folder / "a.wav", x), midi)

    def take(self, bpm=100, part=None, change=lambda x: x, **kw):
        notes = make.part(**(part or {}))
        return self.run_on(change(make.play(notes, bpm=bpm, **kw)), notes, bpm)


