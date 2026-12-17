"""1.4: per-track effects, palettes tab (blocks and colour ranges) and sub-lines tab."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
os.environ.setdefault('LYRIC_CANDLE_LANG', 'es')
import unittest
from unittest import mock

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from lyric_candle.app import MainWindow
from lyric_candle.model import (
    ColorMark,
    ColorRange,
    Cue,
    Palette,
    Project,
    SubLine,
    add_span,
    from_dict,
    retime_cue,
    text_area,
    to_dict,
)
from lyric_candle import render as render_module
from lyric_candle.render import Renderer, cue_colors, mark_palette, phrase_bases, track_style
from lyric_candle.widgets import RangeTimeline, TimelineBar

APP = QApplication.instance() or QApplication([])
CHORUS = dict(uid='coro', name='Coro', fill='#fff1c9', painted='#ff5a6e', outline='#5a0f22', outline_width=3.0,
              effect_color='#00ff00')


def song(**style):
    cue = Cue(start=0, end=6, original='Kimi to issho ni', translation='Contigo siempre')
    project = Project(duration=10, cues=[cue], palettes=[Palette(**CHORUS)])
    s = project.style
    s.width, s.height, s.position, s.mode, s.outline_width = 640, 360, 'center', 'repaint', 0
    for key, value in style.items():
        setattr(s, key, value)
    return project


def colours(image, top, bottom, left, right):
    """Set of #rrggbb of the bright pixels in a box."""
    found = set()
    for y in range(max(0, int(top)), min(image.height(), int(bottom))):
        for x in range(max(0, int(left)), min(image.width(), int(right))):
            c = image.pixelColor(x, y)
            if c.lightness() > 120:
                found.add(c.name())
    return found


def track_box(project, index):
    lines, positions = Renderer().cue_geometry(project, project.cues[0])
    g, (x, y) = lines[index][2], positions[index]
    return y - g.ascent, y + g.descent, x, x + g.width


class ModelTests(unittest.TestCase):
    def test_round_trip(self):
        p = song(effects_scope='track', track_effects={'translation': {'mode': 'fade', 'fade_in': .5}},
                 sub_position='above', sub_size=20, sub_parentheses=False)
        cue = p.cues[0]
        cue.palette = 'coro'
        cue.color_ranges = [ColorRange(2, 4, '', .3)]
        cue.subs = [SubLine(start=1, end=8, original='ah', translation='oh', palette='coro', position='below')]
        loaded = from_dict(to_dict(p))
        self.assertEqual(to_dict(loaded)['palettes'], to_dict(p)['palettes'])
        self.assertEqual(to_dict(loaded)['cues'], to_dict(p)['cues'])
        s = loaded.style
        self.assertEqual((s.effects_scope, s.track_effects, s.sub_position, s.sub_size, s.sub_parentheses),
                         ('track', {'translation': {'mode': 'fade', 'fade_in': .5}}, 'above', 20, False))

    def test_older_projects_and_hand_edited_values(self):
        data = to_dict(song())
        del data['palettes']
        for key in ('palette', 'color_ranges', 'subs'):
            del data['cues'][0][key]
        for key in ('effects_scope', 'track_effects', 'sub_position', 'sub_size', 'sub_parentheses'):
            del data['style'][key]
        loaded = from_dict(data)  # A 1.3 project.
        self.assertEqual((loaded.palettes, loaded.cues[0].subs, loaded.style.effects_scope), ([], [], 'global'))
        data = to_dict(song())
        data['palettes'] = [{'uid': 'a', 'fill': 'red', 'outline_width': -1}, {'uid': 'a'}, 'x']
        data['cues'][0].update(palette='missing',
                               color_ranges=[{'start': 3, 'end': 4, 'palette': 'zz'}, {'start': 2, 'end': 1}, {'start': 1, 'end': 2}],
                               subs=[{'start': 2, 'end': 1}, {'start': 1, 'end': 2, 'original': 'ok', 'position': 'left'}])
        data['style'].update(effects_scope='both', sub_position='left', sub_size=500,
                             track_effects={'original': {'mode': 'x', 'lift': 5, 'font': 'Arial'}, 'other': {}})
        loaded = from_dict(data)
        self.assertEqual([(p.uid, p.fill, p.outline_width) for p in loaded.palettes], [('a', '#f1f4ff', 2.5)])
        cue = loaded.cues[0]
        self.assertEqual(cue.palette, '')
        self.assertEqual([(c.start, c.end, c.palette) for c in cue.color_ranges], [(1, 2, ''), (3, 4, '')])
        self.assertEqual([(s.original, s.position) for s in cue.subs], [('ok', '')])
        s = loaded.style
        self.assertEqual((s.effects_scope, s.sub_position, s.sub_size, s.track_effects),
                         ('global', 'auto', 26, {'original': {'lift': 5}}))

    def test_retiming_a_phrase_scales_its_colour_ranges(self):
        cue = Cue(start=0, end=4, color_ranges=[ColorRange(1, 2, '', .5)])
        cue.end = 8
        retime_cue(cue, 4)
        r = cue.color_ranges[0]
        self.assertEqual((r.start, r.end, r.fade), (2, 4, 1))


