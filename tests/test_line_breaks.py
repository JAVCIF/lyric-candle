"""1.0.2: a phrase track can be split in two (or more) rows with a line break."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
os.environ.setdefault('LYRIC_CANDLE_LANG', 'es')
import unittest
from unittest import mock

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox

from lyric_candle.app import MainWindow
from lyric_candle.model import Cue, Keyframe, Project, Span, clean_lines, from_dict, read_breaks, show_breaks, text_area, to_dict
from lyric_candle.render import Renderer, geometry

APP = QApplication.instance() or QApplication([])
LONG = 'To illuminate our dream\n(To be with you in this dazzling world)'


def project(position='right_split', **values):
    p = Project(duration=4, cues=[Cue(start=0, end=4, original='Kagayaku sekai', translation=LONG)])
    s = p.style
    s.width, s.height, s.margin, s.size, s.secondary_size = 960, 540, 40, 34, 30
    s.layout, s.position, s.mode, s.background = 'two', position, 'repaint', 'gradient'
    s.outline_width = 0
    for key, value in values.items():
        setattr(s, key, value)
    return p


def painted_columns(image, top, bottom):
    """x of the pixels in [top, bottom) that carry the repainted (blue) colour."""
    xs = []
    for y in range(top, bottom):
        for x in range(image.width()):
            c = image.pixelColor(x, y)
            if c.blue() > 200 and c.red() < 150 and c.alpha() > 200:
                xs.append(x)
    return xs


def text_columns(image, top, bottom):
    """x of light text pixels (fill or repaint) in [top, bottom)."""
    xs = []
    for y in range(top, bottom):
        for x in range(image.width()):
            c = image.pixelColor(x, y)
            if c.blue() > 200 and c.green() > 150:
                xs.append(x)
    return xs


class CleanTextTests(unittest.TestCase):
    def test_breaks_are_kept_and_tidied(self):
        self.assertEqual(clean_lines('  uno  \r\n\n  dos \n'), 'uno\ndos')
        self.assertEqual(clean_lines('sin salto, con espacio final '), 'sin salto, con espacio final ')
        self.assertEqual(clean_lines('a b\nc'), 'a b\nc')  # U+00A0 is not an ordinary space.
        self.assertEqual(clean_lines('\n\n'), '')

    def test_single_line_form_round_trips(self):
        self.assertEqual(show_breaks('uno\ndos'), 'uno ↵ dos')
        self.assertEqual(show_breaks('uno\ndos', spaced=False), 'uno↵dos')
        self.assertEqual(read_breaks('uno ↵ dos'), 'uno\ndos')
        self.assertEqual(read_breaks('uno↵dos'), 'uno\ndos')

    def test_saved_with_the_project(self):
        p = project()
        self.assertEqual(from_dict(to_dict(p)).cues[0].translation, LONG)


class RowLayoutTests(unittest.TestCase):
    def test_rows_are_stacked_and_aligned_to_the_side(self):
        one = geometry('To illuminate our dream', 'Arial', 30, ())
        two = geometry('(To be with you in this dazzling world)', 'Arial', 30, ())
        for align, first_x in (('left', 0), ('right', two.width - one.width), ('center', (two.width - one.width) / 2)):
            g = geometry(LONG, 'Arial', 30, (), align)
            self.assertEqual(len(g.rows), 2)
            self.assertAlmostEqual(g.width, two.width)
            self.assertAlmostEqual(g.rows[0].x, first_x)
            self.assertAlmostEqual(g.rows[1].x, 0)
            self.assertGreater(g.rows[1].y, g.ascent)  # Second baseline below the first row.
            self.assertAlmostEqual(g.descent, g.line_descent + g.rows[1].y)
            self.assertAlmostEqual(g.rows[1].before, one.width)

    def test_single_row_is_unchanged(self):
        g = geometry('Luz del día', 'Arial', 30, ((0, 3),), 'right')
        self.assertEqual((len(g.rows), g.rows[0].x, g.descent), (1, 0, g.line_descent))
        self.assertEqual([r.x for r in g.runs], [0, g.runs[1].x])

    def test_a_mark_across_the_break_is_cut_in_two_runs(self):
        g = geometry('ab\ncd', 'Arial', 30, ((1, 4),))  # «b», break, «c».
        marked = [r for r in g.runs if r.span_index == 0]
        self.assertEqual([r.row for r in marked], [0, 1])
        self.assertAlmostEqual(marked[1].span_before, marked[0].advance)
        self.assertAlmostEqual(g.span_widths[0], marked[0].advance + marked[1].advance)

    def test_bottom_block_ends_at_the_area_and_no_longer_overflows(self):
        p = project()
        renderer = Renderer()
        lines, positions = renderer.cue_geometry(p, p.cues[0])
        g, (x, y) = lines[1][2], positions[1]
        x0, y0, x1, y1 = text_area(p.style)
        self.assertAlmostEqual(y + g.descent, y1)
        self.assertAlmostEqual(x + g.width, x1)
        self.assertFalse(renderer.overflow(p, p.cues[0]))
        p.cues[0].translation = LONG.replace('\n', ' ')
        p.style.secondary_size = 44
        self.assertTrue(renderer.overflow(p, p.cues[0]))


class RowRenderTests(unittest.TestCase):
    def row_bands(self, p):
        lines, positions = Renderer().cue_geometry(p, p.cues[0])
        g, (_, y) = lines[1][2], positions[1]
        return [(int(y + row.y - g.ascent), int(y + row.y + g.line_descent)) for row in g.rows]

    def test_rows_end_at_the_right_margin(self):
        p = project()
        p.style.painted = p.style.fill = '#bfe0ff'
        image = Renderer().frame(p, 3.99)
        lines, positions = Renderer().cue_geometry(p, p.cues[0])
        g, (x, _) = lines[1][2], positions[1]
        x1 = text_area(p.style)[2]
        for index, (row, (top, bottom)) in enumerate(zip(g.rows, self.row_bands(p))):
            self.assertAlmostEqual(x + row.x + row.width, x1)  # Both rows end at the margin...
            # ...and the ink is drawn there: the last glyph's own right bearing varies by font.
            ink = x + max(run.path.boundingRect().right() for run in g.runs if run.row == index)
            xs = text_columns(image, top, bottom)
            self.assertTrue(xs)
            self.assertAlmostEqual(max(xs), ink, delta=2.5)

    def test_plain_repaint_sweeps_the_first_row_then_the_second(self):
        p = project(primary='translation')
        p.style.layout = 'one'
        p.style.position = 'left_top'
        p.style.painted = '#3060ff'
        lines, positions = Renderer().cue_geometry(p, p.cues[0])
        g, (x, y) = lines[0][2], positions[0]
        first = g.rows[0].width / (g.rows[0].width + g.rows[1].width)
        bands = [(int(y + row.y - g.ascent), int(y + row.y + g.line_descent)) for row in g.rows]
        image = Renderer().frame(p, 4 * first * .5)  # Half of the first row.
        self.assertTrue(painted_columns(image, *bands[0]))
        self.assertFalse(painted_columns(image, *bands[1]))
        image = Renderer().frame(p, 4 * (first + (1 - first) * .5))  # First row done, half the second.
        row_one = painted_columns(image, *bands[0])
        ink = x + max(run.path.boundingRect().right() for run in g.runs if run.row == 0)
        self.assertGreater(max(row_one), ink - 3)  # The first row is fully repainted.
        self.assertTrue(painted_columns(image, *bands[1]))

    def test_mark_across_the_break_paints_its_first_part_first(self):
        p = project(primary='translation', mode='advanced', fade=False)
        p.style.layout, p.style.position, p.style.painted = 'one', 'left_top', '#3060ff'
        p.style.scale, p.style.lift = 1, 0
        cue = p.cues[0]
        cue.translation = 'ab\ncd'
        cue.translation_spans = [Span(0, 5, 2, 4)]  # One mark over both rows, emphasised from 2 s.
        # Keyframes drive only the repaint clock (0→3.8 s during the first real second), so the
        # mark repaints before its emphasis starts at 2 s of real time.
        cue.keyframes, cue.keyframe_scope = [Keyframe(1, .95)], 'paint'
        lines, positions = Renderer().cue_geometry(p, cue)
        g, (_, y) = lines[0][2], positions[0]
        bands = [(int(y + row.y - g.ascent), int(y + row.y + g.line_descent)) for row in g.rows]
        share = g.rows[0].width / g.span_widths[0]

        def at(local):  # Real time (under 1 s) at which the mark's repaint reaches `local`.
            return (2 + 2 * local) / 3.8

        image = Renderer().frame(p, at(share * .5))
        self.assertTrue(painted_columns(image, *bands[0]))
        self.assertFalse(painted_columns(image, *bands[1]))
        image = Renderer().frame(p, at(share + (1 - share) * .5))
        self.assertTrue(painted_columns(image, *bands[1]))


class LineBreakEditorTests(unittest.TestCase):
    def setUp(self):
        self.w = MainWindow(demo=False, recover=False)
        self.w.project = project()
        self.w.reset_text_editors()
        self.w.refresh_all()
        self.w.table.selectRow(0)
        self.w.history.clear()

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        APP.processEvents()

    def test_enter_in_the_phrase_box_makes_a_second_row(self):
        w = self.w
        w.project.cues[0].original_spans = [Span(0, 4, .1, .5)]
        w.original_edit.setPlainText('Kagayaku  \n  sekai\n')
        with mock.patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            w.apply_text()
        self.assertEqual(w.project.cues[0].original, 'Kagayaku\nsekai')
        self.assertEqual(w.project.cues[0].original_spans, [])
        self.assertEqual(w.table.item(0, 3).text(), 'Kagayaku ↵ sekai')

    def test_table_shows_and_reads_the_break_mark(self):
        w = self.w
        self.assertEqual(w.table.item(0, 4).text(), show_breaks(LONG))
        w.table.item(0, 3).setText('Kagayaku ↵ sekai')
        self.assertEqual(w.project.cues[0].original, 'Kagayaku\nsekai')
        before = len(w.history)
        w.table.item(0, 4).setText(show_breaks(LONG))  # Same text in its table form: no change.
        self.assertEqual(len(w.history), before)

    def test_pipes_and_break_mark_split_syllables(self):
        w = self.w
        w.track.setCurrentIndex(w.track.findData('original'))
        w.project.cues[0].original = 'Ka ya\nku'
        w.refresh_spans()
        self.assertEqual(w.split_edit.text(), 'Ka ya↵ku')
        w.split_edit.setText('Ka| ya↵|ku')
        w.apply_split()
        spans = w.project.cues[0].original_spans
        self.assertEqual([(s.begin, s.end) for s in spans], [(0, 2), (2, 6), (6, 8)])

    def edit_cell(self, row, col):
        w = self.w
        w.show()
        APP.processEvents()
        w.table.setCurrentCell(row, col)
        w.table.editItem(w.table.item(row, col))
        APP.processEvents()
        editors = [e for e in w.table.findChildren(QLineEdit) if e.isVisible()]
        self.assertEqual(len(editors), 1)
        return editors[0]

    def test_shift_enter_in_a_table_cell_adds_a_break(self):
        w = self.w
        editor = self.edit_cell(0, 3)
        editor.setText('Kagayaku')
        editor.end(False)
        QTest.keyClick(editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        editor.insert('sekai')
        self.assertTrue(editor.isVisible())  # Still editing: Shift+Enter did not commit.
        self.assertEqual(editor.text(), 'Kagayaku ↵ sekai')
        QTest.keyClick(editor, Qt.Key.Key_Return)
        APP.processEvents()
        self.assertEqual(w.project.cues[0].original, 'Kagayaku\nsekai')

    def test_delete_key_removes_the_selected_phrase_and_undo_restores_it(self):
        w = self.w
        w.project.cues.append(Cue(start=5, end=6, original='Otra', translation='Other'))
        w.project.duration = 6
        w.refresh_all()
        w.show()
        w.activateWindow()
        w.table.selectRow(1)
        w.table.setFocus()
        APP.processEvents()
        QTest.keyClick(w.table, Qt.Key.Key_Delete)
        self.assertEqual([c.original for c in w.project.cues], ['Kagayaku sekai'])
        w.undo()
        self.assertEqual([c.original for c in w.project.cues], ['Kagayaku sekai', 'Otra'])

    def test_delete_key_while_editing_a_cell_only_edits_text(self):
        w = self.w
        editor = self.edit_cell(0, 3)
        editor.setText('abc')
        editor.setCursorPosition(0)
        QTest.keyClick(editor, Qt.Key.Key_Delete)
        self.assertEqual(editor.text(), 'bc')
        self.assertEqual(len(w.project.cues), 1)


if __name__ == '__main__':
    unittest.main()
