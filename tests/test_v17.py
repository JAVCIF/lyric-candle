"""1.7: full screen with floating panels, tracking points for extra texts, and opening a
project without waiting on ffprobe (plus the freeze report)."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
os.environ.setdefault('LYRIC_CANDLE_LANG', 'es')
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtCore import QEvent, QPointF, QRect
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from lyric_candle import media
from lyric_candle.app import MainWindow
from lyric_candle.model import Cue, Overlay, OverlayKey, Project, from_dict, overlay_state, save, set_overlay_state, to_dict
from lyric_candle.render import Renderer
from lyric_candle.watchdog import HangWatchdog, breadcrumb, latest_report
from tests.test_overlays import mouse

APP = QApplication.instance() or QApplication([])


def spin(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        APP.processEvents()
        time.sleep(.01)


class TrackingModelTests(unittest.TestCase):
    def tracked(self):
        return Overlay(start=2, end=6, x=.5, y=.5, keys=[OverlayKey(0, .1, .2, 40, 0), OverlayKey(2, .5, .6, 80, 90)])

    def test_straight_line_between_points(self):
        overlay = self.tracked()
        self.assertEqual(overlay_state(overlay, 1), (.1, .2, 40, 0))  # Before: the first point.
        x, y, size, rotation = overlay_state(overlay, 3)  # Halfway between both points.
        self.assertAlmostEqual(x, .3)
        self.assertAlmostEqual(y, .4)
        self.assertEqual((size, rotation), (60, 45))
        self.assertEqual(overlay_state(overlay, 5.5), (.5, .6, 80, 90))  # After: the last one.
        self.assertEqual(overlay_state(Overlay(x=.7, y=.8, size=30, rotation=5), 1), (.7, .8, 30, 5))

    def test_editing_changes_or_adds_the_point_of_that_moment(self):
        overlay = self.tracked()
        set_overlay_state(overlay, 4.02, x=.9)  # Within the snap of the second point.
        self.assertEqual(len(overlay.keys), 2)
        self.assertEqual(overlay.keys[1].x, .9)
        set_overlay_state(overlay, 3, y=.0)  # Between points: a new one, keeping the rest.
        self.assertEqual([k.t for k in overlay.keys], [0, 1, 2])
        self.assertAlmostEqual(overlay.keys[1].x, .5)
        self.assertEqual(overlay.keys[1].y, 0)
        plain = Overlay()
        set_overlay_state(plain, 1, x=.25)
        self.assertEqual((plain.x, plain.keys), (.25, []))

    def test_round_trip_and_repair(self):
        project = Project(duration=10, overlays=[self.tracked()])
        data = to_dict(project)
        self.assertEqual(from_dict(data).overlays[0].keys, project.overlays[0].keys)
        data['overlays'][0]['keys'] += [{'t': 'x'}, {'t': 2.0, 'x': 9}, {'t': 1, 'size': 'big'}]
        keys = from_dict(data).overlays[0].keys
        self.assertEqual([k.t for k in keys], [0, 1, 2])  # Bad time dropped, one point per moment.
        self.assertEqual(keys[1].size, 48)  # Bad value: the text's own value.

    def test_render_follows_the_points(self):
        project = Project(duration=10, overlays=[Overlay(start=0, end=4, text='HHHH', size=30, color='#FF0000',
                                                         fade_in=0, fade_out=0,
                                                         keys=[OverlayKey(0, .2, .5, 30, 0), OverlayKey(2, .8, .5, 30, 0)])])
        project.style.width, project.style.height = 320, 180

        def center(t):
            image = QImage(320, 180, QImage.Format.Format_RGB32)
            image.fill(QColor('black'))
            p = QPainter(image)
            Renderer().draw(p, project, t, transparent=True)
            p.end()
            xs = [x for x in range(0, 320, 2) for y in range(0, 180, 3) if image.pixelColor(x, y).red() > 150]
            return (min(xs) + max(xs)) / 2

        self.assertAlmostEqual(center(0), 64, delta=6)
        self.assertAlmostEqual(center(1), 160, delta=6)
        self.assertAlmostEqual(center(3), 256, delta=6)


class Window(unittest.TestCase):
    def setUp(self):
        self.w = MainWindow(demo=False, recover=False)
        self.w.resize(1400, 900)
        self.w.project = Project(duration=10, cues=[Cue(start=0, end=4, original='Utopia koisuru utopia')])
        self.w.refresh_all()
        self.w.show()
        APP.processEvents()

    def tearDown(self):
        self.w.exit_fullscreen_preview()
        self.w.dirty = False
        self.w.close()
        APP.processEvents()


class TrackingWindowTests(Window):
    def text(self):
        w = self.w
        w.tabs.setCurrentWidget(w.overlay_tab)
        w.seek(1)
        w.add_overlay()
        overlay = w.project.overlays[0]
        overlay.text = 'Cartel'
        return overlay

    def test_points_from_the_panel(self):
        w = self.w
        overlay = self.text()
        w.overlay_track.setChecked(True)
        self.assertEqual(len(overlay.keys), 1)
        w.seek(3)
        w.overlay_controls['x'].setValue(80)  # A field at another moment: a second point.
        self.assertEqual(len(overlay.keys), 2)
        self.assertAlmostEqual(overlay.keys[1].x, .8)
        self.assertEqual(w.overlay_timeline.bars[0].ticks, tuple(k.t for k in overlay.keys))
        w.seek_overlay_key(-1)
        self.assertAlmostEqual(w.position, overlay.start + overlay.keys[0].t, places=2)
        self.assertAlmostEqual(w.overlay_controls['x'].value(), overlay.keys[0].x * 100, places=1)  # Fields follow.
        w.remove_overlay_key()
        self.assertEqual(len(overlay.keys), 1)
        w.undo()
        self.assertEqual(len(w.project.overlays[0].keys), 2)
        w.overlay_track.setChecked(False)  # Back to fixed: it stays where it is now.
        self.assertEqual(w.project.overlays[0].keys, [])

    def test_dragging_at_another_moment_adds_a_point(self):
        w = self.w
        overlay = self.text()
        w.overlay_track.setChecked(True)
        w.seek(3)
        preview = w.preview
        scale, dx, dy = preview.canvas_transform()
        s = w.project.style
        x, y, _size, _rotation = overlay_state(overlay, 3)
        start = QPointF(dx + x * s.width * scale, dy + y * s.height * scale)
        steps = len(w.history)
        mouse(preview, QEvent.Type.MouseButtonPress, start)
        mouse(preview, QEvent.Type.MouseMove, start + QPointF(60, 0))
        mouse(preview, QEvent.Type.MouseButtonRelease, start + QPointF(60, 0))
        self.assertEqual(len(overlay.keys), 2)
        self.assertGreater(overlay.keys[1].x, overlay.keys[0].x)
        self.assertEqual(len(w.history), steps + 1)

    def test_duplicate_does_not_share_points(self):
        w = self.w
        overlay = self.text()
        w.overlay_track.setChecked(True)
        w.duplicate_overlay()
        twin = w.project.overlays[1]
        twin.keys[0].x = .99
        self.assertNotEqual(overlay.keys[0].x, .99)


class FullscreenPanelTests(Window):
    def test_floating_panels_borrow_the_tabs(self):
        w = self.w
        w.tabs.setCurrentWidget(w.style_tab)
        names = [w.tabs.tabText(i) for i in range(w.tabs.count())]
        w.enter_fullscreen_preview()
        view = w.fullscreen_view
        self.assertIn(w.shortcut_actions[0], view.actions())  # Ctrl+… keys work in full screen.
        self.assertIs(w.wave_stack.window(), view)  # The waveform lives in the bottom bar.
        w.float_tab(w.style_tab)
        w.float_tab(w.overlay_tab)
        self.assertEqual(w.tabs.count(), len(names) - 2)
        self.assertTrue(w.texts_mode())  # Texts floating: texts can be edited on the video.
        self.assertEqual(w.wave_stack.currentIndex(), 1)
        self.assertIs(w.style_tab.window(), view)
        w.fullscreen_escape()  # Esc: the last panel first…
        self.assertEqual(len(w.floating_panels), 1)
        self.assertFalse(w.texts_mode())
        w.fullscreen_escape()
        w.fullscreen_escape()  # …then full screen itself.
        self.assertFalse(w.is_fullscreen_preview())
        self.assertEqual([w.tabs.tabText(i) for i in range(w.tabs.count())], names)
        self.assertIs(w.tabs.currentWidget(), w.style_tab)
        self.assertIs(w.wave_stack.window(), w)

    def test_tabs_return_in_order_on_exit(self):
        w = self.w
        names = [w.tabs.tabText(i) for i in range(w.tabs.count())]
        w.enter_fullscreen_preview()
        for widget in (w.overlay_tab, w.cue_tab, w.span_tab):
            w.float_tab(widget)
        w.close_floating_panel(w.floating_panels[1])  # Frase back while others still float.
        w.exit_fullscreen_preview()
        self.assertEqual([w.tabs.tabText(i) for i in range(w.tabs.count())], names)

    def test_syllables_button_floats_its_panel(self):
        w = self.w
        w.enter_fullscreen_preview()
        w.show_tab(w.span_tab)
        self.assertTrue(w.tab_open(w.span_tab))
        w.expand_span_editor()  # In full screen it just shows the panel.
        self.assertEqual(len(w.floating_panels), 1)

    def test_other_monitor_leaves_the_editor_free(self):
        w = self.w
        other = mock.Mock()
        other.geometry.return_value = QRect(w.screen().geometry().right() + 1, 0, 1280, 720)
        before = w.settings.value('fullscreen_monitor', 'same')
        w.set_fullscreen_monitor('other')
        try:
            with mock.patch.object(w, 'fullscreen_screens', return_value=[w.screen(), other]):
                w.enter_fullscreen_preview()
                self.assertIs(w._fs_screen, other)
                self.assertIs(w.wave_stack.window(), w)  # The waveform stays where you edit.
                self.assertTrue(w.space_shortcut.isEnabled())
                w.move_fullscreen_to(w.screen())  # Right-click menu: back to the editor's monitor.
                self.assertIs(w.wave_stack.window(), w.fullscreen_view)
                self.assertFalse(w.space_shortcut.isEnabled())
                w.exit_fullscreen_preview()
            self.assertIs(w.wave_stack.window(), w)
            w.set_fullscreen_monitor('same')
            with mock.patch.object(w, 'fullscreen_screens', return_value=[w.screen(), other]):
                w.enter_fullscreen_preview()
                self.assertIs(w._fs_screen, w.screen())  # The default: the editor's monitor.
        finally:
            w.set_fullscreen_monitor(before)

    def test_bottom_bar_shows_near_the_edge(self):
        w = self.w
        w.enter_fullscreen_preview()
        view = w.fullscreen_view
        view.resize(1200, 800)
        APP.processEvents()
        self.assertTrue(w.fs_bar.isHidden())
        w.fullscreen_mouse_moved(100)
        self.assertTrue(w.fs_bar.isHidden())
        w.fullscreen_mouse_moved(780)
        self.assertFalse(w.fs_bar.isHidden())
        self.assertEqual(w.fs_bar.geometry().bottom(), view.height() - 1)
        w.hide_fullscreen_bar()
        self.assertTrue(w.fs_bar.isHidden())


@unittest.skipUnless(media.executable('ffmpeg') and media.executable('ffprobe'), 'FFmpeg/ffprobe not installed')
class OpeningTests(Window):
    def test_opening_does_not_wait_on_ffprobe(self):
        w = self.w
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            clip = Path(tmp, 'clip.mp4')
            subprocess.run([media.executable('ffmpeg'), '-v', 'error', '-y', '-f', 'lavfi', '-i',
                            'color=c=red:s=320x240:r=10:d=1', '-pix_fmt', 'yuv420p', str(clip)], check=True)
            project = Project(duration=1, media=str(clip))
            project.style.match_media = True
            project.style.width, project.style.height = 1280, 720  # Saved before the video changed.
            path = Path(tmp, 'p.lyric.json')
            save(project, path)
            real = media.stream_info

            def slow(path):
                time.sleep(1.0)  # Like the first ffprobe run after starting Windows.
                return real(path)

            with mock.patch('lyric_candle.media.stream_info', side_effect=slow):
                began = time.monotonic()
                w.load_project_path(path)
                self.assertLess(time.monotonic() - began, .8)
                self.assertEqual((w.project.style.width, w.project.style.height), (1280, 720))
                self.assertIn('Leyendo', w.source_label.text())
                deadline = time.monotonic() + 10
                while w.probing() and time.monotonic() < deadline:
                    spin(.05)
                spin(.1)
            self.assertEqual((w.project.style.width, w.project.style.height), (320, 240))
            self.assertTrue(w.dirty)
            # Let go of the clip before the folder is removed (Windows keeps open files locked).
            w.project = Project(duration=1)
            w.set_media_source(force=True)
            spin(.3)

    def test_ffmpeg_never_reads_the_console(self):
        calls = []

        def fake(cmd, **kwargs):
            calls.append((cmd, kwargs))
            raise OSError('stop')

        with mock.patch('lyric_candle.media.subprocess.Popen', side_effect=fake):
            job = media.WaveWorker('x.wav')
            job.failed.connect(lambda message: None)
            job.run()
        cmd, kwargs = calls[0]
        self.assertIn('-nostdin', cmd)
        self.assertIs(kwargs.get('stdin'), subprocess.DEVNULL)


class WatchdogTests(unittest.TestCase):
    def test_a_frozen_window_leaves_a_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            dog = HangWatchdog(tmp, 'test', limit=.5)
            try:
                breadcrumb('abrir proyecto: prueba.lyric.json')
                spin(.3)
                time.sleep(2.2)  # The event loop does not run: frozen.
                spin(.2)
            finally:
                dog.stop()
            report = latest_report(tmp)
            self.assertIsNotNone(report)
            text = report.read_text(encoding='utf-8')
            self.assertIn('abrir proyecto: prueba.lyric.json', text)
            self.assertIn('test_a_frozen_window_leaves_a_report', text)  # Where the main thread was.
            self.assertIsNone(latest_report(tmp, report.stat().st_mtime))


if __name__ == '__main__':
    unittest.main()
