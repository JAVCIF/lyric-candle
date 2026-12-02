"""1.4: per-track effects, block palettes, mid-phrase palette changes and backing vocals."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
os.environ.setdefault('LYRIC_CANDLE_LANG', 'es')
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication

from lyric_candle.app import MainWindow
from lyric_candle.model import ColorChange, Cue, Palette, Project, SubLine, from_dict, retime_cue, to_dict
from lyric_candle.render import Renderer, cue_colors, track_style

APP = QApplication.instance() or QApplication([])
CHORUS = Palette(uid='coro', name='Coro', fill='#fff1c9', painted='#ff5a6e', outline='#5a0f22', outline_width=3.0,
                 effect_color='#00ff00')


def song(**style):
    cue = Cue(start=0, end=6, original='Kimi to issho ni', translation='Contigo siempre')
    project = Project(duration=10, cues=[cue], palettes=[Palette(**vars(CHORUS))])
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


def track_box(project, track_index, t_cue=None):
    r = Renderer()
    cue = project.cues[0] if t_cue is None else t_cue
    lines, positions = r.cue_geometry(project, cue)
    g, (x, y) = lines[track_index][2], positions[track_index]
    return y - g.ascent, y + g.descent, x, x + g.width


class ModelTests(unittest.TestCase):
    def test_round_trip(self):
        p = song(effects_scope='track', track_effects={'translation': {'mode': 'fade', 'fade_in': .5}},
                 sub_position='above', sub_size=20, sub_parentheses=False)
        cue = p.cues[0]
        cue.palette = 'coro'
        cue.color_changes = [ColorChange(2, '', .3)]
        cue.subs = [SubLine(start=1, end=8, original='ah', translation='oh', palette='coro')]
        loaded = from_dict(to_dict(p))
        self.assertEqual(to_dict(loaded)['palettes'], to_dict(p)['palettes'])
        self.assertEqual(to_dict(loaded)['cues'], to_dict(p)['cues'])
        s = loaded.style
        self.assertEqual((s.effects_scope, s.track_effects, s.sub_position, s.sub_size, s.sub_parentheses),
                         ('track', {'translation': {'mode': 'fade', 'fade_in': .5}}, 'above', 20, False))

    def test_older_projects_and_hand_edited_values(self):
        data = to_dict(song())
        for key in ('palettes',):
            del data[key]
        for key in ('palette', 'color_changes', 'subs'):
            del data['cues'][0][key]
        for key in ('effects_scope', 'track_effects', 'sub_position', 'sub_size', 'sub_parentheses'):
            del data['style'][key]
        loaded = from_dict(data)  # A 1.3 project.
        self.assertEqual((loaded.palettes, loaded.cues[0].subs, loaded.style.effects_scope), ([], [], 'global'))
        data = to_dict(song())
        data['palettes'] = [{'uid': 'a', 'fill': 'red', 'outline_width': -1}, {'uid': 'a'}, 'x']
        data['cues'][0].update(palette='missing', color_changes=[{'time': 3, 'palette': 'zz'}, {'time': -1}, {'time': 1}],
                               subs=[{'start': 2, 'end': 1}, {'start': 1, 'end': 2, 'original': 'ok'}])
        data['style'].update(effects_scope='both', sub_position='left', sub_size=500,
                             track_effects={'original': {'mode': 'x', 'lift': 5, 'font': 'Arial'}, 'other': {}})
        loaded = from_dict(data)
        self.assertEqual([(p.uid, p.fill, p.outline_width) for p in loaded.palettes], [('a', '#f1f4ff', 2.5)])
        cue = loaded.cues[0]
        self.assertEqual(cue.palette, '')
        self.assertEqual([(c.time, c.palette) for c in cue.color_changes], [(1, ''), (3, '')])
        self.assertEqual([s.original for s in cue.subs], ['ok'])
        s = loaded.style
        self.assertEqual((s.effects_scope, s.sub_position, s.sub_size, s.track_effects),
                         ('global', 'below', 26, {'original': {'lift': 5}}))

    def test_retiming_a_phrase_moves_its_palette_changes(self):
        cue = Cue(start=0, end=4, color_changes=[ColorChange(2, '', 1)])
        cue.end = 8
        retime_cue(cue, 4)
        self.assertEqual((cue.color_changes[0].time, cue.color_changes[0].fade), (4, 2))


class RenderTests(unittest.TestCase):
    def test_track_style_only_when_per_track(self):
        s = song(track_effects={'translation': {'mode': 'fade'}}).style
        self.assertEqual(track_style(s, 'translation').mode, 'repaint')
        s.effects_scope = 'track'
        self.assertEqual((track_style(s, 'translation').mode, track_style(s, 'original').mode), ('fade', 'repaint'))

    def test_palette_change_switches_and_blends(self):
        p = song()
        cue = p.cues[0]
        cue.color_changes = [ColorChange(2, 'coro', 1)]
        s = p.style
        self.assertEqual(cue_colors(p, cue, 1.9, s)['fill'], s.fill)
        self.assertEqual(cue_colors(p, cue, 3.5, s)['painted'], '#ff5a6e')
        half = cue_colors(p, cue, 2.5, s)
        self.assertNotIn(half['painted'], (s.painted, '#ff5a6e'))
        self.assertAlmostEqual(half['outline_width'], (s.outline_width + 3.0) / 2)
        cue.color_changes = [ColorChange(2, 'coro', 0)]
        self.assertEqual(cue_colors(p, cue, 2.0, s)['fill'], '#fff1c9')  # Hard cut.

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

    def test_backing_vocal_sits_below_the_block_and_outlives_the_phrase(self):
        p = song(layout='two')
        p.cues[0].subs = [SubLine(start=1, end=9, original='ah ah')]
        r = Renderer()
        (g, (x, y)), = r.sub_layout(p, p.cues[0], p.cues[0].subs[0])
        bottom = track_box(p, 1)[1]
        self.assertGreater(y - g.ascent, bottom)
        image = r.frame(p, 8)  # The phrase has ended; the backing vocal is still there.
        self.assertTrue(colours(image, y - g.ascent, y + g.descent, x, x + g.width))
        self.assertFalse(colours(image, *track_box(p, 0)))
        self.assertFalse(colours(r.frame(p, .5), y - g.ascent, y + g.descent, x, x + g.width))  # Not yet.

    def test_backing_vocal_text_and_flip(self):
        p = song(position='center_bottom', layout='one')
        line = SubLine(start=0, end=2, original='ah', translation='oh')
        p.cues[0].subs = [line]
        r = Renderer()
        rows = r.sub_layout(p, p.cues[0], line)
        self.assertEqual(len(rows), 1)  # One-line layout: only the main track.
        g, (_, y) = rows[0]
        self.assertLess(y + g.descent, track_box(p, 0)[0])  # No room below: flipped above.
        self.assertEqual(r.sub_layout(p, p.cues[0], SubLine(start=0, end=1)), [])
        p.style.sub_parentheses = False
        self.assertLess(r.sub_layout(p, p.cues[0], line)[0][0].width, g.width)  # No «( )».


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

    def test_effects_per_track(self):
        w = self.w
        s = w.project.style
        w.style_controls['effects_scope'].setCurrentIndex(1)
        self.assertEqual(s.track_effects['original']['mode'], 'repaint')  # Starts as a copy.
        self.assertFalse(w.effect_track_combo.isHidden())  # Shown only per track.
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

    def test_palette_change_at_the_playhead(self):
        w = self.w
        w.seek(2.5)
        w.add_color_change()
        cue = w.project.cues[0]
        self.assertEqual([(c.time, c.palette) for c in cue.color_changes], [(2.5, 'coro')])
        w.change_fade.setValue(.4)
        w.change_time.setValue(1)
        self.assertEqual((cue.color_changes[0].time, cue.color_changes[0].fade), (1, .4))
        w.remove_color_change()
        self.assertEqual(cue.color_changes, [])
        w.undo()
        self.assertEqual(len(w.project.cues[0].color_changes), 1)

    def test_backing_vocals_editor(self):
        w = self.w
        w.seek(3)
        w.add_sub()
        cue = w.project.cues[0]
        line = cue.subs[0]
        self.assertEqual((line.start, line.end, w.table.item(0, 5).text()), (3, 5, '↳1'))
        w.sub_original.setText('ah ah')
        w.sub_original.editingFinished.emit()
        w.seek(7.5)
        w.mark_sub('end')  # May outlive its phrase.
        self.assertEqual((line.original, line.end), ('ah ah', 7.5))
        w.seek(8)
        w.mark_sub('start')  # After its end: refused.
        self.assertEqual(line.start, 3)
        w.sub_start.setValue(9)  # Invalid interval typed: ignored.
        self.assertEqual(line.start, 3)
        w.remove_sub()
        self.assertEqual(cue.subs, [])
        w.undo()
        self.assertEqual(len(w.project.cues[0].subs), 1)

    def test_offset_moves_backing_vocals_and_marking_ignores_them(self):
        w = self.w
        w.project.cues[0].subs = [SubLine(start=1, end=2, original='ah')]
        with mock.patch('PySide6.QtWidgets.QInputDialog.getDouble', return_value=(1.5, True)):
            w.offset_cues()
        line = w.project.cues[0].subs[0]
        self.assertEqual((line.start, line.end), (2.5, 3.5))
        w.table.selectRow(0)
        w.seek(2)
        w.mark_next()
        self.assertEqual(w.mark_target(), 1)  # The next phrase, not the backing vocal.


if __name__ == '__main__':
    unittest.main()
