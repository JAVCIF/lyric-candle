"""1.3: import after the last line, colour dialog, «mark and advance» cuts the previous phrase,
click-to-seek timeline."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
os.environ.setdefault('LYRIC_CANDLE_LANG', 'es')
import unittest
from unittest import mock

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QColorDialog, QDialog

from lyric_candle.app import MainWindow
from lyric_candle.lyrics_import import append_cues
from lyric_candle.model import Cue, Project
from lyric_candle.widgets import ColorButton

APP = QApplication.instance() or QApplication([])


def spans(cues):
    return [(round(c.start, 3), round(c.end, 3), c.timed) for c in cues]


class AppendImportTests(unittest.TestCase):
    def test_new_lines_start_where_the_last_synced_line_ends(self):
        cues = [Cue(start=0, end=10, original='a'), Cue(start=10, end=20, original='b')]
        result = append_cues(cues, [('c', 'C'), ('d', 'D')], 60)
        self.assertEqual(spans(result), [(0, 10, True), (10, 20, True), (20, 40, False), (40, 60, False)])
        self.assertEqual([c.original for c in result], ['a', 'b', 'c', 'd'])
        self.assertEqual(result[2].translation, 'C')

    def test_trailing_provisional_lines_are_spread_again_with_the_new_ones(self):
        cues = [Cue(start=0, end=30, original='a'), Cue(start=30, end=90, original='p', timed=False)]
        result = append_cues(cues, [('n', '')], 90)
        self.assertEqual(spans(result), [(0, 30, True), (30, 60, False), (60, 90, False)])
        self.assertEqual([c.original for c in result], ['a', 'p', 'n'])

    def test_unsynced_project_and_unsorted_lines(self):
        cues = [Cue(start=40, end=80, original='b', timed=False), Cue(start=0, end=40, original='a', timed=False)]
        result = append_cues(cues, [('c', '')], 90)
        self.assertEqual([c.original for c in result], ['a', 'b', 'c'])
        self.assertEqual(spans(result), [(0, 30, False), (30, 60, False), (60, 90, False)])

    def test_no_room_after_the_last_synced_line(self):
        with self.assertRaises(ValueError):
            append_cues([Cue(start=0, end=59.99)], [('x', '')], 60)


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.w = MainWindow(demo=False, recover=False)

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        APP.processEvents()

    def load(self, cues, duration=120):
        w = self.w
        w.project = Project(duration=duration, cues=cues)
        w.reset_marking()
        w.reset_text_editors()
        w.refresh_all()
        w.history.clear()


class ImportWindowTests(WindowTests):
    def test_import_without_replace_appends_and_undo_restores(self):
        w = self.w
        self.load([Cue(start=0, end=10, original='a'), Cue(start=10, end=20, original='b')], duration=60)
        fake = mock.Mock()
        fake.exec.return_value = QDialog.DialogCode.Accepted
        fake.replace.isChecked.return_value = False
        fake.imported_pairs = [('c', ''), ('d', '')]
        with mock.patch('lyric_candle.window.project.ImportDialog', return_value=fake):
            w.import_lyrics()
        self.assertEqual(spans(w.project.cues)[2:], [(20, 40, False), (40, 60, False)])
        self.assertEqual(w.selected_index(), 2)  # The first new line.
        w.undo()
        self.assertEqual([c.original for c in w.project.cues], ['a', 'b'])

    def test_no_room_warns_and_changes_nothing(self):
        w = self.w
        self.load([Cue(start=0, end=60, original='a')], duration=60)
        fake = mock.Mock()
        fake.exec.return_value = QDialog.DialogCode.Accepted
        fake.replace.isChecked.return_value = False
        fake.imported_pairs = [('c', '')]
        with mock.patch('lyric_candle.window.project.ImportDialog', return_value=fake), \
                mock.patch('lyric_candle.window.project.QMessageBox.warning') as warning:
            w.import_lyrics()
        warning.assert_called_once()
        self.assertEqual(len(w.project.cues), 1)
        self.assertEqual(w.history, [])


class ColorButtonTests(unittest.TestCase):
    def test_colour_stays_on_the_button(self):
        button = ColorButton('#b08f87')
        dialog = QColorDialog(button)  # What getColor builds when the button is its parent.
        dialog.ensurePolished()
        self.assertNotEqual(dialog.palette().color(QPalette.ColorRole.Window).name(), '#b08f87')
        button.ensurePolished()
        self.assertEqual(button.palette().color(QPalette.ColorRole.Button).name(), '#b08f87')
        dialog.deleteLater()

    def test_dialog_belongs_to_the_window_and_applies_the_pick(self):
        button = ColorButton('#ffffff')
        picked = []
        button.changed.connect(picked.append)
        with mock.patch.object(QColorDialog, 'getColor', return_value=QColor('#123456')) as get:
            button.choose()
        self.assertIs(get.call_args[0][1], button.window())
        self.assertEqual((button.color, picked), ('#123456', ['#123456']))


class MarkAndAdvanceTests(WindowTests):
    def song(self):
        # Phrase 1 started at 70 s and, with its imported length, still covers until 100 s.
        self.load([Cue(start=70, end=100, original='uno'),
                   Cue(start=100, end=110, original='dos', timed=False),
                   Cue(start=110, end=118, original='tres', timed=False)])

    def interrupted_pass(self):
        """Ctrl+M started phrase 1 at 70 s (its imported length runs to 100 s); then the
        sequence was interrupted, and linked following shows the phrase being sung."""
        w = self.w
        self.load([Cue(start=0, end=30, original='uno', timed=False),
                   Cue(start=30, end=60, original='dos', timed=False),
                   Cue(start=60, end=90, original='tres', timed=False)])
        w.link_selection.setChecked(False)
        w.table.selectRow(0)
        w.seek(70)
        w.mark_next()
        self.assertEqual((w.project.cues[0].start, w.project.cues[0].end), (70, 100))
        w.last_marked = -1  # Interrupted (e.g. a click elsewhere).
        w.link_selection.setChecked(True)
        w.history.clear()

    def test_phrase_being_sung_is_cut_and_the_next_one_starts(self):
        w = self.w
        self.interrupted_pass()
        w.seek(80)
        self.assertEqual(w.selected_index(), 0)  # Following shows the phrase being sung...
        self.assertEqual(w.mark_target(), 1)     # ...but Ctrl+M will start the next one.
        w.mark_next()
        cues = w.project.cues
        self.assertEqual((cues[0].start, cues[0].end), (70, 80))
        self.assertEqual(cues[1].start, 80)
        self.assertTrue(cues[1].timed)
        self.assertEqual(w.mark_target(), 2)  # The sequence goes on.
        w.seek(85)
        w.mark_next()
        self.assertEqual((cues[1].end, cues[2].start), (85, 85))
        w.undo()
        w.undo()
        self.assertEqual((w.project.cues[0].start, w.project.cues[0].end), (70, 100))

    def test_phrase_timed_earlier_is_marked_again_while_following(self):
        w = self.w  # A re-sync pass over timed lines: Ctrl+M inside a followed phrase re-marks it.
        self.song()
        w.link_selection.setChecked(True)
        w.seek(80)
        self.assertEqual(w.mark_target(), 0)
        w.mark_next()
        self.assertEqual(w.project.cues[0].start, 80)

    def test_row_picked_by_hand_is_marked_again(self):
        w = self.w
        for linked in (False, True):
            with self.subTest(linked=linked):
                self.song()
                w.link_selection.setChecked(linked)
                w.table.selectRow(1)
                w.table.selectRow(0)  # By hand (with link on this also jumps to its start).
                w.seek(80)
                self.assertEqual(w.mark_target(), 0)
                w.mark_next()
                self.assertEqual(w.project.cues[0].start, 80)

    def test_previous_phrase_running_past_the_mark_is_cut_outside_a_sequence(self):
        w = self.w
        self.song()
        w.link_selection.setChecked(False)
        w.table.selectRow(1)  # A broken sequence: the next phrase picked by hand.
        w.seek(80)
        w.mark_next()
        cues = w.project.cues
        self.assertEqual((cues[0].end, cues[1].start), (80, 80))
        self.assertFalse(any(a.end > b.start for a, b in zip(cues, cues[1:]) if b.timed))

    def test_previous_phrase_that_starts_later_blocks_the_mark(self):
        w = self.w
        self.song()
        w.link_selection.setChecked(False)
        w.table.selectRow(1)
        w.seek(60)  # Before phrase 1 starts.
        w.mark_next()
        self.assertEqual((w.project.cues[0].end, w.project.cues[1].start), (100, 100))
        self.assertEqual(w.history, [])

    def test_last_phrase_being_sung_asks_for_mark_end(self):
        w = self.w
        self.load([Cue(start=0, end=10, original='uno'), Cue(start=10, end=20, original='dos', timed=False)])
        w.link_selection.setChecked(False)
        w.table.selectRow(1)
        w.seek(12)
        w.mark_next()  # Starts the last phrase at 12 (phrase 1 already ends at 10: nothing to cut).
        self.assertEqual((w.project.cues[0].end, w.project.cues[1].start), (10, 12))
        w.last_marked = -1
        w.link_selection.setChecked(True)
        w.seek(15)
        self.assertEqual(w.selected_index(), 1)
        self.assertIsNone(w.mark_target())
        history = len(w.history)
        w.mark_next()
        self.assertEqual(w.project.cues[1].start, 12)
        self.assertEqual(len(w.history), history)
        self.assertIn('Marcar final', w.statusBar().currentMessage())


class SeekSliderTests(WindowTests):
    def test_click_jumps_to_that_point(self):
        w = self.w
        self.load([Cue(start=0, end=10, original='uno')], duration=100)
        w.resize(1400, 900)
        w.show()
        APP.processEvents()
        slider = w.seek_slider
        for share in (.75, .2):
            QTest.mouseClick(slider, Qt.MouseButton.LeftButton, pos=QPoint(round(slider.width() * share), slider.height() // 2))
            self.assertAlmostEqual(w.position, 100 * share, delta=2)


if __name__ == '__main__':
    unittest.main()
