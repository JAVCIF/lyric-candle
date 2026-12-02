"""1.4: per-track effects, palettes tab (blocks and colour ranges) and sub-lines tab."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
os.environ.setdefault('LYRIC_CANDLE_LANG', 'es')
import unittest
from unittest import mock

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lyric_candle.app import MainWindow
from lyric_candle.model import ColorRange, Cue, Palette, Project, SubLine, from_dict, retime_cue, to_dict
from lyric_candle.render import Renderer, cue_colors, track_style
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
                         ('global', 'below', 26, {'original': {'lift': 5}}))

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

    def test_colour_range_switches_and_comes_back(self):
        p = song()
        cue = p.cues[0]
        cue.color_ranges = [ColorRange(2, 4, 'coro', 0)]
        s = p.style
        self.assertEqual(cue_colors(p, cue, 1.9, s)['painted'], s.painted)
        self.assertEqual(cue_colors(p, cue, 2.0, s)['painted'], '#ff5a6e')  # Hard cut in...
        self.assertEqual(cue_colors(p, cue, 4.0, s)['painted'], s.painted)   # ...and back to the block.
        cue.color_ranges[0].fade = 1
        half = cue_colors(p, cue, 2.5, s)
        self.assertNotIn(half['painted'], (s.painted, '#ff5a6e'))
        self.assertAlmostEqual(half['outline_width'], (s.outline_width + 3.0) / 2)
        self.assertEqual(cue_colors(p, cue, 3.0, s)['painted'], '#ff5a6e')
        self.assertNotIn(cue_colors(p, cue, 3.5, s)['painted'], (s.painted, '#ff5a6e'))  # Fading back out.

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

    def test_each_part_of_a_sub_line_sits_by_its_own_line(self):
        p = song(position='left_split')  # Main line at the top, translation at the bottom.
        line = SubLine(start=1, end=9, original='ah ah', translation='oh oh')
        p.cues[0].subs = [line]
        r = Renderer()
        (g_orig, (_, y_orig)), (g_tr, (_, y_tr)) = r.sub_layout(p, p.cues[0], line)
        top0, bottom0, _, _ = track_box(p, 0)
        top1, bottom1, _, _ = track_box(p, 1)
        self.assertGreater(y_orig - g_orig.ascent, bottom0)   # Below the original line...
        self.assertLess(y_orig + g_orig.descent, top1)
        self.assertGreater(y_tr - g_tr.ascent, top1 - 200)
        self.assertLess(y_tr + g_tr.descent, top1)            # ...translation part: no room below, above it.
        self.assertLess(g_tr.ascent, g_orig.ascent)           # Scaled like the secondary size.
        line.position = 'above'
        (_, (_, y_orig)), _ = r.sub_layout(p, p.cues[0], line)
        self.assertGreater(y_orig, 0)  # Above the top line does not fit: it stays below.
        self.assertGreater(y_orig - g_orig.ascent, bottom0)

    def test_stacked_lines_do_not_get_covered(self):
        p = song(position='center')  # Original and translation stacked in the middle.
        line = SubLine(start=0, end=2, original='ah')
        p.cues[0].subs = [line]
        (g, (_, y)), = Renderer().sub_layout(p, p.cues[0], line)
        top1 = track_box(p, 1)[0]
        top0 = track_box(p, 0)[0]
        self.assertLess(y + g.descent, top0 + 1)  # Below would cover the translation: it goes above.
        self.assertTrue(y + g.descent <= top1 or y - g.ascent >= track_box(p, 1)[1])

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
        self.assertEqual([w.tabs.tabText(i) for i in range(w.tabs.count())][-2:], ['Paletas', 'Subfrases'])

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

    def test_sub_lines_on_their_timeline(self):
        w = self.w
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
        w.remove_sub()
        self.assertEqual(cue.subs, [])
        w.undo()
        self.assertEqual(len(w.project.cues[0].subs), 1)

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
