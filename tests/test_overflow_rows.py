"""1.6: phrases past the margins are marked yellow in the table until they fit."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
os.environ.setdefault('LYRIC_CANDLE_LANG', 'es')
import unittest

from PySide6.QtWidgets import QApplication

from lyric_candle.app import MainWindow
from lyric_candle.model import Cue, Project
from lyric_candle.window.cues import OVERFLOW_ROW

APP = QApplication.instance() or QApplication([])
LONG = 'Una frase larguísima que de ningún modo cabe en una sola línea del video'


class OverflowRowTests(unittest.TestCase):
    def setUp(self):
        self.w = MainWindow(demo=False, recover=False)
        self.w.project = Project(duration=10, cues=[Cue(start=0, end=2, original='Corta'),
                                                    Cue(start=2, end=4, original=LONG)])
        self.w.refresh_all()

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        APP.processEvents()

    def yellow(self, row):
        return all(self.w.table.item(row, col).background().color().name() == OVERFLOW_ROW
                   for col in range(self.w.table.columnCount()))

    def test_marked_while_it_overflows(self):
        w = self.w
        self.assertFalse(self.yellow(0))
        self.assertTrue(self.yellow(1))
        self.assertIn('márgenes', w.table.item(1, 3).toolTip())
        w.project.cues[1].original = 'Ya cabe'  # Fixed: back to normal at once.
        w.changed()
        self.assertFalse(self.yellow(1))
        self.assertEqual(w.table.item(1, 3).toolTip(), '')

    def test_follows_the_design(self):
        w = self.w
        w.set_style('size', 12)  # Smaller letters: it fits now.
        self.assertFalse(self.yellow(1))
        w.set_style('size', 80)
        self.assertTrue(self.yellow(0) or self.yellow(1))
        self.assertTrue(self.yellow(1))


if __name__ == '__main__':
    unittest.main()