class RenderTests(unittest.TestCase):
    def test_track_style_only_when_per_track(self):
        s = song(track_effects={'translation': {'mode': 'fade'}}).style
        self.assertEqual(track_style(s, 'translation').mode, 'repaint')
        s.effects_scope = 'track'
        self.assertEqual((track_style(s, 'translation').mode, track_style(s, 'original').mode), ('fade', 'repaint'))

    def test_colour_range_holds_until_the_phrase_ends(self):
        p = song()
        cue = p.cues[0]
        cue.color_ranges = [ColorRange(2, 4, 'coro', 0)]
        s = p.style
        self.assertEqual(cue_colors(p, cue, 1.9, s)['painted'], s.painted)
        self.assertEqual(cue_colors(p, cue, 2.0, s)['painted'], '#ff5a6e')  # Hard cut in...
        self.assertEqual(cue_colors(p, cue, 5.5, s)['painted'], '#ff5a6e')  # ...and it holds.
        cue.color_ranges[0].fade = 1
        half = cue_colors(p, cue, 2.5, s)
        self.assertNotIn(half['painted'], (s.painted, '#ff5a6e'))
        self.assertAlmostEqual(half['outline_width'], (s.outline_width + 3.0) / 2)
        self.assertEqual(cue_colors(p, cue, 5.0, s)['painted'], '#ff5a6e')

    def test_colour_range_that_releases_comes_back(self):
        p = song()
        cue = p.cues[0]
        cue.color_ranges = [ColorRange(2, 4, 'coro', 0, release=True)]
        s = p.style
        self.assertEqual(cue_colors(p, cue, 3.0, s)['painted'], '#ff5a6e')
        self.assertEqual(cue_colors(p, cue, 4.0, s)['painted'], s.painted)
        cue.color_ranges[0].fade = 1
        self.assertNotIn(cue_colors(p, cue, 3.5, s)['painted'], (s.painted, '#ff5a6e'))  # Fading back out.

    def test_colour_mark_only_this_part(self):
        p = song(layout='one', position='center')
        text = p.cues[0].original = "You're going to die"
        p.cues[0].color_marks = [ColorMark('original', text.index('die'), len(text), 'coro', False)]
        p.cues.append(Cue(start=6, end=9, original='Sigue normal', translation=''))
        r = Renderer()
        image = r.frame(p, 5.99)
        found = colours(image, *track_box(p, 0))
        self.assertIn('#ff5a6e', found)                       # «die» in the palette...
        self.assertIn(p.style.painted, found)                 # ...the rest as usual.
        lines, positions = r.cue_geometry(p, p.cues[0])
        runs = lines[0][2].runs
        self.assertIn(text.index('die'), {run.begin for run in runs})  # The mark cuts the runs.
        self.assertEqual(phrase_bases(p)[p.cues[1].uid], '')  # The next phrase is not affected.

    def test_colour_mark_from_here_on_carries_until_a_block(self):
        p = song()
        text = p.cues[0].original = 'Utopia koisuru utopia'
        p.cues[0].color_marks = [ColorMark('original', text.index('suru'), text.index('suru') + 4, 'coro', True)]
        p.cues += [Cue(start=6, end=9, original='Hereda'), Cue(start=9, end=12, original='Bloque', palette='coro'),
                   Cue(start=12, end=14, original='Normal')]
        p.palettes.append(Palette(uid='verde', painted='#00aa00'))
        p.cues[2].palette = 'verde'
        bases = phrase_bases(p)
        self.assertEqual([bases[c.uid] for c in p.cues], ['', 'coro', 'verde', ''])
        lines, _ = Renderer().cue_geometry(p, p.cues[0])
        marks = p.cues[0].color_marks
        uids = [mark_palette(marks, run) for run in lines[0][2].runs]
        self.assertEqual(uids[0], None)            # Before the mark: its own colours.
        self.assertEqual(uids[-1], 'coro')         # After a «from here on» mark: carried.

    def test_block_palette_colours_the_phrase(self):
        p = song()
        p.cues[0].palette = 'coro'
        image = Renderer().frame(p, 5.9)  # Fully repainted.
        self.assertIn('#ff5a6e', colours(image, *track_box(p, 0)))
        self.assertNotIn(p.style.painted, colours(image, *track_box(p, 0)))

    def test_per_track_effects_render_each_track_its_own_way(self):
        p = song(effects_scope='track', track_effects={'translation': {'mode': 'fade', 'fade_in': 0, 'fade_out': 0}})
        image = Renderer().frame(p, 5.9)
        self.assertIn(p.style.painted, colours(image, *track_box(p, 0)))      # Original: repainted.
        self.assertNotIn(p.style.painted, colours(image, *track_box(p, 1)))   # Translation: never repainted.
        self.assertIn(p.style.fill, colours(image, *track_box(p, 1)))

    def sub_parts(self, position, mode, line_mode=''):
        p = song(position=position, sub_position=mode)
        line = SubLine(start=1, end=5, original='ah ah', translation='oh oh', position=line_mode)
        p.cues[0].subs = [line]
        r = Renderer()
        lines, positions = r.cue_geometry(p, p.cues[0])
        mains = [(y - g.ascent, y + g.descent) for (_, _, g), (_, y) in zip(lines, positions)]
        parts = [(y - g.ascent, y + g.descent) for g, (_, y) in r.sub_layout(p, p.cues[0], line)]
        return p, mains, parts

    def test_both_below_moves_the_bottom_line_up(self):
        p, mains, parts = self.sub_parts('left_split', 'below')
        y1 = text_area(p.style)[3]
        self.assertTrue(all(part[0] >= main[1] for part, main in zip(parts, mains)))  # Each below its line.
        self.assertLessEqual(parts[1][1], y1 + .5)                                     # Room was made.
        self.assertLess(mains[1][1], track_box(song(position='left_split'), 1)[1])     # The translation moved up.

    def test_both_above_moves_the_top_line_down(self):
        p, mains, parts = self.sub_parts('left_split', 'above')
        self.assertTrue(all(part[1] <= main[0] for part, main in zip(parts, mains)))
        self.assertGreaterEqual(parts[0][0], text_area(p.style)[1] - .5)

    def test_automatic_keeps_the_previous_behaviour(self):
        _p, mains, parts = self.sub_parts('left_split', 'auto')
        self.assertGreaterEqual(parts[0][0], mains[0][1])  # Original part below the original...
        self.assertLessEqual(parts[1][1], mains[1][0])     # ...translation part above the translation.
        _p, mains, parts = self.sub_parts('left_split', 'auto', 'above')  # Per sub-line setting wins.
        self.assertLessEqual(parts[1][1], mains[1][0])
        self.assertLessEqual(parts[0][1], mains[0][0])

    def test_centred_stacked_lines_always_go_outside(self):
        for mode in ('auto', 'below', 'above'):
            with self.subTest(mode=mode):
                _p, mains, parts = self.sub_parts('center', mode)
                self.assertLessEqual(parts[0][1], mains[0][0])   # Above the original.
                self.assertGreaterEqual(parts[1][0], mains[1][1])  # Below the translation.

    def test_sub_line_only_on_one_line_and_its_own_font(self):
        p = song(position='left_split')
        line = SubLine(start=0, end=2, original='ah', translation='oh', tracks='translation')
        p.cues[0].subs = [line]
        r = Renderer()
        parts = r.sub_layout(p, p.cues[0], line)
        self.assertEqual(len(parts), 1)
        self.assertGreater(parts[0][1][1], track_box(p, 0)[1])  # By the translation, not by the original.
        families = []
        real = render_module.geometry
        with mock.patch.object(render_module, 'geometry', side_effect=lambda *a, **k: (families.append(a[1]), real(*a, **k))[1]):
            Renderer.sub_row(p.style, line, 'translation', 1)
            p.style.sub_font = 'Serif'
            Renderer.sub_row(p.style, line, 'translation', 1)
            line.font = 'Monospace'
            Renderer.sub_row(p.style, line, 'translation', 1)
        self.assertEqual(families, [p.style.font, 'Serif', 'Monospace'])

    def test_sub_line_outlives_the_phrase(self):
        p = song(layout='one', position='center')
        line = SubLine(start=1, end=9, original='ah ah')
        p.cues[0].subs = [line]
        r = Renderer()
        (g, (x, y)), = r.sub_layout(p, p.cues[0], line)
        box = (y - g.ascent, y + g.descent, x, x + g.width)
        self.assertTrue(colours(r.frame(p, 8), *box))
        self.assertFalse(colours(r.frame(p, 8), *track_box(p, 0)))
        self.assertFalse(colours(r.frame(p, .5), *box))
        self.assertEqual(r.sub_layout(p, p.cues[0], SubLine(start=0, end=1)), [])


