from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetricsF,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QTransform,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QColorDialog,
    QCompleter,
    QDoubleSpinBox,
    QFontComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QPushButton,
    QSlider,
    QSpinBox,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .i18n import tr
from .model import BREAK_MARK, MIN_TEXT_AREA, overlay_state, set_overlay_state, text_area, time_text
from .render import Renderer, overlay_alpha

LOGO_PATH = Path(__file__).resolve().parent / 'assets' / 'logo.svg'


def logo_pixmap(size, ratio=1.0):
    """The Lyric Candle badge rendered from its SVG at a given logical size."""
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(str(LOGO_PATH))
    if renderer.isValid():
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(p, QRectF(0, 0, pixmap.width(), pixmap.height()))
        p.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def app_icon():
    """Window/taskbar icon with pre-rendered sizes (no SVG icon plugin needed)."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(logo_pixmap(size))
    return icon


class BrandMark(QWidget):
    """In-app wordmark, adapted from Sonic Candle's header: the name, the same white candle,
    and instead of a fading signal a line of karaoke words. Words behind the flame are
    repainted, the current one is lifted in the emphasis color, the rest wait unlit."""
    TEXT = 'Lyric Candle'
    WORDS = (13, 21, 9, 17, 24, 11, 19)  # Word widths at 31 px, like Sonic's blocks.
    CURRENT = 2  # Words before this index are repainted; this one is emphasized.

    def __init__(self, pixel_size=26, parent=None):
        super().__init__(parent)
        self.pixel_size = pixel_size
        self.text_color = QColor('#eaf3ff')
        self.painted = QColor('#63b8ff')
        self.current = QColor('#ffe49c')
        self.unlit = QColor('#3e5675')
        self.setToolTip('Lyric Candle')
        self.setAccessibleName('Lyric Candle')
        self.setFixedSize(self.sizeHint())

    def changeEvent(self, event):
        # The stylesheet font arrives after construction: re-measure when it changes.
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.setFixedSize(self.sizeHint())
        super().changeEvent(event)

    def brand_font(self):
        # Start from the widget's resolved font (the app stylesheet sets the family), so the
        # measured width matches the drawn text.
        font = QFont(QWidget.font(self))
        font.setPixelSize(self.pixel_size)
        font.setBold(True)
        return font

    def k(self):
        return self.pixel_size / 31  # Sonic Candle draws its candle for a 31 px font.

    def baseline(self, metrics):
        # Room above the text for the flame, which rises 48 px (at 31 px) over the baseline.
        return max(metrics.ascent(), 48 * self.k()) + 2

    def sizeHint(self):
        metrics = QFontMetricsF(self.brand_font())
        k = self.k()
        words = sum(self.WORDS) * k + 5 * k * (len(self.WORDS) - 1)
        width = metrics.horizontalAdvance(self.TEXT) + 12 * k + 16 * k + words + 4
        return QSize(int(math.ceil(width)), int(math.ceil(self.baseline(metrics) + metrics.descent() + 2)))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = self.k()
        font = self.brand_font()
        metrics = QFontMetricsF(font)
        baseline = self.baseline(metrics)
        p.setFont(font)
        p.setPen(self.text_color)
        p.drawText(QPointF(0, baseline), self.TEXT)
        x = metrics.horizontalAdvance(self.TEXT) + 12 * k
        # Candle and flame: Sonic Candle's geometry, scaled.
        top = baseline - 25 * k
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.text_color)
        p.drawRoundedRect(QRectF(x, top, 9 * k, 26 * k), 1 * k, 1 * k)
        flame = QPainterPath(QPointF(x + 4.5 * k, top - 5 * k))
        flame.cubicTo(x - 1 * k, top - 12 * k, x + 8 * k, top - 16 * k, x + 6 * k, top - 23 * k)
        flame.cubicTo(x + 14 * k, top - 14 * k, x + 12 * k, top - 7 * k, x + 4.5 * k, top - 5 * k)
        p.drawPath(flame)
        # Karaoke words along the baseline.
        word_x = x + 16 * k
        line_y = baseline - 1 * k
        for index, width in enumerate(self.WORDS):
            w = width * k
            if index < self.CURRENT:
                color, rect = self.painted, QRectF(word_x, line_y - 5 * k, w, 6 * k)
            elif index == self.CURRENT:  # Emphasis: lifted and slightly larger.
                color, rect = self.current, QRectF(word_x - 1.5 * k, line_y - 14 * k, w + 3 * k, 8 * k)
            else:
                color, rect = self.unlit, QRectF(word_x, line_y - 5 * k, w, 6 * k)
            p.setBrush(color)
            p.drawRoundedRect(rect, 2 * k, 2 * k)
            word_x += w + 5 * k
        p.end()


def transport_icon(kind, color='#eaf3ff', size=18):
    """Vector play/pause glyph drawn at 1x and 2x, so it stays sharp on HiDPI screens."""
    icon = QIcon()
    for ratio in (1, 2):
        pixmap = QPixmap(size * ratio, size * ratio)
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        s = float(size)
        if kind == 'play':
            # Slightly right of centre: a triangle looks centred when its mass is.
            path = QPainterPath(QPointF(s * .30, s * .17))
            path.lineTo(s * .84, s * .50)
            path.lineTo(s * .30, s * .83)
            path.closeSubpath()
            p.drawPath(path)
        elif kind == 'fullscreen':
            # Four corner brackets.
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(color), s * .11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                          Qt.PenJoinStyle.RoundJoin))
            a, b, k = s * .18, s * .82, s * .24
            for x, y, dx, dy in ((a, a, 1, 1), (b, a, -1, 1), (a, b, 1, -1), (b, b, -1, -1)):
                path = QPainterPath(QPointF(x, y + dy * k))
                path.lineTo(x, y)
                path.lineTo(x + dx * k, y)
                p.drawPath(path)
        else:
            for x in (.22, .58):
                p.drawRoundedRect(QRectF(s * x, s * .18, s * .20, s * .64), s * .05, s * .05)
        p.end()
        icon.addPixmap(pixmap)
    return icon


class _ExplicitStepButtons:
    """Keep Qt's numeric editor, with real buttons independent of native spin arrows."""
    def _setup_steps(self):
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setMinimumHeight(30)
        self.setMinimumWidth(105)
        self.setStyleSheet('QSpinBox, QDoubleSpinBox { padding-right:62px; }')
        self.minus_button = QToolButton(self)
        self.plus_button = QToolButton(self)
        for button, text, name, direction in ((self.minus_button, '−', tr('Disminuir'), -1),
                                               (self.plus_button, '+', tr('Aumentar'), 1)):
            button.setText(text)
            button.setToolTip(name)
            button.setAccessibleName(name + tr(' valor'))
            button.setObjectName('stepMinus' if direction < 0 else 'stepPlus')
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setAutoRepeat(True)
            button.setAutoRepeatDelay(450)
            button.setAutoRepeatInterval(90)
            button.setStyleSheet('''QToolButton { background:#253b57; color:#eaf3ff;
                border:1px solid #476080; border-radius:3px; padding:0;
                font-size:16px; font-weight:600; }
                QToolButton:hover { background:#345776; }
                QToolButton:pressed { background:#42739d; }
                QToolButton:disabled { background:#1b293b; color:#61758c; border-color:#2e4057; }''')
            button.clicked.connect(lambda checked=False, d=direction: self._step_clicked(d))
        self.valueChanged.connect(self._update_steps)
        self._layout_steps()
        self._update_steps()

    def _step_clicked(self, direction):
        if self.isEnabled() and not self.isReadOnly():
            self.interpretText()
            self.stepBy(direction)
            self._update_steps()

    def _layout_steps(self):
        if not hasattr(self, 'plus_button'):
            return
        height = max(18, self.height()-6)
        self.plus_button.setGeometry(self.width()-29, 3, 26, height)
        self.minus_button.setGeometry(self.width()-58, 3, 26, height)
        self.minus_button.raise_()
        self.plus_button.raise_()
        # The text field is placed by hand too: with NoButtons and a style sheet padding, Qt 6.12
        # collapses it to 1 px (numbers invisible). Keep Qt's vertical placement when it is sane.
        edit = self.lineEdit()
        rect = edit.geometry()
        top, height = (rect.y(), rect.height()) if rect.height() >= 12 else (3, max(12, self.height() - 6))
        left = 5  # 1 px border + 4 px padding of the theme.
        edit.setGeometry(left, top, max(1, self.minus_button.x() - 4 - left), height)

    def _update_steps(self, *_):
        if not hasattr(self, 'plus_button'):
            return
        flags = self.stepEnabled()
        self.plus_button.setEnabled(not self.isReadOnly() and bool(flags & QAbstractSpinBox.StepEnabledFlag.StepUpEnabled))
        self.minus_button.setEnabled(not self.isReadOnly() and bool(flags & QAbstractSpinBox.StepEnabledFlag.StepDownEnabled))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_steps()

    def showEvent(self, event):
        super().showEvent(event)
        self._layout_steps()

    def changeEvent(self, event):
        super().changeEvent(event)  # Style or font changes make Qt place the text field again.
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.FontChange):
            self._layout_steps()

    def setRange(self, minimum, maximum):
        super().setRange(minimum, maximum)
        self._update_steps()

    def setMinimum(self, minimum):
        super().setMinimum(minimum)
        self._update_steps()

    def setMaximum(self, maximum):
        super().setMaximum(maximum)
        self._update_steps()

    def setReadOnly(self, read_only):
        super().setReadOnly(read_only)
        self._update_steps()


