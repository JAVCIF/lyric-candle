"""1.4: background image/video scaling — fit, fill (crop) or stretch."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
os.environ.setdefault('LYRIC_CANDLE_LANG', 'es')
import tempfile
import unittest
from pathlib import Path

from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from lyric_candle.app import MainWindow
from lyric_candle.model import Project, from_dict, to_dict
from lyric_candle.render import Renderer

APP = QApplication.instance() or QApplication([])
BASE = '#0000ff'
YELLOW, RED, GREEN = QColor('#ffff00'), QColor('#ff0000'), QColor('#00ff00')


def square_image(path):
    """200×200: yellow top band (0–40), red (40–100), green (100–200)."""
    image = QImage(200, 200, QImage.Format.Format_RGB32)
    p = QPainter(image)
    p.fillRect(0, 0, 200, 40, YELLOW)
    p.fillRect(0, 40, 200, 60, RED)
    p.fillRect(0, 100, 200, 100, GREEN)
    p.end()
    image.save(str(path))


def near(color, expected):
    return all(abs(a - b) <= 40 for a, b in zip(color.getRgb()[:3], expected.getRgb()[:3]))


class BackgroundFitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.image = Path(cls.tmp.name, 'square.png')
        square_image(cls.image)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def frame(self, fit):
        project = Project(duration=2, image=str(self.image))
        s = project.style
        s.width, s.height, s.background, s.background_color, s.background_fit = 320, 180, 'image', BASE, fit
        return Renderer().frame(project, 1)

    def test_fit_keeps_the_whole_picture_with_bars(self):
        image = self.frame('fit')
        self.assertTrue(near(image.pixelColor(5, 90), QColor(BASE)))   # Side bar.
        self.assertTrue(near(image.pixelColor(160, 2), YELLOW))        # Top of the picture is visible.

    def test_fill_covers_the_canvas_and_crops_top_and_bottom(self):
        image = self.frame('fill')
        self.assertTrue(near(image.pixelColor(2, 60), RED))            # No side bar.
        self.assertTrue(near(image.pixelColor(160, 1), RED))           # The yellow band was cropped away.
        self.assertTrue(near(image.pixelColor(160, 178), GREEN))

    def test_stretch_covers_the_canvas_without_cropping(self):
        image = self.frame('stretch')
        self.assertTrue(near(image.pixelColor(2, 2), YELLOW))
        self.assertTrue(near(image.pixelColor(317, 177), GREEN))

    def test_saved_and_unknown_values_fall_back(self):
        project = Project()
        project.style.background_fit = 'fill'
        self.assertEqual(from_dict(to_dict(project)).style.background_fit, 'fill')
        data = to_dict(project)
        data['style']['background_fit'] = 'zoom'
        self.assertEqual(from_dict(data).style.background_fit, 'fit')
        del data['style']['background_fit']  # A 1.3 project.
        self.assertEqual(from_dict(data).style.background_fit, 'fit')

    def test_design_panel_control_and_undo(self):
        w = MainWindow(demo=False, recover=False)
        try:
            combo = w.background_fit
            self.assertEqual([combo.itemData(i) for i in range(combo.count())], ['fit', 'fill', 'stretch'])
            combo.setCurrentIndex(combo.findData('fill'))
            self.assertEqual(w.project.style.background_fit, 'fill')
            w.undo()
            self.assertEqual(w.project.style.background_fit, 'fit')
            self.assertEqual(combo.currentData(), 'fit')
        finally:
            w.dirty = False
            w.close()
            APP.processEvents()


if __name__ == '__main__':
    unittest.main()