class TimelineTests(unittest.TestCase):
    def test_click_seeks_and_dragging_an_edge_changes_the_bar(self):
        timeline = RangeTimeline(1)
        timeline.resize(600, 60)
        timeline.span = (10.0, 16.0)
        timeline.bars = [TimelineBar(0, 12, 13, '#ff0000', 'Coro')]
        seeks, selected, changed = [], [], []
        timeline.seekRequested.connect(seeks.append)
        timeline.barSelected.connect(selected.append)
        timeline.barChanged.connect(lambda i, a, b: changed.append((i, a, b)))
        timeline.show()
        y = round(timeline.lane_rect(0).center().y())
        QTest.mouseClick(timeline, Qt.MouseButton.LeftButton, pos=QPoint(round(timeline.time_x(15)), y))
        self.assertAlmostEqual(seeks[-1], 15, delta=.02)
        self.assertEqual(selected, [])
        edge = QPoint(round(timeline.time_x(13)), y)
        QTest.mousePress(timeline, Qt.MouseButton.LeftButton, pos=edge)
        QTest.mouseMove(timeline, QPoint(round(timeline.time_x(14)), y))
        QTest.mouseRelease(timeline, Qt.MouseButton.LeftButton, pos=QPoint(round(timeline.time_x(14)), y))
        self.assertEqual(selected, [0])
        self.assertEqual(changed[0][0], 0)
        self.assertAlmostEqual(changed[0][1], 12)
        self.assertAlmostEqual(changed[0][2], 14, delta=.02)
        timeline.position = 11  # Dragging the ball scrubs continuously.
        seeks.clear()
        QTest.mousePress(timeline, Qt.MouseButton.LeftButton, pos=QPoint(round(timeline.time_x(11)), y))
        QTest.mouseMove(timeline, QPoint(round(timeline.time_x(11.5)), y))
        QTest.mouseMove(timeline, QPoint(round(timeline.time_x(12.5)), y))
        QTest.mouseRelease(timeline, Qt.MouseButton.LeftButton, pos=QPoint(round(timeline.time_x(12.5)), y))
        self.assertGreaterEqual(len(seeks), 3)
        self.assertAlmostEqual(seeks[-1], 12.5, delta=.02)
        self.assertEqual(len(changed), 1)  # The bar under the ball did not move.
        timeline.close()


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.w = MainWindow(demo=False, recover=False)
        p = song()
        p.cues.append(Cue(start=6, end=9, original='Otra', translation='Otra'))
        self.w.project = p
        self.w.reset_marking()
        self.w.reset_text_editors()
        self.w.refresh_all()
        self.w.table.selectRow(0)
        self.w.history.clear()

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        APP.processEvents()

    def test_tabs(self):
        w = self.w
        self.assertEqual([w.tabs.tabText(i) for i in range(w.tabs.count())][-4:], ['Paletas', 'Subfrases', 'Textos', 'Efectos'])

    def test_effects_per_track(self):
        w = self.w
        s = w.project.style
        w.style_controls['effects_scope'].setCurrentIndex(1)
        self.assertEqual(s.track_effects['original']['mode'], 'repaint')  # Starts as a copy.
        self.assertFalse(w.effect_track_combo.isHidden())
        w.effect_track_combo.setCurrentIndex(1)
        w.mode_combo.setCurrentIndex(w.mode_combo.findData('fade'))
        self.assertEqual((s.track_effects['translation']['mode'], s.track_effects['original']['mode'], s.mode),
                         ('fade', 'repaint', 'repaint'))
        w.effect_track_combo.setCurrentIndex(0)
        self.assertEqual(w.mode_combo.currentData(), 'repaint')  # Controls show the edited track.
        w.undo()
        self.assertEqual(w.project.style.track_effects['translation']['mode'], 'repaint')
        w.undo()
        self.assertEqual(w.project.style.effects_scope, 'global')

    def test_palettes_assign_rename_delete(self):
        w = self.w
        w.project.palettes.clear()
        w.refresh_all()
        w.new_palette()
        palette = w.project.palettes[0]
        w.palette_controls['painted'].changed.emit('#123456')
        self.assertEqual(palette.painted, '#123456')
        with mock.patch('lyric_candle.window.blocks.QInputDialog.getText', return_value=('Coro', True)):
            w.rename_palette()
        w.cue_palette_combo.setCurrentIndex(w.cue_palette_combo.findData(palette.uid))
        self.assertEqual((w.project.cues[0].palette, w.table.item(0, 5).text()), (palette.uid, 'Coro'))
        w.block_from.setValue(1)
        w.block_to.setValue(2)
        w.assign_palette_range()
        self.assertTrue(all(c.palette == palette.uid for c in w.project.cues))
        w.delete_palette()
        self.assertEqual([c.palette for c in w.project.cues], ['', ''])
        w.undo()
        self.assertEqual([c.palette for c in w.project.cues], [palette.uid] * 2)

    def test_range_release_checkbox(self):
        w = self.w
        w.project.cues[0].color_ranges = [ColorRange(1, 2, 'coro')]
        w.range_index = 0
        w.refresh_all()
        self.assertFalse(w.range_release.isChecked())
        w.range_release.setChecked(True)
        self.assertTrue(w.project.cues[0].color_ranges[0].release)

    def test_colour_range_from_start_and_end_points(self):
        w = self.w
        w.range_mark_end()  # No start yet: nothing happens.
        self.assertEqual(w.project.cues[0].color_ranges, [])
        w.seek(1.5)
        w.range_mark_start()
        self.assertAlmostEqual(w.color_timeline.marker, 1.5)
        w.seek(3)
        w.range_mark_end()
        cue = w.project.cues[0]
        self.assertEqual([(r.start, r.end, r.palette) for r in cue.color_ranges], [(1.5, 3, 'coro')])
        self.assertIsNone(w.color_timeline.marker)
        self.assertEqual(len(w.color_timeline.bars), 1)
        w.range_fade.setValue(.25)
        self.assertEqual(cue.color_ranges[0].fade, .25)
        w.move_color_range(0, 2, 5)  # Dragged on the timeline (absolute seconds).
        self.assertEqual((cue.color_ranges[0].start, cue.color_ranges[0].end), (2, 5))
        w.remove_color_range()
        self.assertEqual(cue.color_ranges, [])
        w.undo()
        self.assertEqual(len(w.project.cues[0].color_ranges), 1)

    def test_colour_mark_by_selection(self):
        w = self.w
        cue = w.project.cues[0]
        text = cue.original
        cursor = w.mark_text.textCursor()
        cursor.setPosition(text.index('issho'))
        cursor.setPosition(text.index('issho') + 5, cursor.MoveMode.KeepAnchor)
        w.mark_text.setTextCursor(cursor)
        w.mark_palette.setCurrentIndex(w.mark_palette.findData('coro'))
        w.mark_mode.setCurrentIndex(1)  # From here on.
        w.apply_color_mark()
        self.assertEqual([(m.track, m.begin, m.end, m.palette, m.carry) for m in cue.color_marks],
                         [('original', text.index('issho'), text.index('issho') + 5, 'coro', True)])
        self.assertEqual(w.table.item(1, 5).text(), '→ Coro')  # The next phrase inherits it.
        w.mark_mode.setCurrentIndex(0)  # Edits the selected mark.
        self.assertFalse(cue.color_marks[0].carry)
        self.assertEqual(w.table.item(1, 5).text(), '')
        w.remove_color_mark()
        self.assertEqual(cue.color_marks, [])
        w.undo()
        self.assertEqual(len(w.project.cues[0].color_marks), 1)

    def test_changing_text_clears_its_colour_marks(self):
        w = self.w
        cue = w.project.cues[0]
        cue.color_marks = [ColorMark('original', 0, 4, 'coro'), ColorMark('translation', 0, 3, 'coro')]
        w.refresh_all()
        with mock.patch('lyric_candle.window.cues.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes):
            w.table.item(0, 3).setText('Otro texto')
        self.assertEqual([m.track for m in w.project.cues[0].color_marks], ['translation'])

    def test_syllable_timeline_moves_a_mark(self):
        w = self.w
        cue = w.project.cues[0]
        span = add_span(cue, 'original', 0, 4)
        span.start, span.finish = .5, 1
        w.track.setCurrentIndex(w.track.findData('original'))
        w.refresh_spans()
        self.assertEqual(len(w.span_timeline.bars), 1)
        w.span_bar_changed(0, 1.5, 2.5)
        self.assertEqual((span.start, span.finish), (1.5, 2.5))
        w.undo()
        self.assertEqual(w.project.cues[0].original_spans[0].start, .5)

    def test_sub_lines_on_their_timeline(self):
        w = self.w
        w.link_selection.setChecked(True)
        w.tabs.setCurrentWidget(w.sub_tab)  # Following keeps the phrase while its sub-lines are edited.
        w.seek(3)
        w.add_sub()
        cue = w.project.cues[0]
        line = cue.subs[0]
        self.assertEqual((line.start, line.end, w.table.item(0, 5).text()), (3, 5, '↳1'))
        self.assertEqual([b.label for b in w.sub_timeline.bars][1:], ['(sin texto)'])
        self.assertFalse(w.sub_timeline.bars[0].editable)  # The phrase bar is only a reference.
        w.sub_original.setText('ah ah')
        w.sub_original.editingFinished.emit()
        w.seek(7.5)
        w.mark_sub('end')  # May outlive its phrase.
        self.assertEqual((line.original, line.end), ('ah ah', 7.5))
        self.assertGreaterEqual(w.sub_timeline.span[1], 7.5)
        w.move_sub_bar(1, 4, 8)
        self.assertEqual((line.start, line.end), (4, 8))
        w.sub_position_combo.setCurrentIndex(w.sub_position_combo.findData('above'))
        self.assertEqual(line.position, 'above')
        self.assertEqual([w.style_controls['sub_position'].itemData(i) for i in range(3)], ['auto', 'below', 'above'])
        w.remove_sub()
        self.assertEqual(cue.subs, [])
        w.undo()
        self.assertEqual(len(w.project.cues[0].subs), 1)

    def test_sub_line_scope_and_fonts_in_the_tab(self):
        w = self.w
        w.add_sub()
        line = w.project.cues[0].subs[0]
        w.sub_tracks.setCurrentIndex(w.sub_tracks.findData('original'))
        self.assertEqual(line.tracks, 'original')
        self.assertFalse(w.sub_translation.isEnabled())
        self.assertTrue(w.sub_original.isEnabled())
        w.sub_font_own.setChecked(True)
        self.assertEqual(line.font, w.sub_font_combo.currentFont().family())
        w.sub_font_own.setChecked(False)
        self.assertEqual(line.font, '')
        w.sub_style_font_own.setChecked(True)
        self.assertEqual(w.project.style.sub_font, w.sub_style_font.currentFont().family())
        w.undo()
        self.assertEqual(w.project.style.sub_font, '')

    def test_offset_moves_sub_lines_and_marking_ignores_them(self):
        w = self.w
        w.project.cues[0].subs = [SubLine(start=1, end=2, original='ah')]
        with mock.patch('PySide6.QtWidgets.QInputDialog.getDouble', return_value=(1.5, True)):
            w.offset_cues()
        line = w.project.cues[0].subs[0]
        self.assertEqual((line.start, line.end), (2.5, 3.5))
        w.table.selectRow(0)
        w.seek(2)
        w.mark_next()
        self.assertEqual(w.mark_target(), 1)  # The next phrase, not the sub-line.


if __name__ == '__main__':
    unittest.main()