class StepSpinBox(_ExplicitStepButtons, QSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_steps()


class StepDoubleSpinBox(_ExplicitStepButtons, QDoubleSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_steps()


class SeekSlider(QSlider):
    """Timeline slider: a click anywhere jumps right there (and can keep dragging), instead of
    stepping a page towards the click."""

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            option = QStyleOptionSlider()
            self.initStyleOption(option)
            style = self.style()
            groove = style.subControlRect(QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderGroove, self)
            handle = style.subControlRect(QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderHandle, self)
            point = event.position().toPoint()
            if not handle.contains(point):
                span = max(1, groove.width() - handle.width())
                x = round(point.x() - groove.x() - handle.width() / 2)
                self.setValue(QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), x, span, option.upsideDown))
        super().mousePressEvent(event)  # The handle is now under the cursor: dragging continues.


class ColorButton(QPushButton):
    changed = Signal(str)

    def __init__(self, color, parent=None):
        super().__init__(parent)
        self.color = color
        self.setMinimumWidth(100)
        self.clicked.connect(self.choose)
        self.set_color(color)

    def set_color(self, value):
        self.color = value
        self.setText(value.upper())
        c = QColor(value)
        fg = '#111827' if c.lightnessF() > 0.55 else '#ffffff'
        # A selector, so the colour stays on the button: a bare declaration would cascade into the
        # colour dialog (its child) and tint the whole dialog.
        self.setStyleSheet(f'ColorButton {{ background:{value}; color:{fg}; border:1px solid #61728d; '
                           f'padding:5px; border-radius:5px; }}')

    def choose(self):
        c = QColorDialog.getColor(QColor(self.color), self.window(), tr('Elegir color'))
        if c.isValid():
            self.set_color(c.name())
            self.changed.emit(c.name())


class HoverFontComboBox(QFontComboBox):
    fontHovered = Signal(str)
    fontCommitted = Signal(str)
    previewEnded = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.popup_open = False
        self.completion_open = False
        self._typed_dirty = False
        self._completion_popup = None
        self._font_popup_window = None
        self._last_hover = ''
        self.view().setMouseTracking(True)
        self.view().installEventFilter(self)
        self.view().viewport().setMouseTracking(True)
        self.view().viewport().installEventFilter(self)
        self._font_popup_window = self.view().window()
        self._font_popup_window.installEventFilter(self)
        self.highlighted.connect(self._hover_index)
        self.activated.connect(self._commit_index)
        if self.lineEdit():
            self.lineEdit().textEdited.connect(lambda: setattr(self, '_typed_dirty', True))
            self.lineEdit().editingFinished.connect(self._commit_typed)
        if self.completer():
            self.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
            if self.completer().popup() is None:
                self.completer().setPopup(QListView(self))
            self._completion_popup = self.completer().popup()
            self._completion_popup.setMouseTracking(True)
            self._completion_popup.viewport().setMouseTracking(True)
            self._completion_popup.viewport().installEventFilter(self)
            self.completer().highlighted[str].connect(self._completion_hover)
            self.completer().activated[str].connect(self._completion_commit)
            self._completion_popup.installEventFilter(self)

    def preview_open(self):
        return self.popup_open or self.completion_open

    def _completion_hover(self, family):
        if self.findText(family, Qt.MatchFlag.MatchExactly) >= 0:
            self.fontHovered.emit(family)

    def _completion_commit(self, family):
        index = self.findText(family, Qt.MatchFlag.MatchExactly)
        if index >= 0:
            self._commit_index(index)

    def _hover_index(self, index):
        family = self.itemText(index)
        if self.popup_open and family and family != self._last_hover:
            self._last_hover = family
            self.fontHovered.emit(family)

    def _commit_index(self, index):
        self._typed_dirty = False
        family = self.itemText(index)
        if family:
            self.fontCommitted.emit(family)

    def _commit_typed(self):
        if not self.popup_open and self._typed_dirty:
            self._typed_dirty = False
            index = self.findText(self.currentText(), Qt.MatchFlag.MatchExactly)
            if index >= 0:
                self._commit_index(index)

    def showPopup(self):
        self.popup_open = True
        self._last_hover = ''
        super().showPopup()
        QTimer.singleShot(0, self._preview_under_pointer)

    def _preview_under_pointer(self):
        if self.popup_open:
            viewport = self.view().viewport()
            pos = viewport.mapFromGlobal(QCursor.pos())
            if viewport.rect().contains(pos):
                index = self.view().indexAt(pos)
                if index.isValid():
                    self._hover_index(index.row())

    def hidePopup(self):
        super().hidePopup()
        self.popup_open = False
        self._typed_dirty = False
        self._last_hover = ''
        self.previewEnded.emit()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            if self.popup_open:
                self.hidePopup()
                event.accept()
                return True
        if watched is self._font_popup_window and event.type() == QEvent.Type.Hide:
            self.popup_open = False
            self._typed_dirty = False
            self._last_hover = ''
            self.previewEnded.emit()
        if watched is self._completion_popup:
            if event.type() == QEvent.Type.Show:
                self.completion_open = True
            elif event.type() == QEvent.Type.Hide:
                self.completion_open = False
                self._typed_dirty = False
                self._last_hover = ''
                self.previewEnded.emit()
        if self._completion_popup is not None and watched is self._completion_popup.viewport():
            if event.type() == QEvent.Type.MouseMove:
                index = self._completion_popup.indexAt(event.position().toPoint())
                if index.isValid():
                    self._completion_hover(str(index.data(Qt.ItemDataRole.DisplayRole)))
            elif event.type() == QEvent.Type.Leave:
                self.previewEnded.emit()
        if watched is self.view().viewport():
            if event.type() == QEvent.Type.MouseMove:
                index = self.view().indexAt(event.position().toPoint())
                if index.isValid():
                    self._hover_index(index.row())
            elif event.type() == QEvent.Type.Leave:
                self._last_hover = ''
                self.previewEnded.emit()
        return super().eventFilter(watched, event)


