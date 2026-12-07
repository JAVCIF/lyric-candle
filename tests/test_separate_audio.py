"""1.5: audio and background video from separate files (openings whose audio comes apart)."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
os.environ.setdefault('LYRIC_CANDLE_LANG', 'es')
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QMessageBox

from lyric_candle.app import MainWindow
from lyric_candle.media import ExportWorker, WaveWorker, executable, media_length, probe
from lyric_candle.model import Cue, Project, compare_lengths, from_dict, to_dict, video_source
from lyric_candle.render import Renderer, video_fade

APP = QApplication.instance() or QApplication([])
YES, NO = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No


class LengthRuleTests(unittest.TestCase):
    def test_audio_decides(self):
        self.assertEqual(compare_lengths(90, 90.3), 'same')     # Small differences are the same length.
        self.assertEqual(compare_lengths(90, 80), 'shorter')    # The rest fades to black.
        self.assertEqual(compare_lengths(90, 95), 'longer')     # Not allowed.
        self.assertEqual(compare_lengths(None, 80), 'unknown')
        self.assertEqual(compare_lengths(90, 0), 'unknown')

    def test_video_source_and_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()  # Windows temp folders may use short (8.3) names.
            project = Project(media=str(base / 'song.flac'), video=str(base / 'clip' / 'op.mp4'), video_length=84.5)
            self.assertEqual(video_source(project), project.video)
            data = to_dict(project, base)
            self.assertEqual(Path(data['video']), Path('clip/op.mp4'))  # Relative, like the other assets.
            again = from_dict(data, base)
            self.assertEqual(again.video_length, 84.5)
            self.assertEqual(Path(again.video), base / 'clip' / 'op.mp4')
            data['video_length'] = 'mucho'
            self.assertEqual(from_dict(data, base).video_length, 0.0)
        self.assertEqual(video_source(Project(media='a.mp4')), 'a.mp4')

    def test_fade_starts_when_the_video_ends(self):
        project = Project(duration=10, video='op.mp4', video_length=6)
        self.assertEqual(video_fade(project, 5.9), 0)
        self.assertAlmostEqual(video_fade(project, 6.5), .5)
        self.assertEqual(video_fade(project, 8), 1)
        self.assertEqual(video_fade(Project(duration=10, media='a.mp4', video_length=6), 8), 0)  # Same file: no fade.

    def test_preview_draws_black_after_the_fade(self):
        project = Project(duration=4, video='op.mp4', video_length=1)
        project.style.width, project.style.height, project.style.background = 320, 240, 'video'
        red = QImage(320, 240, QImage.Format.Format_RGB32)
        red.fill(QColor('red'))
        for t, expected in ((.5, QColor('red')), (3, QColor('black'))):
            image = QImage(320, 240, QImage.Format.Format_RGB32)
            p = QPainter(image)
            Renderer().draw_background(p, project, red, t)
            p.end()
            self.assertEqual(image.pixelColor(5, 5).name(), expected.name())


def make(path, *args):
    subprocess.run([executable('ffmpeg'), '-v', 'error', '-y', *args, str(path)], check=True)
    return str(path)


@unittest.skipUnless(executable('ffmpeg') and executable('ffprobe'), 'FFmpeg/ffprobe not installed')
class SeparateFilesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name).resolve()  # The app stores resolved paths (no 8.3 names on Windows).
        cls.audio4 = make(base / 'song.wav', '-f', 'lavfi', '-i', 'sine=frequency=330:duration=4')
        cls.audio1 = make(base / 'short.wav', '-f', 'lavfi', '-i', 'sine=frequency=330:duration=1')
        cls.video2 = make(base / 'op.mp4', '-f', 'lavfi', '-i', 'color=c=red:s=320x240:r=10:d=2',
                          '-f', 'lavfi', '-i', 'sine=frequency=500:duration=2', '-shortest', '-pix_fmt', 'yuv420p')
        cls.video6 = make(base / 'long.mp4', '-f', 'lavfi', '-i', 'color=c=blue:s=320x240:r=10:d=6', '-pix_fmt', 'yuv420p')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def window(self, media):
        w = MainWindow(demo=False, recover=False)
        w.project = Project(duration=4, media=media, cues=[Cue(start=0, end=1, original='x')])
        w.refresh_all()
        w.set_media_source(force=True)
        self.addCleanup(self.close, w)
        return w

    @staticmethod
    def close(w):
        w.dirty = False
        w.close()
        APP.processEvents()

    def pick(self, w, action, path, answer=YES):
        with mock.patch('lyric_candle.window.project.QFileDialog.getOpenFileName', return_value=(path, '')), \
                mock.patch('lyric_candle.window.project.QMessageBox.question', return_value=answer) as question, \
                mock.patch('lyric_candle.window.project.QMessageBox.warning') as warning:
            action()
        return question, warning

    def test_lengths_are_read(self):
        self.assertAlmostEqual(media_length(self.audio4), 4, delta=.1)
        self.assertAlmostEqual(media_length(self.video2), 2, delta=.1)

    def test_silent_video_points_to_add_audio(self):
        job = WaveWorker(self.video6)
        messages = []
        job.failed.connect(messages.append)
        job.run()  # Same thread: the signal is delivered at once.
        self.assertEqual(len(messages), 1)
        self.assertIn('Agregar audio', messages[0])

    def test_audio_first_then_shorter_video_asks_for_the_fade(self):
        w = self.window(self.audio4)
        question, _ = self.pick(w, w.choose_background_video, self.video2, NO)
        question.assert_called_once()
        self.assertEqual(w.project.video, '')  # «No» leaves the project as it was.
        self.pick(w, w.choose_background_video, self.video2, YES)
        self.assertEqual(w.project.video, self.video2)
        self.assertEqual(w.project.media, self.audio4)  # The audio stays.
        self.assertAlmostEqual(w.project.video_length, 2, delta=.1)
        self.assertEqual(w.project.style.background, 'video')
        self.assertEqual(w.loaded_video, self.video2)
        self.assertIs(w.frame_player(), w.video_player)
        self.assertAlmostEqual(w.video_time(3.5), w.project.video_length - .05)  # Past its end: the last frame.
        w.undo()
        self.assertEqual(w.project.video, '')
        self.assertEqual(w.loaded_video, '')

    def test_video_longer_than_audio_is_refused(self):
        w = self.window(self.audio4)
        question, warning = self.pick(w, w.choose_background_video, self.video6)
        warning.assert_called_once()
        question.assert_not_called()
        self.assertEqual(w.project.video, '')

    def test_video_first_then_audio(self):
        w = self.window(self.video2)
        self.assertFalse(w.audio_row.isHidden())  # The audio bar offers a separate audio.
        self.assertEqual(w.add_audio_button.text(), 'Agregar audio')
        _, warning = self.pick(w, w.add_audio, self.audio1)
        warning.assert_called_once()  # Audio shorter than the video: not allowed.
        self.assertEqual(w.project.media, self.video2)
        question, _ = self.pick(w, w.add_audio, self.audio4, YES)
        question.assert_called_once()  # Longer audio: ask about the fade to black.
        self.assertEqual((w.project.media, w.project.video), (self.audio4, self.video2))
        self.assertEqual(w.add_audio_button.text(), 'Cambiar audio')
        self.assertIn('op.mp4', w.audio_label.text())

    def test_audio_only_project_hides_the_audio_button(self):
        w = self.window(self.audio4)
        self.assertTrue(w.audio_row.isHidden())

    def test_new_audio_keeps_the_separate_video(self):
        w = self.window(self.audio4)
        self.pick(w, w.choose_background_video, self.video2, YES)
        self.pick(w, w.choose_media, self.audio1)  # Shorter than the video: refused, nothing changes.
        self.assertEqual((w.project.media, w.project.video), (self.audio4, self.video2))
        self.pick(w, w.choose_media, self.video6)  # A video through «Audio / video» replaces both.
        self.assertEqual((w.project.media, w.project.video), (self.video6, ''))

    def export(self, project, name, **options):
        s = project.style
        s.width, s.height, s.fps, s.background = 320, 240, 10, 'video'
        out = Path(self.tmp.name, name)
        job = ExportWorker(project, out, **options)
        errors = []
        job.failed.connect(errors.append)
        job.start()
        deadline = time.monotonic() + 120
        while job.isRunning() and time.monotonic() < deadline:
            APP.processEvents()
            time.sleep(.02)
        APP.processEvents()
        self.assertEqual(errors, [])
        return job, [st['codec_type'] for st in probe(str(out))['streams']]

    def test_same_as_base_video_leaves_the_separate_audio_out(self):
        project = Project(duration=4, media=self.audio4, video=self.video2, video_length=2)
        project.style.export_format = 'source'
        job, kinds = self.export(project, 'source.mp4')
        self.assertEqual(kinds, ['video'])
        self.assertIn('sin audio', job.summary)

    def test_mp4_without_audio_when_declined(self):
        project = Project(duration=2, media=self.video2)
        job, kinds = self.export(project, 'silent.mp4', include_audio=False)
        self.assertEqual(kinds, ['video'])
        self.assertIn('sin audio', job.summary)

    def test_mp4_export_asks_about_the_audio(self):
        w = self.window(self.video2)
        with mock.patch('lyric_candle.window.export.QMessageBox.question',
                        return_value=QMessageBox.StandardButton.Cancel) as question, \
                mock.patch('lyric_candle.window.export.QFileDialog.getSaveFileName') as save:
            w.export_video()
        question.assert_called_once()
        save.assert_not_called()  # Cancel stops before choosing a file.
        self.assertIsNone(w.export_job)

    def test_export_uses_the_audio_and_fades_the_video(self):
        project = Project(duration=4, media=self.audio4, video=self.video2, video_length=0)
        s = project.style
        s.width, s.height, s.fps, s.background = 320, 240, 10, 'video'
        out = Path(self.tmp.name, 'out.mp4')
        job = ExportWorker(project, out)
        errors = []
        job.failed.connect(errors.append)
        job.start()
        deadline = time.monotonic() + 120
        while job.isRunning() and time.monotonic() < deadline:
            APP.processEvents()
            time.sleep(.02)
        APP.processEvents()
        self.assertEqual(errors, [])
        streams = probe(str(out))['streams']
        audio = next(st for st in streams if st['codec_type'] == 'audio')
        self.assertAlmostEqual(float(audio['duration']), 4, delta=.15)  # The separate audio, whole.

        def pixel(t):
            raw = subprocess.run([executable('ffmpeg'), '-v', 'error', '-ss', str(t), '-i', str(out), '-frames:v', '1',
                                  '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'], capture_output=True, check=True).stdout
            return raw[(120 * 320 + 160) * 3:(120 * 320 + 160) * 3 + 3]
        red = pixel(.5)
        self.assertGreater(red[0], 200)
        self.assertLess(red[1], 60)
        self.assertLess(max(pixel(3.5)), 20)  # Faded to black after the 2 s video.


if __name__ == '__main__':
    unittest.main()
