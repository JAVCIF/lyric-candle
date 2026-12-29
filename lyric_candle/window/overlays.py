"""Texts tab: extra texts over the video (signs, captions), with their own list and a timeline
by layers that replace the phrase table and the waveform while the tab is open."""
from __future__ import annotations

import copy
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tr
from ..model import Overlay, OverlayKey, overlay_key_at, overlay_state, set_overlay_state, time_text
from ..widgets import ColorButton, LayerTimeline, TimelineBar

MAX_LAYER = 20


class OverlayMixin:
    """Mixin for MainWindow: the Texts tab."""
    overlay_uid = ''      # Selected extra text.
    overlay_rows = ()     # Uids in list order (by start time, then layer).

    # --- building -------------------------------------------------------------------------
    def make_overlay_page(self):
        """List of extra texts, shown instead of the phrase table while the Texts tab is open."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.overlay_count = QLabel(tr('TEXTOS'))
        bar.addWidget(self.overlay_count)
        bar.addStretch()
        for caption, method in ((tr('+ Texto'), self.add_overlay), (tr('Duplicar'), self.duplicate_overlay),
                                (tr('Eliminar'), self.delete_overlay)):
            button = QPushButton(caption)
            button.clicked.connect(method)
            bar.addWidget(button)
        layout.addLayout(bar)
        table = self.overlay_table = QTableWidget(0, 5)
        table.setHorizontalHeaderLabels(['#', tr('Capa'), tr('Inicio'), tr('Final'), tr('Texto')])
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.verticalHeader().hide()
        for col, width in ((0, 38), (1, 56), (2, 100), (3, 100)):
            table.setColumnWidth(col, width)
        table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        table.itemSelectionChanged.connect(self.overlay_row_selected)
        table.cellDoubleClicked.connect(lambda row, col: self.seek_overlay(self.overlay_rows[row]) if row < len(self.overlay_rows) else None)
        shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), table)
        shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        shortcut.activated.connect(self.delete_overlay)
        layout.addWidget(table)
        return page

    def make_overlay_timeline(self):
        timeline = self.overlay_timeline = LayerTimeline()
        timeline.empty_text = tr('Sin textos: «+ Texto» agrega uno donde está la reproducción.')
        timeline.seekRequested.connect(self.seek)
        timeline.barSelected.connect(lambda index: self.select_overlay(self.overlay_rows[index]) if index < len(self.overlay_rows) else None)
        timeline.barMoved.connect(self.overlay_bar_moved)
        return timeline

    def make_overlay_panel(self):
        scroll, layout = self.scroll_panel()
        layout.addWidget(self.help_label(tr('Textos que no son letra: carteles, notas o lo que aparece escrito en el video. '
                                            'Cada uno tiene su tiempo y su capa; las capas altas van encima. Mientras esta '
                                            'pestaña está abierta, la lista y la línea de tiempo muestran los textos.')))
        group = QGroupBox(tr('Texto seleccionado'))
        box = QVBoxLayout(group)
        self.overlay_heading = QLabel('')
        box.addWidget(self.overlay_heading)
        self.overlay_text = QPlainTextEdit()
        self.overlay_text.setMaximumHeight(86)
        self.overlay_text.setPlaceholderText(tr('Escribe el texto. Enter: otra línea.'))
        self.overlay_text.textChanged.connect(lambda: self.set_overlay_value('text', self.overlay_text.toPlainText()))
        box.addWidget(self.overlay_text)
        form = QFormLayout()
        self.overlay_controls = {}

        def number(key, low, high, decimals, step, label, suffix=''):
            spin = self.spin(low, high, decimals=decimals, step=step)
            if suffix:
                spin.setSuffix(suffix)
            spin.valueChanged.connect(lambda v, k=key: self.overlay_number(k, v))
            self.overlay_controls[key] = spin
            form.addRow(label, spin)
            return spin

        number('start', 0, 36000, 3, .05, tr('Inicio'))
        number('end', 0, 36000, 3, .05, tr('Final'))
        row = QHBoxLayout()
        for caption, edge in ((tr('Inicio aquí'), 'start'), (tr('Final aquí'), 'end')):
            button = QPushButton(caption)
            button.clicked.connect(lambda _=False, e=edge: self.mark_overlay(e))
            row.addWidget(button)
        form.addRow(row)
        form.addRow(self.help_label(tr('En esta pestaña Ctrl+M marca el inicio del texto y Ctrl+F su final.')))
        number('layer', 0, MAX_LAYER, 0, 1, tr('Capa'))
        box.addLayout(form)
        layout.addWidget(group)

        group = QGroupBox(tr('Posición y tamaño'))
        form = QFormLayout(group)
        number('x', -50, 150, 1, .5, tr('X'), ' %')
        number('y', -50, 150, 1, .5, tr('Y'), ' %')
        number('size', 6, 600, 0, 1, tr('Tamaño'), ' px')
        number('rotation', -180, 180, 1, 1, tr('Rotación'), ' °')
        row = QHBoxLayout()
        for caption, values in ((tr('Centrar'), {'x': .5, 'y': .5}), (tr('Sin rotación'), {'rotation': 0.0})):
            button = QPushButton(caption)
            button.clicked.connect(lambda _=False, v=values: self.set_overlay_values(v))
            row.addWidget(button)
        form.addRow(row)
        form.addRow(self.help_label(tr('En la vista previa: arrastra el texto para moverlo, el cuadrito de la esquina para '
                                       'cambiar su tamaño y el círculo de arriba para girarlo (Shift: de 15 en 15°).')))
        layout.addWidget(group)

        # Simple tracking: points in time; between them the text moves in a straight line.
        group = QGroupBox(tr('Seguimiento'))
        box = QVBoxLayout(group)
        self.overlay_track = QCheckBox(tr('Mover con puntos en el tiempo'))
        self.overlay_track.setToolTip(tr('Cada punto guarda posición, tamaño y giro en un momento; entre puntos el texto '
                                         'avanza en línea recta.'))
        self.overlay_track.toggled.connect(self.overlay_tracking_toggled)
        box.addWidget(self.overlay_track)
        self.overlay_track_info = self.help_label('')
        box.addWidget(self.overlay_track_info)
        row = QHBoxLayout()
        self.overlay_track_buttons = []
        for caption, method in ((tr('◀ Punto'), lambda: self.seek_overlay_key(-1)), (tr('Punto aquí'), self.add_overlay_key),
                                (tr('Quitar'), self.remove_overlay_key), (tr('Punto ▶'), lambda: self.seek_overlay_key(1))):
            button = QPushButton(caption)
            button.clicked.connect(method)
            row.addWidget(button)
            self.overlay_track_buttons.append(button)
        box.addLayout(row)
        box.addWidget(self.help_label(tr('Con puntos, mover el texto en la vista previa (o en los campos de arriba) cambia el '
                                         'punto de ese momento o agrega uno nuevo ahí. Los puntos se ven como rombos en su barra.')))
        layout.addWidget(group)

        group = QGroupBox(tr('Estilo'))
        form = QFormLayout(group)
        self.overlay_color = ColorButton('#FFFFFF')
        self.overlay_color.changed.connect(lambda v: self.set_overlay_value('color', v))
        form.addRow(tr('Color'), self.overlay_color)
        self.overlay_outline = ColorButton('#000000')
        self.overlay_outline.changed.connect(lambda v: self.set_overlay_value('outline', v))
        form.addRow(tr('Contorno'), self.overlay_outline)
        number('outline_width', 0, 40, 1, .5, tr('Grosor'), ' px')
        self.overlay_font_own, self.overlay_font = self.font_choice(
            tr('Fuente propia'), lambda family: self.set_overlay_value('font', family), self.overlay_font_patch)
        form.addRow(self.overlay_font_own, self.overlay_font)
        form.addRow(self.help_label(tr('Sin «Fuente propia» usa la fuente de la letra.')))
        self.overlay_align = QComboBox()
        for label, data in ((tr('Centro'), 'center'), (tr('Izquierda'), 'left'), (tr('Derecha'), 'right')):
            self.overlay_align.addItem(label, data)
        self.overlay_align.currentIndexChanged.connect(lambda: self.set_overlay_value('align', self.overlay_align.currentData()))
        form.addRow(tr('Alineación'), self.overlay_align)
        layout.addWidget(group)

        group = QGroupBox(tr('Fundido'))
        form = QFormLayout(group)
        number('fade_in', 0, 30, 2, .05, tr('Entrada'), ' s')
        number('fade_out', 0, 30, 2, .05, tr('Salida'), ' s')
        layout.addWidget(group)
        layout.addStretch()
        self.overlay_tab = scroll
        return scroll

    # --- state ----------------------------------------------------------------------------
    def current_overlay(self):
        return next((o for o in self.project.overlays if o.uid == self.overlay_uid), None)

    def overlay_font_patch(self, project, family):
        """The project with the selected text in another font (preview only)."""
        return replace(project, overlays=[replace(o, font=family) if o.uid == self.overlay_uid else o
                                          for o in project.overlays])

    def texts_mode(self):
        return self.tab_open(getattr(self, 'overlay_tab', None))

    def set_texts_mode(self, on):
        """The Texts tab swaps the phrase list and the waveform for its own list and timeline."""
        self.list_stack.setCurrentIndex(1 if on else 0)
        self.wave_stack.setCurrentIndex(1 if on else 0)
        self.marks_row.setVisible(not on)
        self.sync_row.setVisible(not on)
        self.preview.set_overlay_mode(on, self.overlay_uid)
        timeline = self.overlay_timeline
        self.wave_stack.setMaximumHeight(max(timeline.minimumHeight(), timeline.maximumHeight()) if on
                                         else self.waveform.maximumHeight())
        if on:
            self.refresh_overlays()

    def select_overlay(self, uid, seek=True):
        self.overlay_uid = uid or ''
        overlay = self.current_overlay()
        if seek and overlay is not None:
            self.seek_overlay(overlay.uid, only_outside=True)
        self.preview.overlay_uid = self.overlay_uid
        self.refresh_overlays()
        self.preview.update()

    def seek_overlay(self, uid, only_outside=False):
        overlay = next((o for o in self.project.overlays if o.uid == uid), None)
        if overlay is None:
            return
        if only_outside and overlay.start <= self.position < overlay.end:
            return
        # Past the fade-in, so the text is fully visible to place it.
        self.seek(min(overlay.end - .01, overlay.start + min(overlay.fade_in + .02, overlay.duration / 2)))

    def overlay_row_selected(self):
        if self.loading:
            return
        rows = self.overlay_table.selectionModel().selectedRows()
        if rows and rows[0].row() < len(self.overlay_rows):
            self.select_overlay(self.overlay_rows[rows[0].row()])

    # --- editing --------------------------------------------------------------------------
    def free_layer(self, start, end, skip=''):
        """Lowest layer with no other text at that time, so overlapping texts stack."""
        used = {o.layer for o in self.project.overlays if o.uid != skip and o.start < end and start < o.end}
        return next((layer for layer in range(MAX_LAYER + 1) if layer not in used), MAX_LAYER)

    def add_overlay(self):
        duration = self.project.duration
        start = round(min(max(0.0, self.current_time()), max(0.0, duration - .1)), 3)
        end = round(min(duration, start + 3.0), 3)
        if end - start < .1:
            end = start + .1
        overlay = Overlay(start=start, end=end, text=tr('Texto'), y=.18, layer=self.free_layer(start, end))
        self.record()
        self.project.overlays.append(overlay)
        self.overlay_uid = overlay.uid
        self.changed(panels=True)
        self.preview.overlay_uid = overlay.uid
        # At its very start the fade-in has not begun (opacity 0): step past it so it shows.
        self.seek_overlay(overlay.uid)
        self.overlay_text.setFocus()
        self.overlay_text.selectAll()

    def duplicate_overlay(self):
        overlay = self.current_overlay()
        if overlay is None:
            return
        twin = copy.deepcopy(overlay)  # Its tracking points too, not shared.
        twin.uid = Overlay().uid
        twin.start = round(overlay.end, 3)
        twin.end = round(min(self.project.duration, twin.start + overlay.duration), 3)
        if twin.end - twin.start < .1:  # No room after it: same time, next free layer.
            twin.start, twin.end = overlay.start, overlay.end
        twin.layer = self.free_layer(twin.start, twin.end)
        self.record()
        self.project.overlays.append(twin)
        self.select_overlay(twin.uid)
        self.changed(panels=True)

    def delete_overlay(self):
        overlay = self.current_overlay()
        if overlay is None:
            return
        rows = self.overlay_rows
        index = rows.index(overlay.uid) if overlay.uid in rows else 0
        self.record()
        self.project.overlays.remove(overlay)
        rest = [uid for uid in rows if uid != overlay.uid]
        self.overlay_uid = rest[min(index, len(rest) - 1)] if rest else ''
        self.preview.overlay_uid = self.overlay_uid
        self.changed(panels=True)

    def set_overlay_value(self, key, value):
        overlay = self.current_overlay()
        if self.loading or overlay is None or getattr(overlay, key) == value:
            return
        self.record(('overlay', overlay.uid, key))
        setattr(overlay, key, value)
        self.changed(panels=key != 'text')
        if key == 'text':  # Typing: refresh only what shows the text, keep the cursor.
            self.refresh_overlay_list()

    def set_overlay_values(self, values):
        overlay = self.current_overlay()
        if overlay is None:
            return
        self.record()
        set_overlay_state(overlay, self.current_time(), **values)
        self.changed(panels=True)

    # --- tracking points ------------------------------------------------------------------
    def overlay_tracking_toggled(self, on):
        overlay = self.current_overlay()
        if self.loading or overlay is None or bool(overlay.keys) == on:
            return
        self.record()
        if on:  # First point: where the text is now, at the playhead (inside its time).
            x, y, size, rotation = overlay_state(overlay, self.current_time())
            rel = round(min(max(0.0, self.current_time() - overlay.start), overlay.duration), 3)
            overlay.keys = [OverlayKey(rel, x, y, size, rotation)]
        else:  # Back to fixed values: where it is at the playhead.
            overlay.x, overlay.y, overlay.size, overlay.rotation = overlay_state(overlay, self.current_time())
            overlay.size = int(overlay.size)
            overlay.keys = []
        self.changed(panels=True)

    def add_overlay_key(self):
        overlay = self.current_overlay()
        if overlay is None:
            return
        t = self.current_time()
        if not overlay.start <= t <= overlay.end:
            self.statusBar().showMessage(tr('Lleva la reproducción dentro del tiempo del texto para poner un punto.'), 5000)
            return
        if not overlay.keys:
            self.overlay_tracking_toggled(True)
            return
        if overlay_key_at(overlay, t) is not None:
            return
        self.record()
        x, y, size, rotation = overlay_state(overlay, t)
        set_overlay_state(overlay, t, x=x, y=y, size=size, rotation=rotation)
        self.changed(panels=True)

    def remove_overlay_key(self):
        overlay = self.current_overlay()
        point = overlay_key_at(overlay, self.current_time()) if overlay is not None else None
        if point is None:
            self.statusBar().showMessage(tr('No hay un punto en este momento: usa ◀ Punto o Punto ▶ para ir a uno.'), 5000)
            return
        self.record()
        if len(overlay.keys) == 1:  # The last one: the text keeps that place, fixed.
            overlay.x, overlay.y, overlay.size, overlay.rotation = point.x, point.y, point.size, point.rotation
        overlay.keys.remove(point)
        self.changed(panels=True)

    def seek_overlay_key(self, direction):
        overlay = self.current_overlay()
        if overlay is None or not overlay.keys:
            return
        rel = self.current_time() - overlay.start
        times = [k.t for k in overlay.keys]
        target = (next((t for t in times if t > rel + .01), None) if direction > 0
                  else next((t for t in reversed(times) if t < rel - .01), None))
        if target is not None:
            self.seek(overlay.start + target)

    def overlay_follow(self):
        """While the playhead moves, the number fields show where a tracked text is."""
        overlay = self.current_overlay()
        if overlay is not None and overlay.keys and self.texts_mode() and not self.loading:
            self.refresh_overlay_controls()

    def overlay_number(self, key, value):
        overlay = self.current_overlay()
        if self.loading or overlay is None:
            return
        if key in ('x', 'y'):
            value = round(value / 100, 4)
        elif key in ('layer', 'size'):
            value = int(value)
        if key in ('x', 'y', 'size', 'rotation'):  # Where the text is now (its point, if tracked).
            if abs(overlay_state(overlay, self.current_time())[('x', 'y', 'size', 'rotation').index(key)] - value) < 1e-9:
                return
            self.record(('overlay', overlay.uid, key, round(self.current_time(), 2)))
            set_overlay_state(overlay, self.current_time(), **{key: value})
            self.changed(panels=True)
            return
        elif key == 'start':
            value = round(min(value, overlay.end - .05), 3)
        elif key == 'end':
            value = round(min(self.project.duration, max(value, overlay.start + .05)), 3)
        self.set_overlay_value(key, value)

    def mark_overlay(self, edge):
        overlay = self.current_overlay()
        if overlay is None:
            return
        t = round(self.current_time(), 3)
        if edge == 'start' and t >= overlay.end - .05 or edge == 'end' and t <= overlay.start + .05:
            self.statusBar().showMessage(tr('El texto necesita al menos 0.05 s entre inicio y final.'), 5000)
            return
        self.set_overlay_value(edge, t)

    def overlay_bar_moved(self, index, start, end, layer):
        if not 0 <= index < len(self.overlay_rows):
            return
        uid = self.overlay_rows[index]
        overlay = next((o for o in self.project.overlays if o.uid == uid), None)
        if overlay is None:
            return
        self.record()
        overlay.start, overlay.end = max(0.0, start), min(self.project.duration, end)
        overlay.layer = int(min(MAX_LAYER, max(0, layer)))
        self.overlay_uid = uid
        self.preview.overlay_uid = uid
        self.changed(panels=True)

    # Preview handles: the preview moves the text itself; one undo step per drag.
    def overlay_picked(self, uid):
        self.select_overlay(uid, seek=False)

    def overlay_edit_started(self, uid):
        self.record()

    def overlay_edited(self, uid):
        self.dirty = True
        self.refresh_overlay_controls()

    def overlay_edit_finished(self, uid):
        self.changed(panels=True)

    # --- refresh --------------------------------------------------------------------------
    def refresh_overlays(self):
        was_loading = self.loading
        self.loading = True
        try:
            if self.current_overlay() is None:
                self.overlay_uid = ''
            self.refresh_overlay_list()
            self.refresh_overlay_controls()
        finally:
            self.loading = was_loading

    def refresh_overlay_list(self):
        was_loading = self.loading
        self.loading = True
        try:
            overlays = sorted(self.project.overlays, key=lambda o: (o.start, o.layer))
            self.overlay_rows = [o.uid for o in overlays]
            self.overlay_count.setText(tr('TEXTOS · {0}').format(len(overlays)))
            table = self.overlay_table
            table.setRowCount(len(overlays))
            selected = -1
            for row, overlay in enumerate(overlays):
                values = (str(row + 1), str(overlay.layer), time_text(overlay.start), time_text(overlay.end),
                          overlay.text.replace('\n', ' ↵ '))
                for col, value in enumerate(values):
                    item = table.item(row, col)
                    if item is None:
                        item = QTableWidgetItem()
                        table.setItem(row, col, item)
                    item.setText(value)
                if overlay.uid == self.overlay_uid:
                    selected = row
            if selected >= 0:
                table.selectRow(selected)
            else:
                table.clearSelection()
            timeline = self.overlay_timeline
            timeline.peaks, timeline.audio_duration = self.waveform.peaks, self.waveform.audio_duration
            timeline.position = self.position
            timeline.set_lanes(min(MAX_LAYER + 1, max([o.layer for o in overlays] + [-1]) + 2))
            if self.wave_stack.currentIndex() == 1:
                self.wave_stack.setMaximumHeight(timeline.maximumHeight())
            timeline.set_full(0.0, self.project.duration)
            timeline.bars = [TimelineBar(timeline.layer_lane(o.layer), o.start, o.end, o.color,
                                         o.text.split('\n')[0] or tr('(sin texto)'),
                                         ticks=tuple(k.t for k in o.keys)) for o in overlays]
            timeline.selected = selected
            timeline.update()
        finally:
            self.loading = was_loading

    def refresh_overlay_controls(self):
        was_loading = self.loading
        self.loading = True
        try:
            overlay = self.current_overlay()
            for widget in (*self.overlay_controls.values(), self.overlay_text, self.overlay_color, self.overlay_outline,
                           self.overlay_font_own, self.overlay_align, self.overlay_track, *self.overlay_track_buttons):
                widget.setEnabled(overlay is not None)
            if overlay is None:
                self.overlay_heading.setText(tr('Sin texto seleccionado. «+ Texto» agrega uno.'))
                self.overlay_text.clear()
                self.overlay_font.setEnabled(False)
                return
            self.overlay_heading.setText(tr('{0} → {1} ({2:.2f} s) · capa {3}').format(
                time_text(overlay.start), time_text(overlay.end), overlay.duration, overlay.layer))
            if self.overlay_text.toPlainText() != overlay.text:
                self.overlay_text.setPlainText(overlay.text)
            x, y, size, rotation = overlay_state(overlay, self.current_time())
            self.overlay_track.setChecked(bool(overlay.keys))
            for button in self.overlay_track_buttons:
                button.setEnabled(bool(overlay.keys) or button.text() == tr('Punto aquí'))
            point = overlay_key_at(overlay, self.current_time())
            self.overlay_track_info.setText(
                tr('Sin puntos: el texto se queda donde lo pongas.') if not overlay.keys else
                tr('{0} punto(s) · {1}').format(len(overlay.keys), tr('estás sobre un punto') if point else
                                                tr('entre puntos: mover el texto agrega uno aquí')))
            values = {'start': overlay.start, 'end': overlay.end, 'layer': overlay.layer, 'x': x * 100,
                      'y': y * 100, 'size': size, 'rotation': rotation,
                      'outline_width': overlay.outline_width, 'fade_in': overlay.fade_in, 'fade_out': overlay.fade_out}
            for key, value in values.items():
                self.overlay_controls[key].setValue(value)
            self.overlay_color.set_color(overlay.color)
            self.overlay_outline.set_color(overlay.outline)
            self.show_font_choice(self.overlay_font_own, self.overlay_font, overlay.font, self.project.style.font)
            self.overlay_align.setCurrentIndex(max(0, self.overlay_align.findData(overlay.align)))
        finally:
            self.loading = was_loading