class Preview(QWidget):
    # Text-area tool: drag a rectangle over the canvas (canvas pixels); Esc cancels.
    areaDrawn = Signal(QRectF)
    areaToolEnded = Signal()
    doubleClicked = Signal()
    # Extra texts (Texts tab): pick one with a click, drag to move, the corner square scales,
    # the round handle rotates. The preview changes the text itself while dragging.
    overlayPicked = Signal(str)
    overlayEditStarted = Signal(str)
    overlayEdited = Signal(str)
    overlayEditFinished = Signal(str)
    BACKDROP = '#080e18'
    HANDLE = 7  # Widget pixels.

    def __init__(self, parent=None):
        super().__init__(parent)
        self.project = None
        self.time = 0
        self.video = None
        self.font_override = ''
        self.preview_patch = None  # project -> project: a font being hovered in a list, not applied yet.
        self.renderer = Renderer()
        self.guides = True
        self.backdrop = QColor(self.BACKDROP)  # Around the canvas; black while full screen.
        self.area_tool = False
        self._drag_start = None
        self._drag_rect = None
        self.overlay_mode = False
        self.overlay_uid = ''
        self._overlay_drag = None
        self.setMinimumSize(360, 200)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def effective_project(self):
        project = self.project
        if project is not None and self.font_override:
            project = replace(project, style=replace(project.style, font=self.font_override))
        if project is not None and self.preview_patch is not None:
            project = self.preview_patch(project)
        return project

    def canvas_transform(self):
        """(scale, dx, dy) that map canvas pixels to widget pixels."""
        s = self.project.style
        scale = min(self.width() / s.width, self.height() / s.height)
        return scale, (self.width() - s.width * scale) / 2, (self.height() - s.height * scale) / 2

    def to_canvas(self, point, clamp=True):
        s = self.project.style
        scale, dx, dy = self.canvas_transform()
        x, y = (point.x() - dx) / scale, (point.y() - dy) / scale
        if not clamp:  # Text handles may sit outside the canvas.
            return QPointF(x, y)
        return QPointF(min(max(x, 0), s.width), min(max(y, 0), s.height))

    def set_area_tool(self, on):
        on = bool(on) and self.project is not None
        if on == self.area_tool:
            return
        self.area_tool = on
        self._drag_start = self._drag_rect = None
        if on:
            self.setCursor(Qt.CursorShape.CrossCursor)
            self.setFocus()
        else:
            self.unsetCursor()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), self.backdrop)
        if self.project is None:
            return
        project = self.effective_project()
        s = project.style
        scale, dx, dy = self.canvas_transform()
        p.save()
        p.translate(dx, dy)
        p.scale(scale, scale)
        p.setClipRect(QRectF(0, 0, s.width, s.height))
        self.renderer.draw(p, project, self.time, self.video)
        x0, y0, x1, y1 = text_area(s)
        if self.guides or self.area_tool:
            pen = QPen(QColor(180, 205, 240, 65), 1 / scale, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(x0, y0, x1 - x0, y1 - y0))
            p.drawLine(QPointF((x0 + x1) / 2, y0), QPointF((x0 + x1) / 2, y1))
        if self.overlay_mode:  # In full screen only while the Texts panel floats there.
            self.draw_overlay_frames(p, project, scale)
        if self.area_tool and self._drag_rect is not None:
            r = self._drag_rect
            outside = QPainterPath()
            outside.addRect(QRectF(0, 0, s.width, s.height))
            inside = QPainterPath()
            inside.addRect(r)
            p.fillPath(outside.subtracted(inside), QColor(4, 8, 16, 120))
            p.setPen(QPen(QColor('#ffe49c'), 2 / scale))
            p.drawRect(r)
        p.restore()
        if self.area_tool:
            text = tr('Arrastra para marcar dónde va la letra · Esc cancela')
            if self._drag_rect is not None:
                r = self._drag_rect
                text = tr('Zona {0} × {1} px').format(round(r.width()), round(r.height()))
            fm = QFontMetricsF(p.font())
            box = QRectF(8, 8, fm.horizontalAdvance(text) + 16, fm.height() + 8)
            p.fillRect(box, QColor(8, 14, 24, 210))
            p.setPen(QColor('#ffe49c'))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        p.end()

    # --- Extra texts ------------------------------------------------------------------------
    def set_overlay_mode(self, on, uid=''):
        self.overlay_mode = bool(on)
        self.overlay_uid = uid or ''
        self._overlay_drag = None
        self.setMouseTracking(self.overlay_mode)
        if not self.overlay_mode:
            self.unsetCursor()
        self.update()

    def overlay_by_uid(self, uid):
        return next((o for o in self.project.overlays if o.uid == uid), None) if self.project else None

    def overlay_transform(self, overlay):
        s = self.project.style
        x, y, _size, rotation = overlay_state(overlay, self.time)
        return QTransform().translate(x * s.width, y * s.height).rotate(rotation)

    def overlay_box(self, project, overlay):
        """Box of a text around its centre, at its size at the preview time."""
        return self.renderer.overlay_geometry(project, overlay, overlay_state(overlay, self.time)[2])[1]

    def overlay_handles(self, overlay):
        """Canvas points of the scale (bottom-right corner) and rotation (above the top) handles."""
        box = self.overlay_box(self.effective_project(), overlay)
        scale = self.canvas_transform()[0]
        t = self.overlay_transform(overlay)
        return t.map(box.bottomRight()), t.map(QPointF(0, box.top() - 26 / scale))

    def overlay_at(self, point):
        """Top-most extra text under a canvas point: the selected one, then those showing now."""
        project = self.effective_project()
        pad = 6 / self.canvas_transform()[0]
        candidates = sorted(project.overlays, key=lambda o: (o.uid == self.overlay_uid, o.layer), reverse=True)
        for overlay in candidates:
            if overlay.uid != self.overlay_uid and not overlay_alpha(overlay, self.time):
                continue
            box = self.overlay_box(project, overlay)
            local, ok = self.overlay_transform(overlay).inverted()
            if ok and box.adjusted(-pad, -pad, pad, pad).contains(local.map(point)):
                return overlay
        return None

    def overlay_grab(self, point):
        """(overlay, mode) under a canvas point: mode is scale, rotate or move."""
        selected = self.overlay_by_uid(self.overlay_uid)
        reach = (self.HANDLE + 4) / self.canvas_transform()[0]
        if selected is not None:
            corner, knob = self.overlay_handles(selected)
            if math.dist((point.x(), point.y()), (knob.x(), knob.y())) <= reach:
                return selected, 'rotate'
            if math.dist((point.x(), point.y()), (corner.x(), corner.y())) <= reach:
                return selected, 'scale'
        overlay = self.overlay_at(point)
        return (overlay, 'move') if overlay is not None else (None, None)

    def draw_overlay_frames(self, p, project, scale):
        p.setClipping(False)  # Handles of a text near the edge may sit outside the canvas.
        for overlay in project.overlays:
            selected = overlay.uid == self.overlay_uid
            if not selected and not overlay_alpha(overlay, self.time):
                continue
            box = self.overlay_box(project, overlay)
            p.save()
            p.setTransform(self.overlay_transform(overlay), True)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if selected:
                p.setPen(QPen(QColor('#ffe49c'), 1.5 / scale, Qt.PenStyle.DashLine))
                p.drawRect(box)
                p.setPen(QPen(QColor('#ffe49c'), 1.5 / scale))
                p.drawLine(QPointF(0, box.top()), QPointF(0, box.top() - 26 / scale))
                p.setBrush(QColor('#ffe49c'))
                p.drawEllipse(QPointF(0, box.top() - 26 / scale), self.HANDLE / scale, self.HANDLE / scale)
                h = self.HANDLE / scale
                p.drawRect(QRectF(box.right() - h, box.bottom() - h, 2 * h, 2 * h))
            else:
                p.setPen(QPen(QColor(255, 228, 156, 110), 1 / scale, Qt.PenStyle.DotLine))
                p.drawRect(box)
            p.restore()

    def overlay_press(self, event):
        point = self.to_canvas(event.position(), clamp=False)
        overlay, mode = self.overlay_grab(point)
        if overlay is None:
            return False
        if overlay.uid != self.overlay_uid:
            self.overlay_uid = overlay.uid
            self.overlayPicked.emit(overlay.uid)
        s = self.project.style
        x, y, size, _rotation = overlay_state(overlay, self.time)
        center = QPointF(x * s.width, y * s.height)
        self._overlay_drag = (overlay.uid, mode, point, center, x, y, size,
                              max(1.0, math.dist((point.x(), point.y()), (center.x(), center.y()))))
        self.overlayEditStarted.emit(overlay.uid)
        self.update()
        return True

    def overlay_move(self, event):
        uid, mode, grab, center, x, y, size, distance = self._overlay_drag
        overlay = self.overlay_by_uid(uid)
        if overlay is None:
            return
        s = self.project.style
        point = self.to_canvas(event.position(), clamp=False)
        # With tracking points the drag changes (or adds) the point at the preview time.
        if mode == 'move':
            set_overlay_state(overlay, self.time, x=round(min(1.5, max(-.5, x + (point.x() - grab.x()) / s.width)), 4),
                              y=round(min(1.5, max(-.5, y + (point.y() - grab.y()) / s.height)), 4))
        elif mode == 'scale':
            now = math.dist((point.x(), point.y()), (center.x(), center.y()))
            set_overlay_state(overlay, self.time, size=int(min(600, max(6, round(size * now / distance)))))
        else:
            angle = math.degrees(math.atan2(point.y() - center.y(), point.x() - center.x())) + 90
            angle = (angle + 180) % 360 - 180
            step = 15 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 0
            if step:
                angle = round(angle / step) * step
            elif abs(angle) < 3:
                angle = 0.0  # Straight is easy to hit.
            set_overlay_state(overlay, self.time, rotation=round(angle, 1))
        self.overlayEdited.emit(uid)
        self.update()

    def overlay_hover(self, event):
        _overlay, mode = self.overlay_grab(self.to_canvas(event.position(), clamp=False))
        cursors = {'move': Qt.CursorShape.SizeAllCursor, 'scale': Qt.CursorShape.SizeFDiagCursor,
                   'rotate': Qt.CursorShape.CrossCursor}
        if mode in cursors:
            self.setCursor(cursors[mode])
        else:
            self.unsetCursor()

    def mousePressEvent(self, event):
        self.setFocus()
        if (self.overlay_mode and not self.area_tool and event.button() == Qt.MouseButton.LeftButton
                and self.project is not None and self.overlay_press(event)):
            event.accept()
            return
        if self.area_tool and event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = self.to_canvas(event.position())
            self._drag_rect = None
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._overlay_drag is not None:
            self.overlay_move(event)
            event.accept()
            return
        if self.overlay_mode and not self.area_tool and self.project is not None:
            self.overlay_hover(event)
        if self.area_tool and self._drag_start is not None:
            self._drag_rect = QRectF(self._drag_start, self.to_canvas(event.position())).normalized()
            self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._overlay_drag is not None:
            uid = self._overlay_drag[0]
            self._overlay_drag = None
            self.overlayEditFinished.emit(uid)
            event.accept()
            return
        if self.area_tool and self._drag_start is not None and event.button() == Qt.MouseButton.LeftButton:
            rect = QRectF(self._drag_start, self.to_canvas(event.position())).normalized()
            self._drag_start = self._drag_rect = None
            if rect.width() >= MIN_TEXT_AREA and rect.height() >= MIN_TEXT_AREA:
                self.set_area_tool(False)
                self.areaDrawn.emit(rect)
            else:  # A click or a tiny drag: keep the tool on and try again.
                self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if not self.area_tool and event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        if self.area_tool and event.key() == Qt.Key.Key_Escape:
            self.set_area_tool(False)
            self.areaToolEnded.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class LineBreakDelegate(QStyledItemDelegate):
    """Phrase text cells: Shift+Enter types a line break (shown as ↵) instead of committing."""

    def eventFilter(self, editor, event):
        if (event.type() == QEvent.Type.KeyPress and isinstance(editor, QLineEdit)
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            editor.insert(f' {BREAK_MARK} ')
            return True
        return super().eventFilter(editor, event)


class FullscreenView(QWidget):
    """Black full-screen window that borrows the preview. Space plays/pauses; Esc, F11 or a
    double click return. Keys reach it from the preview, which does not use them."""
    togglePlay = Signal()
    exitRequested = Signal()
    escapePressed = Signal()  # Closes the last floating panel first, then leaves.
    menuRequested = Signal(QPoint)  # Right click: the panel menu (global position).
    resized = Signal()

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle('Lyric Candle')
        # Black through the palette, not a style sheet: a sheet would also paint the floating
        # panels and the bar that live inside this window.
        palette = self.palette()
        palette.setColor(self.backgroundRole(), QColor('#000000'))
        self.setPalette(palette)
        self.setAutoFillBackground(True)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.hint = QLabel(self)
        self.hint.setStyleSheet('background:rgba(8,14,24,215); color:#ffe49c; padding:8px 14px; '
                                'border-radius:6px; font-size:14px;')
        self.hint.hide()
        self._hint_timer = QTimer(self)
        self._hint_timer.setSingleShot(True)
        self._hint_timer.timeout.connect(self.hint.hide)

    def show_hint(self, text, ms=2600):
        self.hint.setText(text)
        self.hint.adjustSize()
        self.hint.move((self.width() - self.hint.width()) // 2, 24)
        self.hint.raise_()
        self.hint.show()
        self._hint_timer.start(ms)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Space:
            if not event.isAutoRepeat():
                self.togglePlay.emit()
            event.accept()
        elif key == Qt.Key.Key_Escape:
            self.escapePressed.emit()
            event.accept()
        elif key == Qt.Key.Key_F11:
            self.exitRequested.emit()
            event.accept()
        else:
            super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.exitRequested.emit()
        event.accept()

    def contextMenuEvent(self, event):
        self.menuRequested.emit(event.globalPos())
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.hint.isVisible():
            self.hint.move((self.width() - self.hint.width()) // 2, 24)
        self.resized.emit()

    def closeEvent(self, event):  # Alt+F4 and the like: give the preview back first.
        self.exitRequested.emit()
        super().closeEvent(event)


class FloatingPanel(QFrame):
    """A tab of the editor floating over the full-screen preview: drag it by its title, resize
    it from the corner, fold it to its title with «–». It borrows the tab's own widget."""
    closed = Signal(object)

    def __init__(self, title, content, parent):
        super().__init__(parent)
        self.setObjectName('floatingPanel')
        self.setStyleSheet('#floatingPanel{background:#0e1623; border:1px solid #3a5478; border-radius:8px;}'
                           '#floatingTitle{background:#182640; border-top-left-radius:8px; border-top-right-radius:8px;}')
        self.content = content
        self._drag = None
        self._open_height = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        self.title_bar = QWidget()
        self.title_bar.setObjectName('floatingTitle')
        self.title_bar.setCursor(Qt.CursorShape.SizeAllCursor)
        bar = QHBoxLayout(self.title_bar)
        bar.setContentsMargins(10, 4, 4, 4)
        self.title = QLabel(title)
        self.title.setStyleSheet('color:#ffe49c; font-weight:600; background:transparent;')
        bar.addWidget(self.title, 1)
        self.fold_button = QToolButton()
        self.fold_button.setText('–')
        self.fold_button.setToolTip(tr('Plegar / desplegar'))
        self.fold_button.clicked.connect(self.toggle_fold)
        bar.addWidget(self.fold_button)
        close = QToolButton()
        close.setText('×')
        close.setToolTip(tr('Cerrar (vuelve a su pestaña)'))
        close.clicked.connect(lambda: self.closed.emit(self))
        bar.addWidget(close)
        layout.addWidget(self.title_bar)
        layout.addWidget(content, 1)
        self.grip = QLabel('◢', self)
        self.grip.setStyleSheet('color:#5a7aa5; background:transparent;')
        self.grip.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.grip.resize(14, 14)
        self.title_bar.installEventFilter(self)
        self.grip.installEventFilter(self)
        content.show()

    def folded(self):
        return not self.content.isVisible()

    def toggle_fold(self):
        if self.folded():
            self.content.show()
            self.resize(self.width(), max(self._open_height, 160))
            self.fold_button.setText('–')
        else:
            self._open_height = self.height()
            self.content.hide()
            self.resize(self.width(), self.title_bar.sizeHint().height() + 2)
            self.fold_button.setText('+')
        self.grip.setVisible(not self.folded())

    def take(self):
        """Give the borrowed widget back (before the panel is deleted)."""
        self.layout().removeWidget(self.content)
        return self.content

    def keep_inside(self):
        area = self.parentWidget().rect()
        width = min(self.width(), area.width())
        height = min(self.height(), area.height())
        x = min(max(0, self.x()), area.width() - width)
        y = min(max(0, self.y()), area.height() - height)
        self.setGeometry(x, y, width, height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.grip.move(self.width() - self.grip.width() - 3, self.height() - self.grip.height() - 3)
        self.grip.raise_()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self.raise_()
            self._drag = (watched, event.globalPosition().toPoint(), self.geometry())
            return True
        if kind == QEvent.Type.MouseMove and self._drag is not None and self._drag[0] is watched:
            _, start, geometry = self._drag
            delta = event.globalPosition().toPoint() - start
            if watched is self.grip:
                self.resize(max(260, geometry.width() + delta.x()), max(120, geometry.height() + delta.y()))
            else:
                self.move(geometry.topLeft() + delta)
            self.keep_inside()
            return True
        if kind == QEvent.Type.MouseButtonRelease and self._drag is not None:
            self._drag = None
            return True
        if kind == QEvent.Type.MouseButtonDblClick and watched is self.title_bar:
            self.toggle_fold()
            return True
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event):
        self.raise_()
        super().mousePressEvent(event)


class TimelineBar(NamedTuple):
    lane: int
    start: float  # Absolute seconds.
    end: float
    color: str
    label: str
    editable: bool = True
    ticks: tuple = ()  # Moments inside the bar (seconds from its start), e.g. tracking points.


class RangeTimeline(QWidget):
    """Time strip of one phrase: its audio, lanes of bars and a playhead ball that follows
    playback. A click seeks there (and selects the bar under it); dragging a bar's edge or body
    changes its times, applied on release. Times are absolute seconds."""
    seekRequested = Signal(float)
    barSelected = Signal(int)
    barChanged = Signal(int, float, float)
    EDGE = 6
    TOP = 22
    LANE = 30

    def __init__(self, lanes=1, parent=None):
        super().__init__(parent)
        self.span = (0.0, 1.0)
        self.highlight = None  # (start, end) shaded, e.g. the phrase interval.
        self.bars = []
        self.lanes = lanes
        self.position = 0.0
        self.marker = None  # Pending range start (dashed).
        self.selected = -1
        self.peaks = []
        self.audio_duration = 0.0
        self.center_line = False
        self.empty_text = ''
        self._drag = None  # (index, mode, grab time, start, end)
        self._scrub = False  # Dragging the playhead: seeks continuously.
        self.setMouseTracking(True)
        self.set_lanes(lanes)

    def set_lanes(self, lanes):
        self.lanes = max(1, lanes)
        self.setMinimumHeight(self.TOP + self.lanes * self.LANE + 8)
        self.setMaximumHeight(self.TOP + max(self.lanes, 1) * self.LANE + 8)
        self.update()

    def x_time(self, x):
        lo, hi = self.span
        return lo + min(max(x, 0), self.width()) / max(1, self.width()) * (hi - lo)

    def time_x(self, t):
        lo, hi = self.span
        return (t - lo) / max(0.001, hi - lo) * self.width()

    def lane_rect(self, lane):
        return QRectF(0, self.TOP + lane * self.LANE + 3, self.width(), self.LANE - 6)

    def bar_rect(self, bar, start=None, end=None):
        a, b = self.time_x(bar.start if start is None else start), self.time_x(bar.end if end is None else end)
        lane = self.lane_rect(bar.lane)
        return QRectF(a, lane.y(), max(2.0, b - a), lane.height())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor('#101b2b'))
        lo, hi = self.span
        body = QRectF(0, self.TOP, self.width(), self.height() - self.TOP)
        if self.highlight:
            a, b = self.time_x(self.highlight[0]), self.time_x(self.highlight[1])
            p.fillRect(QRectF(a, body.y(), b - a, body.height()), QColor(99, 184, 255, 22))
        if self.peaks and self.audio_duration:
            norm = max(max(self.peaks), 0.001)
            mid = body.center().y()
            count = len(self.peaks)
            p.setPen(QPen(QColor(107, 168, 195, 90), 1))
            for x in range(0, self.width(), 2):
                t0, t1 = self.x_time(x), self.x_time(x + 2)
                first = max(0, int(t0 / self.audio_duration * count))
                last = min(count, max(first + 1, int(math.ceil(t1 / self.audio_duration * count))))
                peak = max(self.peaks[first:last]) / norm if first < count else 0
                extent = peak * body.height() * .45
                p.drawLine(QPointF(x, mid - extent), QPointF(x, mid + extent))
        p.setPen(QColor('#93a5bf'))
        labels = []
        for i in range(5):  # Start and end pinned to the edges; a label that would overlap is skipped.
            left = 2 if i == 0 else self.width() - 80 if i == 4 else self.width() * i / 4 - 39
            labels.append((left, lo + (hi - lo) * i / 4))
        drawn = []
        for left, t in (labels[0], labels[4], *labels[1:4]):
            if all(left + 78 <= a or left >= a + 78 for a in drawn):
                drawn.append(left)
                p.drawText(QRectF(left, 2, 78, 18), Qt.AlignmentFlag.AlignCenter, time_text(t))
        if self.center_line:
            y = self.lane_rect(0).center().y()
            p.setPen(QPen(QColor('#3e5675'), 2))
            p.drawLine(QPointF(0, y), QPointF(self.width(), y))
        for index, bar in enumerate(self.bars):
            start, end = bar.start, bar.end
            if self._drag and self._drag[0] == index:
                start, end = self._drag[3], self._drag[4]
            rect = self.bar_rect(bar, start, end)
            color = QColor(bar.color)
            color.setAlpha(200 if bar.editable else 90)
            p.setPen(QPen(QColor('#ffe49c'), 2) if index == self.selected else Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(rect, 4, 4)
            light = QColor(bar.color).lightness() > 150
            p.setPen(QColor('#101b2b') if light and bar.editable else QColor('#e8f0ff'))
            p.drawText(rect.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       QFontMetricsF(p.font()).elidedText(bar.label, Qt.TextElideMode.ElideRight, max(0.0, rect.width() - 10)))
            if bar.ticks:
                p.setPen(QPen(QColor('#101b2b'), 1))
                p.setBrush(QColor('#ffe49c'))
                for tick in bar.ticks:  # Diamonds on the bottom edge of the bar.
                    x = self.time_x(start + tick)
                    if rect.left() - 1 <= x <= rect.right() + 1:
                        y = rect.bottom()
                        p.drawPolygon(QPolygonF([QPointF(x, y - 5), QPointF(x + 4, y - 1), QPointF(x, y + 3),
                                                 QPointF(x - 4, y - 1)]))
        if not self.bars and self.empty_text:
            p.setPen(QColor('#8295af'))
            p.drawText(body, Qt.AlignmentFlag.AlignCenter, self.empty_text)
        if self.marker is not None:
            x = self.time_x(self.marker)
            p.setPen(QPen(QColor('#ffe49c'), 2, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(x, self.TOP), QPointF(x, self.height()))
        x = self.time_x(self.position)
        if 0 <= x <= self.width():
            p.setPen(QPen(QColor('#f6be6c'), 2))
            p.drawLine(QPointF(x, self.TOP), QPointF(x, self.height()))
            p.setBrush(QColor('#f6be6c'))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(x, self.lane_rect(0).center().y()), 6, 6)
        p.end()

    def hit(self, point):
        """(index, mode) of the bar under a point: mode is start/end (edges) or move."""
        for index in sorted(range(len(self.bars)), key=lambda i: i != self.selected):
            bar = self.bars[index]
            rect = self.bar_rect(bar)
            if not rect.adjusted(-self.EDGE, 0, self.EDGE, 0).contains(point):
                continue
            if not bar.editable:
                return index, None
            if abs(point.x() - rect.left()) <= self.EDGE:
                return index, 'start'
            if abs(point.x() - rect.right()) <= self.EDGE:
                return index, 'end'
            return index, 'move'
        return -1, None

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        point = event.position()
        t = self.x_time(point.x())
        on_playhead = abs(point.x() - self.time_x(self.position)) <= self.EDGE
        index, mode = (-1, None) if on_playhead else self.hit(point)
        if index >= 0:
            self.selected = index
            self.barSelected.emit(index)
            if mode:
                bar = self.bars[index]
                self._drag = (index, mode, t, bar.start, bar.end)
        if mode is None:
            self._scrub = True  # Empty space, a reference bar or the playhead: drag to scrub.
        if mode in (None, 'move'):
            self.seekRequested.emit(t)
        self.update()
        event.accept()

    def mouseMoveEvent(self, event):
        point = event.position()
        if self._scrub:
            self.seekRequested.emit(self.x_time(point.x()))
            return
        if self._drag is None:
            if abs(point.x() - self.time_x(self.position)) <= self.EDGE:
                self.setCursor(Qt.CursorShape.SizeHorCursor)
                return
            _index, mode = self.hit(point)
            self.setCursor(Qt.CursorShape.SizeHorCursor if mode in ('start', 'end') else
                           Qt.CursorShape.OpenHandCursor if mode == 'move' else Qt.CursorShape.ArrowCursor)
            return
        index, mode, grab, _start, _end = self._drag
        bar = self.bars[index]
        t = self.x_time(point.x())
        lo, hi = self.span
        start, end = bar.start, bar.end
        if mode == 'start':
            start = min(max(lo, t), end - .05)
        elif mode == 'end':
            end = max(min(hi, t), start + .05)
        else:
            shift = min(max(t - grab, lo - bar.start), hi - bar.end)
            start, end = bar.start + shift, bar.end + shift
        self._drag = (index, mode, grab, start, end)
        self.update()

    def mouseReleaseEvent(self, event):
        self._scrub = False
        if self._drag is not None:
            index, _mode, _grab, start, end = self._drag
            self._drag = None
            bar = self.bars[index]
            if (round(start, 3), round(end, 3)) != (round(bar.start, 3), round(bar.end, 3)):
                self.barChanged.emit(index, round(start, 3), round(end, 3))
            self.update()
        super().mouseReleaseEvent(event)


class LayerTimeline(RangeTimeline):
    """Timeline of the extra texts: one lane per layer (the highest on top) over the song's
    audio. Drag a bar to change its time, or up/down to change its layer; the wheel zooms."""
    barMoved = Signal(int, float, float, int)  # index, start, end, layer

    def __init__(self, parent=None):
        super().__init__(1, parent)
        self.full = (0.0, 1.0)
        self._zoomed = False
        self._lane = None
        self.setToolTip(tr('Clic: buscar. Arrastra una barra para cambiar su tiempo, o hacia arriba/abajo para '
                           'cambiar su capa. Rueda del mouse: zoom.'))

    def set_lanes(self, lanes):
        super().set_lanes(lanes)
        self.setMinimumHeight(self.TOP + min(self.lanes, 3) * self.LANE + 8)

    def layer_lane(self, layer):
        return self.lanes - 1 - layer

    def lane_at(self, y):
        return int(min(self.lanes - 1, max(0, (y - self.TOP) // self.LANE)))

    def bar_rect(self, bar, start=None, end=None):
        if self._drag is not None and self._lane is not None and self.bars[self._drag[0]] is bar:
            bar = bar._replace(lane=self._lane)
        return super().bar_rect(bar, start, end)

    def set_full(self, lo, hi):
        """Whole song; keeps the current zoom when it still fits."""
        self.full = (lo, max(lo + .1, hi))
        a, b = self.span
        if not self._zoomed or not (lo <= a < b <= self.full[1]) or b - a < .2:
            self.span, self._zoomed = self.full, False

    def wheelEvent(self, event):
        lo, hi = self.full
        a, b = self.span
        k = .8 if event.angleDelta().y() > 0 else 1.25
        t = self.x_time(event.position().x())
        width = min(hi - lo, max(1.0, (b - a) * k))
        a = min(max(lo, t - (t - a) * width / max(.001, b - a)), hi - width)
        self.span = (a, a + width)
        self._zoomed = width < hi - lo
        self.update()
        event.accept()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if self._drag is not None and self._drag[1] == 'move':
            self._lane = self.lane_at(event.position().y())
            self.update()

    def mouseReleaseEvent(self, event):
        self._scrub = False
        if self._drag is not None:
            index, mode, _grab, start, end = self._drag
            bar = self.bars[index]
            lane = self._lane if mode == 'move' and self._lane is not None else bar.lane
            self._drag, self._lane = None, None
            if (round(start, 3), round(end, 3), lane) != (round(bar.start, 3), round(bar.end, 3), bar.lane):
                self.barMoved.emit(index, round(start, 3), round(end, 3), self.lanes - 1 - lane)
            self.update()
        QWidget.mouseReleaseEvent(self, event)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setPen(QColor(147, 165, 191, 150))
        font = p.font()
        font.setPointSizeF(max(6.5, font.pointSizeF() - 1.5))
        p.setFont(font)
        for lane in range(self.lanes):
            rect = self.lane_rect(lane)
            p.drawText(rect.adjusted(0, 0, -6, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       tr('Capa {0}').format(self.lanes - 1 - lane))
        p.end()


class Waveform(QWidget):
    seek = Signal(float)
    edge_moved = Signal(str, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.project = None
        self.peaks = []
        self.audio_duration = 0
        self.position = 0
        self.selected = -1
        self.zoom = False
        self.dragging = None
        self.drag_time = None
        self.hint = tr('Carga audio o video para ver la forma de onda.')
        self.setMinimumHeight(105)
        self.setMaximumHeight(145)
        self.setMouseTracking(True)
        self.setToolTip(tr('Clic: buscar. Arrastra los extremos de la frase seleccionada para ajustar sus tiempos.'))

    def range(self):
        duration = self.project.duration if self.project else 12
        if self.zoom and self.project and 0 <= self.selected < len(self.project.cues):
            cue = self.project.cues[self.selected]
            return max(0, cue.start - 1.5), min(duration, cue.end + 1.5)
        return 0, duration

    def x_time(self, x):
        lo, hi = self.range()
        return max(lo, min(hi, lo + x / max(1, self.width()) * (hi - lo)))

    def time_x(self, t):
        lo, hi = self.range()
        return (t - lo) / max(0.001, hi - lo) * self.width()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor('#101b2b'))
        lo, hi = self.range()
        mid = (self.height() + 20) / 2
        if self.project:
            for i, cue in enumerate(self.project.cues):
                a, b = self.time_x(cue.start), self.time_x(cue.end)
                if b < 0 or a > self.width():
                    continue
                selected = i == self.selected
                p.fillRect(QRectF(a, 23, b-a, self.height()-23), QColor(99, 184, 255, 38 if selected else 9))
                # Provisional (unmarked) phrases: dashed boundaries.
                p.setPen(QPen(QColor('#ffe49c' if selected else '#3e5675'), 2 if selected else 1,
                              Qt.PenStyle.SolidLine if cue.timed else Qt.PenStyle.DashLine))
                p.drawLine(QPointF(a, 23), QPointF(a, self.height()))
                if selected:
                    p.drawLine(QPointF(b, 23), QPointF(b, self.height()))
        if self.peaks and self.audio_duration:
            norm = max(max(self.peaks), 0.001)
            p.setPen(QPen(QColor('#6ba8c3'), 1))
            count = len(self.peaks)
            for x in range(0, self.width(), 2):
                # Each 2 px column shows the loudest peak in its time range, so short
                # attacks stay visible when a long song is zoomed out.
                t0 = lo + x / max(1, self.width()) * (hi - lo)
                t1 = lo + (x + 2) / max(1, self.width()) * (hi - lo)
                first = max(0, int(t0 / self.audio_duration * count))
                last = min(count, max(first + 1, int(math.ceil(t1 / self.audio_duration * count))))
                peak = max(self.peaks[first:last]) / norm if first < count else 0
                extent = peak * (self.height() - 32) * 0.43
                p.drawLine(QPointF(x, mid - extent), QPointF(x, mid + extent))
        else:
            p.setPen(QColor('#8295af'))
            p.drawText(QRectF(12, 40, self.width()-24, 36), Qt.AlignmentFlag.AlignCenter, self.hint)
        p.setPen(QColor('#93a5bf'))
        for i in range(7):
            t = lo + (hi - lo) * i / 6
            x = self.width() * i / 6
            p.drawText(QRectF(max(2, min(self.width()-78, x)), 2, 78, 20), time_text(t))
        x = self.time_x(self.position)
        p.setPen(QPen(QColor('#f6be6c'), 2))
        p.drawLine(QPointF(x, 22), QPointF(x, self.height()))
        if self.dragging in ('start', 'end') and self.drag_time is not None:
            # Live preview of the edge being dragged; applied on release.
            x = self.time_x(self.drag_time)
            p.setPen(QPen(QColor('#ffe49c'), 2, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(x, 23), QPointF(x, self.height()))
            label = QRectF(min(max(2, x + 4), self.width() - 80), self.height() - 22, 78, 18)
            p.fillRect(label, QColor(16, 27, 43, 220))
            p.setPen(QColor('#ffe49c'))
            p.drawText(label, Qt.AlignmentFlag.AlignCenter, time_text(self.drag_time))
        p.end()

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        x = event.position().x()
        if self.project and 0 <= self.selected < len(self.project.cues):
            cue = self.project.cues[self.selected]
            for name, t in (('start', cue.start), ('end', cue.end)):
                if abs(x - self.time_x(t)) < 9:
                    self.dragging = name
                    self.drag_time = t
                    self.update()
                    return
        self.dragging = 'seek'
        self.seek.emit(self.x_time(x))

    def mouseMoveEvent(self, event):
        if self.dragging == 'seek':
            self.seek.emit(self.x_time(event.position().x()))
        elif self.dragging:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            self.drag_time = self.x_time(event.position().x())
            self.update()

    def mouseReleaseEvent(self, event):
        if self.dragging and self.dragging != 'seek':
            self.edge_moved.emit(self.dragging, self.x_time(event.position().x()))
        self.dragging = None
        self.drag_time = None
        self.unsetCursor()
        self.update()


class KeyframeCurve(QWidget):
    add_requested = Signal(float, float)
    moved = Signal(int, float, float)
    seek_requested = Signal(float)
    editing_started = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cue = None
        self.elapsed = 0.0
        self.drag_index = None
        self.drag_value = None
        self.drag_origin = None
        self.lock_time = False  # Dragging keeps each point's time (X).
        self.lock_progress = False  # Dragging keeps each point's progress (Y).
        self.setMinimumHeight(180)
        self.setMaximumHeight(260)
        self.setToolTip(tr('Doble clic: agregar keyframe. Arrastra un punto interior para moverlo. Clic en el gráfico: buscar ese instante.'))

    def plot_rect(self):
        return QRectF(38, 12, max(1, self.width()-52), max(1, self.height()-42))

    def point_xy(self, t, progress):
        from .model import keyframe_points
        points = keyframe_points(self.cue)
        a, b = points[0][0], points[-1][0]
        rect = self.plot_rect()
        return QPointF(rect.left()+(t-a)/max(.001, b-a)*rect.width(), rect.bottom()-progress*rect.height())

    def point_value(self, pos):
        from .model import keyframe_points
        points = keyframe_points(self.cue)
        a, b = points[0][0], points[-1][0]
        rect = self.plot_rect()
        fraction = min(1, max(0, (pos.x()-rect.left())/rect.width()))
        progress = min(1, max(0, (rect.bottom()-pos.y())/rect.height()))
        return a+fraction*(b-a), progress

    def paintEvent(self, event):
        from .model import animation_progress, keyframe_points
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor('#101b2b'))
        rect = self.plot_rect()
        p.setPen(QColor('#344b69'))
        for i in range(5):
            y = rect.bottom()-i/4*rect.height()
            p.setPen(QColor('#344b69'))
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            p.setPen(QColor('#93a8c5'))
            p.drawText(QRectF(1, y-9, 34, 18), Qt.AlignmentFlag.AlignRight, str(i*25)+'%')
        if not self.cue:
            p.end()
            return
        points = keyframe_points(self.cue)
        if self.drag_index is not None and self.drag_value:
            points[self.drag_index+1] = self.drag_value
        p.setPen(QPen(QColor('#82c9ff' if self.cue.use_keyframes else '#66758b'), 2))
        for a, b in zip(points, points[1:]):
            p.drawLine(self.point_xy(*a), self.point_xy(*b))
        p.setBrush(QColor('#ffe49c'))
        p.setPen(Qt.PenStyle.NoPen)
        for i, point in enumerate(points):
            p.setBrush(QColor('#ffe49c' if 0 < i < len(points)-1 else '#7285a0'))
            p.drawEllipse(self.point_xy(*point), 5, 5)
        for i in range(4):
            t = points[0][0]+i/3*(points[-1][0]-points[0][0])
            x = rect.left()+i/3*rect.width()
            p.setPen(QColor('#93a8c5'))
            p.drawText(QRectF(max(0, min(self.width()-70, x-30)), rect.bottom()+5, 70, 20),
                       Qt.AlignmentFlag.AlignCenter, f'{t:.2f}s')
        if points[0][0] <= self.elapsed <= points[-1][0]:
            xy = self.point_xy(self.elapsed, animation_progress(self.cue, self.elapsed))
            p.setPen(QPen(QColor('#f6be6c'), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(xy.x(), rect.top()), QPointF(xy.x(), rect.bottom()))
            p.setBrush(QColor('#f6be6c'))
            p.drawEllipse(xy, 4, 4)
        p.end()

    def mousePressEvent(self, event):
        if not self.cue or event.button() != Qt.MouseButton.LeftButton:
            return
        for i, point in enumerate(self.cue.keyframes):
            xy = self.point_xy(point.time, point.progress)
            if (xy-event.position()).manhattanLength() < 13:
                self.editing_started.emit()
                self.drag_index = i
                self.drag_origin = self.drag_value = (point.time, point.progress)
                if self.lock_time != self.lock_progress:
                    self.setCursor(Qt.CursorShape.SizeVerCursor if self.lock_time else Qt.CursorShape.SizeHorCursor)
                return
        if self.plot_rect().contains(event.position()):
            self.seek_requested.emit(self.point_value(event.position())[0])

    def mouseMoveEvent(self, event):
        if self.drag_index is not None:
            time, progress = self.point_value(event.position())
            if self.lock_time:
                time = self.drag_origin[0]
            if self.lock_progress:
                progress = self.drag_origin[1]
            self.drag_value = (time, progress)
            self.update()

    def mouseReleaseEvent(self, event):
        if self.drag_index is not None:
            index, value, origin = self.drag_index, self.drag_value, self.drag_origin
            self.drag_index = self.drag_value = self.drag_origin = None
            self.unsetCursor()
            # A click without movement must not add an undo step.
            if value and (abs(value[0]-origin[0]) > 1e-6 or abs(value[1]-origin[1]) > 1e-6):
                self.moved.emit(index, *value)
            self.update()

    def mouseDoubleClickEvent(self, event):
        if self.cue and self.plot_rect().contains(event.position()):
            self.drag_index = None
            self.drag_value = None
            self.add_requested.emit(*self.point_value(event.position()))
