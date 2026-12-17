"""1.6: extra texts over the video (Texts tab) and syllable marks on sub-lines."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
os.environ.setdefault('LYRIC_CANDLE_LANG', 'es')
import unittest
from unittest import mock

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QTextCursor
from PySide6.QtWidgets import QApplication

from lyric_candle.app import MainWindow
from lyric_candle.model import Cue, Overlay, Project, Span, SubLine, from_dict, retime_sub, to_dict
from lyric_candle.render import Renderer, overlay_alpha

APP = QApplication.instance() or QApplication([])


def frame(project, t):
    s = project.style
    image = QImage(s.width, s.height, QImage.Format.Format_RGB32)
    image.fill(QColor('black'))
    p = QPainter(image)
    Renderer().draw(p, project, t, transparent=True)
    p.end()
    return image


def plain(**overlay):
    project = Project(duration=10, overlays=[Overlay(**overlay)])
    s = project.style
    s.width, s.height = 320, 180
    return project


class OverlayModelTests(unittest.TestCase):
    def test_round_trip_and_repair(self):
        project = Project(duration=10, overlays=[Overlay(start=1, end=4, text='Cartel\nabierto', layer=2, x=.2, y=.8,
                                                         size=40, rotation=-12, color='#FF0000', font='Arial')])
        again = from_dict(to_dict(project))
        self.assertEqual(again.overlays, project.overlays)
        data = to_dict(project)
        data['overlays'][0].update(size='grande', color='rojo', align='x', layer=99)
        data['overlays'].append({'start': 5, 'end': 2, 'text': 'mal'})  # Backwards: dropped.
        fixed = from_dict(data).overlays
        self.assertEqual(len(fixed), 1)
        self.assertEqual((fixed[0].size, fixed[0].color, fixed[0].align, fixed[0].layer), (48, '#FFFFFF', 'center', 0))
        self.assertEqual(fixed[0].text, 'Cartel\nabierto')

    def test_fades(self):
        overlay = Overlay(start=2, end=6, fade_in=1, fade_out=.5)
        self.assertEqual(overlay_alpha(overlay, 1.9), 0)
        self.assertAlmostEqual(overlay_alpha(overlay, 2.5), .5)
        self.assertEqual(overlay_alpha(overlay, 4), 1)
        self.assertAlmostEqual(overlay_alpha(overlay, 5.75), .5)
        self.assertEqual(overlay_alpha(overlay, 6), 0)
        self.assertEqual(overlay_alpha(Overlay(start=0, end=1, fade_in=0, fade_out=0), 0), 1)

    def test_sub_line_spans_round_trip_and_retime(self):
        line = SubLine(start=1, end=3, original='koisuru', original_spans=[Span(0, 3, 0, .5), Span(3, 7, .5, 1.5)])
        project = Project(duration=10, cues=[Cue(start=0, end=4, original='x', subs=[line])])
        data = to_dict(project)
        again = from_dict(data).cues[0].subs[0]
        self.assertEqual(again.original_spans, line.original_spans)
        data['cues'][0]['subs'][0]['original_spans'].append({'begin': 5, 'end': 40})  # Past the text: dropped.
        self.assertEqual(len(from_dict(data).cues[0].subs[0].original_spans), 2)
        line.end = 5  # Twice as long: the marks stretch with it.
        retime_sub(line, 2.0)
        self.assertEqual([(s.start, s.finish) for s in line.original_spans], [(0, 1), (1, 3)])


def colored(image, channel):
    """Pixels where one channel clearly dominates: (count, bounding box)."""
    xs, ys = [], []
    for y in range(0, image.height(), 2):
        for x in range(0, image.width(), 2):
            c = image.pixelColor(x, y)
            values = (c.red(), c.green(), c.blue())
            if values[channel] > 120 and all(v < 60 for i, v in enumerate(values) if i != channel):
                xs.append(x)
                ys.append(y)
    return len(xs), ((min(xs), min(ys), max(xs), max(ys)) if xs else None)


class OverlayRenderTests(unittest.TestCase):
    def test_text_is_drawn_only_in_its_time(self):
        project = plain(start=1, end=3, text='Cartel', size=60, color='#FF0000', fade_in=0, fade_out=0)
        self.assertEqual(colored(frame(project, .5), 0)[0], 0)
        self.assertGreater(colored(frame(project, 2), 0)[0], 50)

    def test_higher_layer_on_top(self):
        project = plain(start=0, end=3, text='HHHH', size=60, color='#FF0000', layer=1, fade_in=0, fade_out=0)
        project.overlays.append(Overlay(start=0, end=3, text='HHHH', size=60, color='#0000FF', layer=0, fade_in=0, fade_out=0))
        image = frame(project, 1)
        self.assertGreater(colored(image, 0)[0], 50)
        self.assertEqual(colored(image, 2)[0], 0)  # The same letters in blue, hidden below.
        project.overlays[0].layer, project.overlays[1].layer = 0, 2
        image = frame(project, 1)
        self.assertEqual(colored(image, 0)[0], 0)
        self.assertGreater(colored(image, 2)[0], 50)

    def test_position_and_rotation(self):
        project = plain(start=0, end=3, text='HHHHHHHH', size=20, color='#FF0000', x=.25, y=.5, fade_in=0, fade_out=0)
        _count, (x0, y0, x1, y1) = colored(frame(project, 1), 0)
        self.assertLess(x1, 160)  # Left half only.
        self.assertGreater(x1 - x0, 2 * (y1 - y0))  # A wide line.
        project.overlays[0].rotation = 90
        _count, (x0, y0, x1, y1) = colored(frame(project, 1), 0)
        self.assertGreater(y1 - y0, 2 * (x1 - x0))  # Turned upright around its centre.
        self.assertAlmostEqual((x0 + x1) / 2, 80, delta=6)

    def test_alpha_export_keeps_the_texts(self):
        project = plain(start=0, end=3, text='HHHH', size=60, color='#FF0000', fade_in=0, fade_out=0)
        image = Renderer().frame(project, 1, transparent=True)  # The frame ProRes 4444 receives.
        alphas = [image.pixelColor(x, 90).alpha() for x in range(0, 320, 2)]
        self.assertGreater(max(alphas), 250)  # The text is opaque…
        self.assertEqual(image.pixelColor(5, 5).alpha(), 0)  # …and the rest transparent.

    def test_sub_line_marks_follow_the_parentheses(self):
        project = Project(duration=10)
        line = SubLine(start=0, end=2, original='koisuru', original_spans=[Span(0, 3, 0, .5), Span(3, 7, .5, 1.5)])
        g, _gap = Renderer.sub_row(project.style, line, 'original', 0)
        marked = sorted({(run.begin, run.end, run.span_index) for run in g.runs if run.span_index >= 0})
        self.assertEqual([(b, e, i) for b, e, i in marked], [(1, 4, 0), (4, 8, 1)])  # "(" shifts them by one.


def mouse(widget, kind, point, buttons=Qt.MouseButton.LeftButton):
    button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
    event = QMouseEvent(kind, QPointF(point), widget.mapToGlobal(QPointF(point)), button, buttons,
                        Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, event)


class TextsTabTests(unittest.TestCase):
    def setUp(self):
        self.w = MainWindow(demo=False, recover=False)
        self.w.resize(1400, 900)
        self.w.project = Project(duration=10, cues=[Cue(start=0, end=4, original='Utopia koisuru utopia',
                                                        subs=[SubLine(start=1, end=3, original='koisuru')])])
        self.w.refresh_all()
        self.w.table.selectRow(0)
        self.w.show()
        APP.processEvents()

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        APP.processEvents()

    def open_texts(self):
        self.w.tabs.setCurrentWidget(self.w.overlay_tab)
        APP.processEvents()

    def test_tab_swaps_list_and_timeline(self):
        w = self.w
        self.assertEqual((w.list_stack.currentIndex(), w.wave_stack.currentIndex()), (0, 0))
        self.open_texts()
        self.assertEqual((w.list_stack.currentIndex(), w.wave_stack.currentIndex()), (1, 1))
        self.assertTrue(w.marks_row.isHidden())
        self.assertTrue(w.preview.overlay_mode)
        w.tabs.setCurrentIndex(0)
        self.assertEqual((w.list_stack.currentIndex(), w.wave_stack.currentIndex()), (0, 0))
        self.assertFalse(w.marks_row.isHidden())
        self.assertFalse(w.preview.overlay_mode)

    def test_overlapping_texts_get_their_own_layer(self):
        w = self.w
        self.open_texts()
        w.seek(2)
        w.add_overlay()
        w.add_overlay()
        w.seek(6)
        w.add_overlay()
        self.assertEqual([o.layer for o in w.project.overlays], [0, 1, 0])
        self.assertEqual(w.overlay_table.rowCount(), 3)
        self.assertEqual(w.overlay_timeline.lanes, 3)  # Two layers plus an empty one on top.
        w.delete_overlay()
        self.assertEqual(len(w.project.overlays), 2)
        w.undo()
        self.assertEqual(len(w.project.overlays), 3)

    def test_a_new_text_shows_at_once(self):
        w = self.w
        self.open_texts()
        for t in (1.0, 5.0):  # Every new text, not only the first.
            w.seek(t)
            w.add_overlay()
            overlay = w.project.overlays[-1]
            self.assertEqual(overlay.start, t)
            self.assertEqual(overlay_alpha(overlay, w.position), 1)

    def test_typing_edits_the_text(self):
        w = self.w
        self.open_texts()
        w.add_overlay()
        w.overlay_text.setPlainText('Cafetería\n«Luna»')
        self.assertEqual(w.project.overlays[0].text, 'Cafetería\n«Luna»')
        self.assertIn('Cafetería ↵ «Luna»', w.overlay_table.item(0, 4).text())

    def test_drag_in_the_preview(self):
        w = self.w
        self.open_texts()
        w.seek(1)
        w.add_overlay()
        overlay = w.project.overlays[0]
        overlay.text, overlay.x, overlay.y = 'Cartel', .5, .5
        preview = w.preview
        scale, dx, dy = preview.canvas_transform()
        s = w.project.style

        def widget(canvas):
            return QPointF(dx + canvas.x() * scale, dy + canvas.y() * scale)

        center = widget(QPointF(s.width / 2, s.height / 2))
        steps = len(w.history)
        mouse(preview, QEvent.Type.MouseButtonPress, center)
        mouse(preview, QEvent.Type.MouseMove, center + QPointF(40, 20))
        mouse(preview, QEvent.Type.MouseButtonRelease, center + QPointF(40, 20), Qt.MouseButton.NoButton)
        self.assertAlmostEqual(overlay.x, .5 + 40 / scale / s.width, places=3)
        self.assertAlmostEqual(overlay.y, .5 + 20 / scale / s.height, places=3)
        self.assertEqual(len(w.history), steps + 1)  # One undo step for the whole drag.
        self.assertAlmostEqual(w.overlay_controls['x'].value(), overlay.x * 100, places=1)

        corner, knob = preview.overlay_handles(overlay)
        size = overlay.size
        mouse(preview, QEvent.Type.MouseButtonPress, widget(corner))
        far = widget(QPointF(corner.x() + (corner.x() - overlay.x * s.width), corner.y() + (corner.y() - overlay.y * s.height)))
        mouse(preview, QEvent.Type.MouseMove, far)
        mouse(preview, QEvent.Type.MouseButtonRelease, far, Qt.MouseButton.NoButton)
        self.assertAlmostEqual(overlay.size, size * 2, delta=2)  # Twice as far from the centre.

        _corner, knob = preview.overlay_handles(overlay)  # The knob rose with the bigger text.
        mouse(preview, QEvent.Type.MouseButtonPress, widget(knob))
        right = widget(QPointF(overlay.x * s.width + 200, overlay.y * s.height))
        mouse(preview, QEvent.Type.MouseMove, right)
        mouse(preview, QEvent.Type.MouseButtonRelease, right, Qt.MouseButton.NoButton)
        self.assertAlmostEqual(overlay.rotation, 90, delta=.5)  # The knob pointed right: a quarter turn.
        w.undo()
        self.assertAlmostEqual(w.project.overlays[0].rotation, 0)

    def test_font_hover_previews_without_applying(self):
        w = self.w
        self.open_texts()
        w.add_overlay()
        overlay = w.project.overlays[0]
        w.overlay_font_own.setChecked(True)
        chosen = overlay.font
        w.overlay_font.fontHovered.emit('Hover Test Family')
        self.assertEqual(w.preview.effective_project().overlays[0].font, 'Hover Test Family')
        self.assertEqual(overlay.font, chosen)  # Only the preview changes.
        w.overlay_font.previewEnded.emit()
        self.assertEqual(w.preview.effective_project().overlays[0].font, chosen)
        w.sub_index = 0
        w.refresh_blocks()
        w.sub_font_own.setChecked(True)
        w.sub_font_combo.fontHovered.emit('Hover Test Family')
        self.assertEqual(w.preview.effective_project().cues[0].subs[0].font, 'Hover Test Family')
        self.assertNotEqual(w.project.cues[0].subs[0].font, 'Hover Test Family')
        w.sub_font_combo.previewEnded.emit()
        self.assertIsNone(w.preview.preview_patch)

    def test_timeline_moves_time_and_layer(self):
        w = self.w
        self.open_texts()
        w.seek(1)
        w.add_overlay()
        w.overlay_bar_moved(0, 4.0, 6.5, 3)
        overlay = w.project.overlays[0]
        self.assertEqual((overlay.start, overlay.end, overlay.layer), (4.0, 6.5, 3))
        self.assertEqual(w.overlay_timeline.lanes, 5)

    def test_ctrl_m_times_the_text_in_this_tab(self):
        w = self.w
        self.open_texts()
        w.seek(1)
        w.add_overlay()
        cue_start = w.project.cues[0].start
        w.seek(2.5)
        w.mark_next()
        w.seek(3.25)
        w.mark_end()
        overlay = w.project.overlays[0]
        self.assertEqual((overlay.start, overlay.end), (2.5, 3.25))
        self.assertEqual(w.project.cues[0].start, cue_start)  # The phrase is untouched.

    def test_syllables_on_a_sub_line(self):
        w = self.w
        cue = w.project.cues[0]
        line = cue.subs[0]
        w.choose_span_owner(line)
        self.assertIs(w.span_owner(), line)
        self.assertEqual(w.span_text.toPlainText(), 'koisuru')
        cursor = w.span_text.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(3, QTextCursor.MoveMode.KeepAnchor)
        w.span_text.setTextCursor(cursor)
        w.mark_selection()
        self.assertEqual([(s.begin, s.end) for s in line.original_spans], [(0, 3)])
        self.assertEqual(cue.original_spans, [])  # Not on the phrase.
        self.assertEqual(w.span_table.rowCount(), 1)
        w.sub_index = 0
        with mock.patch.object(w.statusBar(), 'showMessage'):
            w.set_sub_value('original', 'koishite')
        self.assertEqual(line.original_spans, [])  # A new text needs new marks.


if __name__ == '__main__':
    unittest.main()
