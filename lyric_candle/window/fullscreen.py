"""Full-screen preview: the preview widget moves to a full-screen window and back.

While in full screen, a bar with the waveform (or the layer timeline of Texts) appears at the
bottom when the mouse comes near, and a right click floats any tab of the editor over the
video. Both borrow the editor's own widgets, so everything keeps working as in the window."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout

from ..i18n import tr
from ..model import time_text
from ..widgets import FloatingPanel, FullscreenView, Preview

BAR_REACH = 170  # Pixels from the bottom edge where the mouse brings the bar up.
BAR_HIDE_MS = 2500


class _BarWatcher(QObject):
    """Mouse moves over the preview show the bottom bar; it hides after a while without them."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.MouseMove:
            self.window.fullscreen_mouse_moved(event.position().y())
        return False


class FullscreenMixin:
    """Mixin for MainWindow: full-screen preview with Space to play/pause and Esc to return."""

    fullscreen_view = None
    floating_panels = ()

    def is_fullscreen_preview(self):
        return self.fullscreen_view is not None

    def toggle_fullscreen_preview(self):
        if self.is_fullscreen_preview():
            self.exit_fullscreen_preview()
        else:
            self.enter_fullscreen_preview()

    # --- tabs that may float --------------------------------------------------------------
    def tab_open(self, widget):
        """Whether a tab is in use: the current one, or floating over the full-screen preview."""
        if self.is_fullscreen_preview():
            return any(panel.content is widget for panel in self.floating_panels)
        return self.tabs.currentWidget() is widget

    def show_tab(self, widget):
        """Bring a tab forward: its floating panel in full screen, the tab itself otherwise."""
        if self.is_fullscreen_preview():
            self.float_tab(widget)
        else:
            self.tabs.setCurrentWidget(widget)

    def tab_title(self, widget):
        return next((text for page, text in self.tab_pages if page is widget), '')

    def float_tab(self, widget):
        view = self.fullscreen_view
        panel = next((p for p in self.floating_panels if p.content is widget), None)
        if panel is None:
            index = self.tabs.indexOf(widget)
            if index < 0:
                return
            self.tabs.removeTab(index)
            panel = FloatingPanel(self.tab_title(widget), widget, view)
            panel.closed.connect(self.close_floating_panel)
            area = view.rect()
            remembered = self._panel_places.get(self.tab_title(widget))
            if remembered is not None:
                panel.setGeometry(remembered)
            else:
                offset = 28 * len(self.floating_panels)
                width = min(440, area.width() - 40)
                height = max(240, area.height() - BAR_REACH - 60 - offset)
                panel.setGeometry(area.width() - width - 20 - offset, 20 + offset, width, height)
            panel.keep_inside()
            self.floating_panels.append(panel)
            panel.show()
            self.set_texts_mode(self.texts_mode())
        if panel.folded():
            panel.toggle_fold()
        panel.raise_()

    def close_floating_panel(self, panel):
        if panel not in self.floating_panels:
            return
        self._panel_places[panel.title.text()] = panel.geometry()
        self.floating_panels.remove(panel)
        widget = panel.take()
        # Back to its place among the tabs that are there now.
        order = [page for page, _text in self.tab_pages]
        position = sum(1 for page in order[:order.index(widget)] if self.tabs.indexOf(page) >= 0)
        self.tabs.insertTab(position, widget, self.tab_title(widget))
        panel.hide()
        panel.deleteLater()
        if self.is_fullscreen_preview():
            self.set_texts_mode(self.texts_mode())
            self.preview.setFocus()

    # --- the bottom bar -------------------------------------------------------------------
    def make_fullscreen_bar(self, view):
        bar = QFrame(view)
        bar.setObjectName('fullscreenBar')
        bar.setStyleSheet('#fullscreenBar{background:rgba(8,14,24,225); border-top:1px solid #2c4060;}')
        layout = QVBoxLayout(bar)
        layout.setContentsMargins(10, 6, 10, 8)
        row = QHBoxLayout()
        self.fs_play = QPushButton()
        self.fs_play.clicked.connect(self.toggle_play)
        row.addWidget(self.fs_play)
        self.fs_time = QLabel()
        self.fs_time.setStyleSheet('color:#e3eaf6; background:transparent;')
        row.addWidget(self.fs_time)
        row.addStretch()
        hint = QLabel(tr('Clic derecho: paneles del editor · Esc: cerrar panel / salir'))
        hint.setStyleSheet('color:#93a5bf; background:transparent;')
        row.addWidget(hint)
        self.fs_pin = QCheckBox(tr('Fijar barra'))
        self.fs_pin.setStyleSheet('color:#e3eaf6; background:transparent;')
        self.fs_pin.toggled.connect(lambda on: self.show_fullscreen_bar() if on else self.bar_timer.start())
        row.addWidget(self.fs_pin)
        layout.addLayout(row)
        self._bar_layout = layout
        self._wave_slot = None
        bar.installEventFilter(self._bar_hover)
        return bar

    def borrow_waveform(self, borrow):
        """The editor's waveform / layer timeline goes to the bottom bar, unless the editor is
        on another monitor (then it stays there, where you edit)."""
        if borrow and self._wave_slot is None:
            holder = self.wave_stack.parentWidget().layout()
            self._wave_slot = (holder, holder.indexOf(self.wave_stack))
            self._bar_layout.addWidget(self.wave_stack)
        elif not borrow and self._wave_slot is not None:
            holder, index = self._wave_slot
            holder.insertWidget(max(0, index), self.wave_stack)
            self._wave_slot = None
            self.wave_stack.show()
        if self.fullscreen_view is not None:
            self.place_fullscreen_bar()

    # --- monitors -------------------------------------------------------------------------
    def fullscreen_screens(self):
        return QGuiApplication.screens()

    def fullscreen_target(self):
        """Monitor for the full-screen preview: the editor's, or another one if the option
        says so and there is one."""
        here = self.screen()
        if self.settings.value('fullscreen_monitor', 'same') == 'other':
            other = next((s for s in self.fullscreen_screens() if s is not here), None)
            if other is not None:
                return other
        return here

    def set_fullscreen_monitor(self, choice):
        self.settings.setValue('fullscreen_monitor', choice)

    def move_fullscreen_to(self, screen):
        view = self.fullscreen_view
        if view is None or screen is None:
            return
        self._fs_screen = screen
        apart = screen is not self.screen()
        self.space_shortcut.setEnabled(apart)  # The editor stays usable on its own monitor.
        self.borrow_waveform(not apart)
        view.showNormal()
        view.setGeometry(screen.geometry())
        view.showFullScreen()
        for panel in self.floating_panels:
            panel.keep_inside()
        view.activateWindow()
        self.preview.setFocus()

    def place_fullscreen_bar(self):
        view, bar = self.fullscreen_view, self.fs_bar
        if view is None:
            return
        height = bar.sizeHint().height()
        bar.setGeometry(0, view.height() - height, view.width(), height)
        for panel in self.floating_panels:
            panel.keep_inside()

    def show_fullscreen_bar(self):
        if self.fullscreen_view is None:
            return
        self.update_fullscreen_bar()
        self.place_fullscreen_bar()
        self.fs_bar.show()
        self.fs_bar.raise_()
        for panel in self.floating_panels:
            panel.raise_()
        if not self.fs_pin.isChecked():
            self.bar_timer.start()

    def hide_fullscreen_bar(self):
        if self.fullscreen_view is None or self.fs_pin.isChecked() or self.fs_bar.underMouse():
            return
        self.fs_bar.hide()

    def fullscreen_mouse_moved(self, y):
        if self.fullscreen_view is None:
            return
        if y >= self.fullscreen_view.height() - BAR_REACH:
            self.show_fullscreen_bar()

    def update_fullscreen_bar(self):
        if self.fullscreen_view is None:
            return
        self.fs_play.setText(tr('⏸ Pausa') if self.is_playing() else tr('▶ Reproducir'))
        self.fs_time.setText(f'{time_text(self.position)} / {time_text(self.project.duration)}')

    # --- entering and leaving -------------------------------------------------------------
    def enter_fullscreen_preview(self):
        if self.is_fullscreen_preview():
            return
        if self.area_button.isChecked():
            self.area_button.setChecked(False)  # The draw tool belongs to the editor view.
        view = FullscreenView()
        self.fullscreen_view = view
        self.floating_panels = []
        self._panel_places = getattr(self, '_panel_places', {})
        self.tab_pages = [(self.tabs.widget(i), self.tabs.tabText(i)) for i in range(self.tabs.count())]
        self._tab_before = self.tabs.currentWidget()
        self.space_shortcut.setEnabled(False)
        self._preview_slot = self.preview_layout.indexOf(self.preview)
        view.box.addWidget(self.preview)  # Reparents: playback keeps drawing into the same widget.
        self.preview.guides = False
        self.preview.backdrop = QColor('#000000')
        self.preview.setMouseTracking(True)
        self._bar_watch = _BarWatcher(self)
        self._bar_hover = _BarHover(self)
        self.preview.installEventFilter(self._bar_watch)
        self.fs_bar = self.make_fullscreen_bar(view)
        self.fs_bar.hide()
        target = self.fullscreen_target()
        self._fs_screen = target
        self.borrow_waveform(target is self.screen())
        if target is not self.screen():
            self.space_shortcut.setEnabled(True)
        self.bar_timer = QTimer(view)
        self.bar_timer.setSingleShot(True)
        self.bar_timer.setInterval(BAR_HIDE_MS)
        self.bar_timer.timeout.connect(self.hide_fullscreen_bar)
        self.fs_clock = QTimer(view)
        self.fs_clock.timeout.connect(self.update_fullscreen_bar)
        self.fs_clock.start(120)
        for action in self.shortcut_actions:  # Ctrl+M, Ctrl+Z… also work in this window.
            view.addAction(action)
        view.togglePlay.connect(self.toggle_play)
        view.exitRequested.connect(self.exit_fullscreen_preview)
        view.escapePressed.connect(self.fullscreen_escape)
        view.menuRequested.connect(self.fullscreen_menu)
        view.resized.connect(self.place_fullscreen_bar)
        self.set_texts_mode(self.texts_mode())
        if target is not None:
            view.setGeometry(target.geometry())
        view.showFullScreen()
        view.activateWindow()
        self.preview.setFocus()
        view.show_hint(tr('Espacio: reproducir / pausar · Clic derecho: paneles · Esc: salir'))
        self.fullscreen_button.setChecked(True)

    def fullscreen_escape(self):
        if self.floating_panels:
            self.close_floating_panel(self.floating_panels[-1])
        else:
            self.exit_fullscreen_preview()

    def fullscreen_menu(self, position):
        menu = QMenu(self.fullscreen_view)
        menu.addSection(tr('Paneles del editor'))
        for widget, text in self.tab_pages:
            action = menu.addAction(text)
            action.setCheckable(True)
            floating = next((p for p in self.floating_panels if p.content is widget), None)
            action.setChecked(floating is not None)
            action.triggered.connect(lambda checked=False, w=widget, p=floating:
                                     self.close_floating_panel(p) if p is not None else self.float_tab(w))
        screens = self.fullscreen_screens()
        if len(screens) > 1:
            menu.addSection(tr('Monitor'))
            for number, screen in enumerate(screens, 1):
                label = tr('Monitor {0}').format(number) + (tr(' (el del editor)') if screen is self.screen() else '')
                action = menu.addAction(label)
                action.setCheckable(True)
                action.setChecked(screen is self._fs_screen)
                action.triggered.connect(lambda checked=False, s=screen: self.move_fullscreen_to(s))
        menu.addSeparator()
        pin = menu.addAction(tr('Fijar la barra de tiempo'))
        pin.setCheckable(True)
        pin.setChecked(self.fs_pin.isChecked())
        pin.triggered.connect(self.fs_pin.setChecked)
        menu.addAction(tr('Salir de pantalla completa'), self.exit_fullscreen_preview)
        menu.exec(position)

    def exit_fullscreen_preview(self):
        view = self.fullscreen_view
        if view is None:
            return
        for panel in list(self.floating_panels):
            self.close_floating_panel(panel)
        self.fullscreen_view = None  # First: closing the view asks for this again.
        self.fs_clock.stop()
        self.bar_timer.stop()
        self.borrow_waveform(False)
        self.preview.removeEventFilter(self._bar_watch)
        self.space_shortcut.setEnabled(True)  # tick() disables it again while a text field has focus.
        self.preview_layout.insertWidget(max(0, self._preview_slot), self.preview, 5)
        self.preview.guides = self.guides.isChecked()
        self.preview.backdrop = QColor(Preview.BACKDROP)
        if self._tab_before is not None and self.tabs.indexOf(self._tab_before) >= 0:
            self.tabs.setCurrentWidget(self._tab_before)
        self.set_texts_mode(self.texts_mode())  # Also restores the preview's mouse tracking.
        self.wave_stack.show()
        self.preview.show()
        self.preview.update()
        view.hide()
        view.deleteLater()
        self.fullscreen_button.setChecked(False)
        self.activateWindow()
        self.preview.setFocus()


class _BarHover(QObject):
    """The bar stays up while the mouse is over it."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Enter:
            self.window.bar_timer.stop()
        elif event.type() == QEvent.Type.Leave and not self.window.fs_pin.isChecked():
            self.window.bar_timer.start()
        return False
