"""1.4: switching projects or media never blocks the window on the previous waveform job."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
os.environ.setdefault('LYRIC_CANDLE_LANG', 'es')
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication

from lyric_candle.app import MainWindow
from lyric_candle.media import executable
from lyric_candle.model import Cue, Project

APP = QApplication.instance() or QApplication([])


@unittest.skipUnless(executable('ffmpeg'), 'FFmpeg not installed')
class MediaSwitchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.media = []
        for name, seconds in (('a.wav', 240), ('b.wav', 30)):
            path = Path(cls.tmp.name, name)
            subprocess.run([executable('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', f'sine=frequency=330:duration={seconds}',
                            str(path)], check=True)
            cls.media.append(str(path))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_quick_switches_do_not_block_and_keep_the_last_waveform(self):
        w = MainWindow(demo=False, recover=False)
        try:
            for i in range(6):
                w.project = Project(duration=240, media=self.media[i % 2], cues=[Cue(start=0, end=2, original='x')])
                w.refresh_all()
                started = time.monotonic()
                w.set_media_source(force=True)
                self.assertLess(time.monotonic() - started, 1.0)  # Never waits for the previous job.
            deadline = time.monotonic() + 30
            while (w.wave_job.isRunning() or w.retired_wave_jobs) and time.monotonic() < deadline:
                APP.processEvents()
                time.sleep(.02)
            APP.processEvents()
            self.assertEqual(w.retired_wave_jobs, [])
            self.assertAlmostEqual(w.waveform.audio_duration, 30, delta=.5)  # The last source (b.wav) wins.
            self.assertEqual(w.sub_timeline.audio_duration, w.waveform.audio_duration)
        finally:
            w.dirty = False
            w.close()
            APP.processEvents()


if __name__ == '__main__':
    unittest.main()
