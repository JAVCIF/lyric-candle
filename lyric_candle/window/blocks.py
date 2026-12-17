"""Palettes tab (named palettes, block assignment, colour ranges inside a phrase) and
Sub-lines tab (backing vocals on a timeline)."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFontComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from ..i18n import tr
from ..model import PALETTE_KEYS, TRACKS, ColorMark, ColorRange, Palette, SubLine, retime_sub, show_breaks, time_text
from ..widgets import ColorButton, HoverFontComboBox, RangeTimeline, TimelineBar

PHRASE_BAR = '#3e5675'
SUB_BAR = '#8fb3d9'


class BlocksMixin:
    """Mixin for MainWindow: the Palettes and Sub-lines tabs."""

    palette_uid = ''      # Palette shown in the editor.
    range_index = -1      # Selected colour range of the selected phrase.
    pending_range = None  # (cue uid, relative start) after «Start here».
    sub_index = -1        # Selected backing vocal of the selected phrase.
    color_mark_index = -1  # Selected colour mark (in the list) of the selected phrase.

    # --- helpers --------------------------------------------------------------------------
    def palette_by_uid(self, uid):
        return next((p for p in self.project.palettes if p.uid == uid), None)

    def palette_name(self, uid):
        palette = self.palette_by_uid(uid)
        return palette.name if palette else ''

    def palette_swatch(self, uid):
        palette = self.palette_by_uid(uid)
        return palette.painted if palette else self.project.style.painted

    def fill_palette_combo(self, combo, current, none_label):
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(none_label, '')
        for palette in self.project.palettes:
            combo.addItem(palette.name, palette.uid)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.blockSignals(False)

    def play_buttons(self, row):
        play = QPushButton(tr('▶ Reproducir frase'))
        play.setToolTip(tr('Reproduce la frase seleccionada desde su inicio (como «Repetir frase»).'))
        play.clicked.connect(self.play_cue)
        row.addWidget(play)

    # --- Palettes tab -----------------------------------------------------------------------
    def make_palette_panel(self):
        scroll, layout = self.scroll_panel()
        group = QGroupBox(tr('Paletas'))
        box = QVBoxLayout(group)
        self.palette_combo = QComboBox()
        self.palette_combo.currentIndexChanged.connect(self.choose_palette)
        box.addWidget(self.palette_combo)
        row = QHBoxLayout()
        self.palette_new_button = QPushButton(tr('Nueva'))
        self.palette_new_button.clicked.connect(self.new_palette)
        self.palette_rename_button = QPushButton(tr('Renombrar'))
        self.palette_rename_button.clicked.connect(self.rename_palette)
        self.palette_delete_button = QPushButton(tr('Eliminar'))
        self.palette_delete_button.clicked.connect(self.delete_palette)
        for button in (self.palette_new_button, self.palette_rename_button, self.palette_delete_button):
            row.addWidget(button)
        box.addLayout(row)
        form = QFormLayout()
        self.palette_controls = {}
        for key, caption in (('fill', tr('Relleno inicial')), ('painted', tr('Relleno repintado')),
                             ('outline', tr('Contorno')), ('effect_color', tr('Color de énfasis'))):
            button = ColorButton('#ffffff')
            button.changed.connect(lambda c, k=key: self.set_palette_value(k, c))
            self.palette_controls[key] = button
            form.addRow(caption, button)
        width = self.spin(0, 20, decimals=1, step=.5)
        width.valueChanged.connect(lambda v: self.set_palette_value('outline_width', v))
        self.palette_controls['outline_width'] = width
        form.addRow(tr('Grosor del contorno'), width)
        box.addLayout(form)
        box.addWidget(self.help_label(tr('Una paleta es un juego de colores con nombre (verso, coro...). Las frases sin '
                                         'paleta usan los colores de «Diseño».')))
        layout.addWidget(group)

        group = QGroupBox(tr('Bloque de la frase'))
        form = QFormLayout(group)
        self.cue_palette_combo = QComboBox()
        self.cue_palette_combo.currentIndexChanged.connect(self.assign_cue_palette)
        self.cue_palette_label = QLabel(tr('Frase'))
        form.addRow(self.cue_palette_label, self.cue_palette_combo)
        row = QHBoxLayout()
        self.block_from = self.spin(1, 9999, decimals=0, value=1)
        self.block_to = self.spin(1, 9999, decimals=0, value=1)
        apply_range = QPushButton(tr('Aplicar al rango'))
        apply_range.clicked.connect(self.assign_palette_range)
        for widget in (self.block_from, self.block_to):
            row.addWidget(widget)
        form.addRow(tr('Frases (de / a)'), row)
        form.addRow(apply_range)
        form.addRow(self.help_label(tr('Elige la paleta y aplícala a esta frase o a un rango con los números de la tabla '
                                       '(por ejemplo, del 9 al 14 para todo el coro). La columna «Bloque» lo muestra.')))
        layout.addWidget(group)

        group = QGroupBox(tr('Colores dentro de la frase'))
        box = QVBoxLayout(group)
        self.color_timeline = RangeTimeline(1)
        self.color_timeline.center_line = True
        self.color_timeline.empty_text = tr('Sin rangos: toda la frase usa su bloque.')
        self.color_timeline.seekRequested.connect(self.seek)
        self.color_timeline.barSelected.connect(self.choose_color_range)
        self.color_timeline.barChanged.connect(self.move_color_range)
        box.addWidget(self.color_timeline)
        row = QHBoxLayout()
        self.play_buttons(row)
        remove = QPushButton(tr('Eliminar rango'))
        remove.clicked.connect(self.remove_color_range)
        row.addWidget(remove)
        box.addLayout(row)
        row = QHBoxLayout()
        for caption, method in ((tr('Inicio aquí'), self.range_mark_start), (tr('Fin aquí'), self.range_mark_end)):
            button = QPushButton(caption)
            button.clicked.connect(method)
            row.addWidget(button)
        box.addLayout(row)
        form = QFormLayout()
        self.range_palette = QComboBox()
        self.range_palette.currentIndexChanged.connect(
            lambda: self.set_range_value('palette', self.range_palette.currentData() or ''))
        form.addRow(tr('Paleta del rango'), self.range_palette)
        self.range_fade = self.spin(0, 10, decimals=2, step=.05)
        self.range_fade.valueChanged.connect(lambda v: self.set_range_value('fade', v))
        form.addRow(tr('Transición (s)'), self.range_fade)
        self.range_release = QCheckBox(tr('Volver al color anterior al terminar el rango'))
        self.range_release.setToolTip(tr('Sin marcar, el color del rango se queda hasta que termine la frase.'))
        self.range_release.toggled.connect(lambda v: self.set_range_value('release', v))
        form.addRow(self.range_release)
        self.range_info = QLabel('')
        form.addRow(self.range_info)
        box.addLayout(form)
        box.addWidget(self.help_label(tr('Reproduce la frase (o arrastra la bolita) y, donde quieras otro color, pulsa '
                                         '«Inicio aquí» y luego «Fin aquí». Desde ese punto toda la línea usa la paleta del '
                                         'rango hasta que termine la frase; la siguiente vuelve a su color. Marca «Volver al '
                                         'color anterior» para que solo dure el rango. Transición 0 es un corte seco; con más '
                                         'tiempo los colores se funden.')))
        layout.addWidget(group)
        layout.addWidget(self.make_mark_group())
        layout.addStretch()
        return scroll

    # --- colour by selection --------------------------------------------------------------------
    def make_mark_group(self):
        group = QGroupBox(tr('Color por selección'))
        box = QVBoxLayout(group)
        form = QFormLayout()
        self.mark_track = QComboBox()
        self.mark_track.addItem(tr('Original'), 'original')
        self.mark_track.addItem(tr('Traducción'), 'translation')
        self.mark_track.currentIndexChanged.connect(lambda: self.refresh_blocks() if not self.loading else None)
        form.addRow(tr('Pista'), self.mark_track)
        box.addLayout(form)
        self.mark_text = QPlainTextEdit()
        self.mark_text.setReadOnly(True)
        self.mark_text.setMaximumHeight(64)
        self.mark_text.selectionChanged.connect(self.mark_text_selected)
        box.addWidget(self.mark_text)
        form = QFormLayout()
        self.mark_palette = QComboBox()
        self.mark_palette.currentIndexChanged.connect(lambda: self.set_mark_value('palette', self.mark_palette.currentData() or ''))
        form.addRow(tr('Paleta'), self.mark_palette)
        self.mark_mode = QComboBox()
        self.mark_mode.addItem(tr('Solo esta parte'), False)
        self.mark_mode.addItem(tr('Desde aquí en adelante'), True)
        self.mark_mode.currentIndexChanged.connect(lambda: self.set_mark_value('carry', self.mark_mode.currentData()))
        form.addRow(tr('Alcance'), self.mark_mode)
        box.addLayout(form)
        row = QHBoxLayout()
        for caption, method in ((tr('Aplicar a la selección'), self.apply_color_mark), (tr('Quitar marca'), self.remove_color_mark)):
            button = QPushButton(caption)
            button.clicked.connect(method)
            row.addWidget(button)
        box.addLayout(row)
        self.mark_list = QListWidget()
        self.mark_list.setMaximumHeight(90)
        self.mark_list.currentRowChanged.connect(self.choose_color_mark)
        box.addWidget(self.mark_list)
        box.addWidget(self.help_label(tr('Selecciona parte del texto, como en «Sílabas», elige la paleta y aplícala. «Solo esta '
                                         'parte»: esas letras van en esa paleta y el resto sigue normal (por ejemplo, «die» en '
                                         'rojo). «Desde aquí en adelante»: el resto de la línea y las frases siguientes siguen '
                                         'en esa paleta hasta una frase con bloque propio u otra marca así. La columna «Bloque» '
                                         'muestra «→ paleta» en las frases que la heredan.')))
        return group

    def marks_of_track(self, cue):
        track = self.mark_track.currentData()
        return [m for m in cue.color_marks if m.track == track] if cue else []

    def current_mark(self):
        marks = self.marks_of_track(self.selected_cue())
        return marks[self.color_mark_index] if 0 <= self.color_mark_index < len(marks) else None

    def mark_text_selected(self):
        if self.loading:
            return
        if self.mark_text.textCursor().hasSelection() and self.color_mark_index != -1:
            self.color_mark_index = -1  # A new selection: the combos are for a new mark.
            self.mark_list.blockSignals(True)
            self.mark_list.setCurrentRow(-1)
            self.mark_list.blockSignals(False)

    def choose_color_mark(self, row):
        if self.loading:
            return
        self.color_mark_index = row
        mark = self.current_mark()
        if mark is not None:  # Show which letters it covers.
            text = self.mark_text.toPlainText()
            cursor = self.mark_text.textCursor()
            utf16 = [len(text[:i].encode('utf-16-le')) // 2 for i in (mark.begin, mark.end)]
            self.loading = True
            cursor.setPosition(utf16[0])
            cursor.setPosition(utf16[1], cursor.MoveMode.KeepAnchor)
            self.mark_text.setTextCursor(cursor)
            self.loading = False
        self.refresh_blocks()

    def apply_color_mark(self):
        cue = self.selected_cue()
        cursor = self.mark_text.textCursor()
        if cue is None or not cursor.hasSelection():
            self.statusBar().showMessage(tr('Selecciona primero las letras en el recuadro de texto.'), 5000)
            return
        track = self.mark_track.currentData()
        text = getattr(cue, track)
        raw = text.encode('utf-16-le')
        begin = len(raw[:cursor.selectionStart() * 2].decode('utf-16-le'))
        end = len(raw[:cursor.selectionEnd() * 2].decode('utf-16-le'))
        if end <= begin:
            return
        self.record()
        # A new mark replaces the marks it overlaps on that track.
        cue.color_marks = [m for m in cue.color_marks if m.track != track or m.end <= begin or m.begin >= end]
        mark = ColorMark(track=track, begin=begin, end=end, palette=self.mark_palette.currentData() or '',
                         carry=bool(self.mark_mode.currentData()))
        cue.color_marks.append(mark)
        cue.color_marks.sort(key=lambda m: (m.track, m.begin))
        self.color_mark_index = self.marks_of_track(cue).index(mark)
        self.changed(tables=True, panels=True)

    def remove_color_mark(self):
        cue, mark = self.selected_cue(), self.current_mark()
        if mark is None:
            return
        self.record()
        cue.color_marks.remove(mark)
        self.color_mark_index = -1
        self.changed(tables=True, panels=True)

    def set_mark_value(self, key, value):
        mark = self.current_mark()
        if self.loading or mark is None or getattr(mark, key) == value:
            return
        self.record()
        setattr(mark, key, value)
        self.changed(tables=True, panels=True)

    def choose_palette(self):
        if self.loading:
            return
        self.palette_uid = self.palette_combo.currentData() or ''
        self.refresh_blocks()

    def new_palette(self):
        s = self.project.style
        self.record()
        palette = Palette(name=tr('Bloque {0}').format(len(self.project.palettes) + 1),
                          **{key: getattr(s, key) for key in PALETTE_KEYS})
        self.project.palettes.append(palette)
        self.palette_uid = palette.uid
        self.changed(tables=True, panels=True)

    def rename_palette(self):
        palette = self.palette_by_uid(self.palette_uid)
        if palette is None:
            return
        name, ok = QInputDialog.getText(self, tr('Renombrar paleta'), tr('Nombre del bloque:'), text=palette.name)
        name = name.strip()[:60]
        if ok and name and name != palette.name:
            self.record()
            palette.name = name
            self.changed(tables=True, panels=True)

    def delete_palette(self):
        palette = self.palette_by_uid(self.palette_uid)
        if palette is None:
            return
        self.record()
        self.project.palettes.remove(palette)
        for cue in self.project.cues:  # Its phrases, ranges and backing vocals go back to the defaults.
            if cue.palette == palette.uid:
                cue.palette = ''
            for stretch in cue.color_ranges:
                if stretch.palette == palette.uid:
                    stretch.palette = ''
            for line in cue.subs:
                if line.palette == palette.uid:
                    line.palette = ''
        self.palette_uid = self.project.palettes[0].uid if self.project.palettes else ''
        self.changed(tables=True, panels=True)
        self.statusBar().showMessage(tr('Paleta «{0}» eliminada; sus frases usan los colores del proyecto.').format(palette.name), 6000)

    def set_palette_value(self, key, value):
        palette = self.palette_by_uid(self.palette_uid)
        if self.loading or palette is None or getattr(palette, key) == value:
            return
        self.record(('palette', palette.uid, key))
        setattr(palette, key, value)
        self.changed(panels=True)

    def assign_cue_palette(self):
        cue = self.selected_cue()
        uid = self.cue_palette_combo.currentData() or ''
        if self.loading or cue is None or cue.palette == uid:
            return
        self.record()
        cue.palette = uid
        self.changed(tables=True, panels=True)

    def assign_palette_range(self):
        uid = self.cue_palette_combo.currentData() or ''
        first, last = sorted((int(self.block_from.value()), int(self.block_to.value())))
        cues = self.project.cues[first - 1:last]
        if not cues or all(cue.palette == uid for cue in cues):
            return
        self.record()
        for cue in cues:
            cue.palette = uid
        self.changed(tables=True, panels=True)
        self.statusBar().showMessage(tr('Frases {0}–{1}: {2}.').format(
            first, min(last, len(self.project.cues)), self.palette_name(uid) or tr('colores del proyecto')), 5000)

    # --- colour ranges inside the phrase ------------------------------------------------------
    def current_range(self):
        cue = self.selected_cue()
        if cue is None or not 0 <= self.range_index < len(cue.color_ranges):
            return None
        return cue.color_ranges[self.range_index]

    def choose_color_range(self, index):
        self.range_index = index
        self.refresh_blocks()

    def relative_now(self, cue):
        return round(min(max(0.0, self.current_time() - cue.start), cue.duration), 3)

    def range_mark_start(self):
        cue = self.selected_cue()
        if cue is None:
            return
        self.pending_range = (cue.uid, self.relative_now(cue))
        self.refresh_blocks()
        self.statusBar().showMessage(tr('Inicio del rango en +{0:.2f} s; ahora «Fin aquí».').format(self.pending_range[1]), 6000)

    def range_mark_end(self):
        cue = self.selected_cue()
        if cue is None:
            return
        if not self.pending_range or self.pending_range[0] != cue.uid:
            self.statusBar().showMessage(tr('Primero pulsa «Inicio aquí» donde empieza el rango.'), 5000)
            return
        start, end = sorted((self.pending_range[1], self.relative_now(cue)))
        if end - start < .05:
            self.statusBar().showMessage(tr('El rango necesita al menos 0.05 s.'), 5000)
            return
        target = next((p.uid for p in self.project.palettes if p.uid != cue.palette), '')
        self.record()
        stretch = ColorRange(start=start, end=end, palette=target)
        cue.color_ranges.append(stretch)
        cue.color_ranges.sort(key=lambda c: c.start)
        self.range_index = cue.color_ranges.index(stretch)
        self.pending_range = None
        self.changed(panels=True)
        if not self.project.palettes:
            self.statusBar().showMessage(tr('Crea una paleta arriba para darle otro color al rango.'), 6000)

    def remove_color_range(self):
        cue, stretch = self.selected_cue(), self.current_range()
        if stretch is None:
            return
        self.record()
        cue.color_ranges.remove(stretch)
        self.range_index = -1
        self.changed(panels=True)

    def move_color_range(self, index, start, end):
        cue = self.selected_cue()
        if cue is None or not 0 <= index < len(cue.color_ranges):
            return
        stretch = cue.color_ranges[index]
        self.record()
        stretch.start = round(max(0.0, start - cue.start), 3)
        stretch.end = round(min(cue.duration, end - cue.start), 3)
        cue.color_ranges.sort(key=lambda c: c.start)
        self.range_index = cue.color_ranges.index(stretch)
        self.changed(panels=True)

    def set_range_value(self, key, value):
        cue, stretch = self.selected_cue(), self.current_range()
        if self.loading or stretch is None or getattr(stretch, key) == value:
            return
        self.record(('range', cue.uid, id(stretch), key))
        setattr(stretch, key, value)
        self.changed(panels=True)

    # --- Sub-lines tab ---------------------------------------------------------------------
    def make_sub_panel(self):
        scroll, layout = self.scroll_panel()
        group = QGroupBox(tr('Subfrases de la frase'))
        box = QVBoxLayout(group)
        self.sub_heading = QLabel('')
        box.addWidget(self.sub_heading)
        self.sub_timeline = RangeTimeline(1)
        self.sub_timeline.empty_text = tr('Selecciona una frase en la tabla.')
        self.sub_timeline.seekRequested.connect(self.seek)
        self.sub_timeline.barSelected.connect(self.choose_sub_bar)
        self.sub_timeline.barChanged.connect(self.move_sub_bar)
        box.addWidget(self.sub_timeline)
        row = QHBoxLayout()
        self.play_buttons(row)
        for caption, method in ((tr('Agregar en el cursor'), self.add_sub), (tr('Eliminar'), self.remove_sub)):
            button = QPushButton(caption)
            button.clicked.connect(method)
            row.addWidget(button)
        box.addLayout(row)
        row = QHBoxLayout()
        for caption, method in ((tr('Inicio aquí'), lambda: self.mark_sub('start')), (tr('Final aquí'), lambda: self.mark_sub('end'))):
            button = QPushButton(caption)
            button.clicked.connect(method)
            row.addWidget(button)
        box.addLayout(row)
        button = QPushButton(tr('Marcar sílabas de esta subfrase'))
        button.setToolTip(tr('Abre Sílabas con esta subfrase: se marca igual que una frase.'))
        button.clicked.connect(lambda: self.choose_span_owner(self.current_sub()))
        box.addWidget(button)
        self.sub_info = QLabel('')
        self.sub_info.setWordWrap(True)
        box.addWidget(self.sub_info)
        form = QFormLayout()
        self.sub_tracks = QComboBox()
        for label, data in ((tr('Original y traducción'), 'both'), (tr('Solo el original'), 'original'),
                            (tr('Solo la traducción'), 'translation')):
            self.sub_tracks.addItem(label, data)
        self.sub_tracks.currentIndexChanged.connect(lambda: self.set_sub_value('tracks', self.sub_tracks.currentData()))
        form.addRow(tr('Se aplica a'), self.sub_tracks)
        self.sub_original = QLineEdit()
        self.sub_original.editingFinished.connect(lambda: self.set_sub_value('original', self.sub_original.text()))
        form.addRow(tr('Original'), self.sub_original)
        self.sub_translation = QLineEdit()
        self.sub_translation.editingFinished.connect(lambda: self.set_sub_value('translation', self.sub_translation.text()))
        form.addRow(tr('Traducción'), self.sub_translation)
        self.sub_position_combo = QComboBox()
        for label, data in ((tr('Como el ajuste general'), ''), (tr('Automática'), 'auto'), (tr('Debajo de su línea'), 'below'),
                            (tr('Encima de su línea'), 'above')):
            self.sub_position_combo.addItem(label, data)
        self.sub_position_combo.currentIndexChanged.connect(
            lambda: self.set_sub_value('position', self.sub_position_combo.currentData()))
        form.addRow(tr('Posición'), self.sub_position_combo)
        self.sub_palette = QComboBox()
        self.sub_palette.currentIndexChanged.connect(lambda: self.set_sub_value('palette', self.sub_palette.currentData() or ''))
        form.addRow(tr('Colores'), self.sub_palette)
        self.sub_font_own, self.sub_font_combo = self.font_choice(
            tr('Fuente propia'), lambda family: self.set_sub_value('font', family), self.sub_font_patch)
        form.addRow(self.sub_font_own, self.sub_font_combo)
        box.addLayout(form)
        box.addWidget(self.help_label(tr('La barra de arriba es la frase; cada subfrase tiene su propia barra. Arrastra sus '
                                         'bordes o muévela completa para ajustar cuándo aparece y cuánto dura; puede seguir '
                                         'después de que termine la frase. Su texto original va junto a la línea original y '
                                         'su traducción junto a la traducción. Ctrl+M no la toca.')))
        layout.addWidget(group)

        group = QGroupBox(tr('Ajuste general'))
        form = QFormLayout(group)
        position = self.combo([(tr('Automática · donde quepa sin tapar'), 'auto'), (tr('Ambas debajo de su línea'), 'below'),
                               (tr('Ambas encima de su línea'), 'above')], lambda v: self.set_style('sub_position', v))
        self.style_controls['sub_position'] = position
        form.addRow(tr('Posición'), position)
        size = self.spin(8, 180, decimals=0, step=1)
        size.valueChanged.connect(lambda v: self.set_style('sub_size', int(v)))
        self.style_controls['sub_size'] = size
        form.addRow(tr('Tamaño'), size)
        self.sub_style_font_own, self.sub_style_font = self.font_choice(
            tr('Otra fuente'), lambda family: self.set_style('sub_font', family),
            lambda project, family: replace(project, style=replace(project.style, sub_font=family)))
        form.addRow(self.sub_style_font_own, self.sub_style_font)
        parentheses = QCheckBox(tr('Entre paréntesis'))
        parentheses.toggled.connect(lambda v: self.set_style('sub_parentheses', v))
        self.style_controls['sub_parentheses'] = parentheses
        form.addRow(parentheses)
        form.addRow(self.help_label(tr('Automática: debajo, o encima si debajo taparía otra línea o se saldría de la zona. '
                                       'Ambas debajo / encima: siempre de ese lado; si no cabe, la línea se recorre (sube la '
                                       'traducción o baja el original) solo en las frases con subfrases. Con «Centro · '
                                       'principal arriba» van siempre fuera: encima del original y debajo de la traducción. '
                                       'La traducción se escala como el tamaño secundario.')))
        layout.addWidget(group)
        layout.addStretch()
        return scroll

    def font_choice(self, caption, apply, patch=None):
        """Checkbox + font list: unticked → '' (the default font); ticked → the chosen family.
        patch(project, family) → project shows a hovered family in the preview before choosing it."""
        check = QCheckBox(caption)
        combo = HoverFontComboBox()
        if patch is not None:
            combo.fontHovered.connect(lambda family: self.font_patch_preview(lambda project: patch(project, family)))
            combo.previewEnded.connect(lambda: self.font_patch_preview(None))
        # Long family names must not widen the panel past the tab (it would scroll sideways).
        combo.setSizeAdjustPolicy(QFontComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(12)
        check.toggled.connect(lambda on: None if self.loading else apply(combo.currentFont().family() if on else ''))
        combo.currentFontChanged.connect(lambda font: None if self.loading or not check.isChecked() else apply(font.family()))
        return check, combo

    def font_patch_preview(self, patch):
        self.preview.preview_patch = patch
        self.preview.update()

    def show_font_choice(self, check, combo, family, fallback):
        check.setChecked(bool(family))
        combo.setCurrentFont(QFont(family or fallback))
        combo.setEnabled(bool(family))

    def sub_font_patch(self, project, family):
        """The project with the selected sub-line in another font (preview only)."""
        line = self.current_sub()
        if line is None:
            return project
        cues = [replace(cue, subs=[replace(sub, font=family) if sub.uid == line.uid else sub for sub in cue.subs])
                if line in cue.subs else cue for cue in project.cues]
        return replace(project, cues=cues)

    def current_sub(self):
        cue = self.selected_cue()
        if cue is None or not 0 <= self.sub_index < len(cue.subs):
            return None
        return cue.subs[self.sub_index]

    def choose_sub_bar(self, index):
        self.sub_index = index - 1  # Bar 0 is the phrase itself.
        self.refresh_blocks()

    def move_sub_bar(self, index, start, end):
        cue = self.selected_cue()
        if cue is None or not 1 <= index <= len(cue.subs):
            return
        line = cue.subs[index - 1]
        self.record()
        previous = line.duration
        line.start, line.end = max(0.0, start), min(self.project.duration, end)
        retime_sub(line, previous)
        self.sub_index = index - 1
        self.changed(tables=True, panels=True)

    def add_sub(self):
        cue = self.selected_cue()
        if cue is None:
            return
        duration = self.project.duration
        start = min(max(0.0, self.current_time()), max(0.0, duration - .05))
        end = min(duration, start + 2.0) if duration - start > .05 else start + .05
        self.record()
        cue.subs.append(SubLine(start=round(start, 3), end=round(end, 3)))
        self.sub_index = len(cue.subs) - 1
        self.changed(tables=True, panels=True)
        self.sub_original.setFocus()

    def remove_sub(self):
        cue, line = self.selected_cue(), self.current_sub()
        if line is None:
            return
        self.record()
        cue.subs.remove(line)
        self.sub_index = min(self.sub_index, len(cue.subs) - 1)
        self.changed(tables=True, panels=True)

    def mark_sub(self, edge):
        line = self.current_sub()
        if line is None:
            return
        t = round(self.current_time(), 3)
        if edge == 'start' and t >= line.end - .05 or edge == 'end' and t <= line.start + .05:
            self.statusBar().showMessage(tr('La subfrase necesita al menos 0.05 s entre inicio y final.'), 5000)
            return
        self.set_sub_value(edge, t)

    def set_sub_value(self, key, value):
        line = self.current_sub()
        if self.loading or line is None or getattr(line, key) == value:
            return
        self.record(('sub', line.uid, key))
        previous = line.duration
        setattr(line, key, value)
        if key in TRACKS and line.spans(key):
            line.spans(key).clear()  # Marks are text positions: a new text needs new marks.
            self.statusBar().showMessage(tr('El texto cambió: se quitaron sus marcas de sílabas.'), 6000)
        elif key in ('start', 'end'):
            retime_sub(line, previous)
        self.changed(tables=True, panels=True)

    # --- refresh --------------------------------------------------------------------------
    def update_block_timelines(self):
        """Playhead of both timelines (called on every position change)."""
        for timeline in (self.color_timeline, self.sub_timeline, self.span_timeline, self.overlay_timeline):
            timeline.position = self.position
            timeline.update()

    def refresh_blocks(self):
        old_loading = self.loading
        self.loading = True
        try:
            self.refresh_palette_tab()
            self.refresh_sub_tab()
        finally:
            self.loading = old_loading

    def refresh_palette_tab(self):
        palettes = self.project.palettes
        if self.palette_by_uid(self.palette_uid) is None:
            self.palette_uid = palettes[0].uid if palettes else ''
        self.palette_combo.blockSignals(True)
        self.palette_combo.clear()
        for palette in palettes:
            self.palette_combo.addItem(palette.name, palette.uid)
        if not palettes:
            self.palette_combo.addItem(tr('Sin paletas · crea una con «Nueva»'), '')
        self.palette_combo.setCurrentIndex(max(0, self.palette_combo.findData(self.palette_uid)))
        self.palette_combo.blockSignals(False)
        palette = self.palette_by_uid(self.palette_uid)
        for key, widget in self.palette_controls.items():
            widget.setEnabled(palette is not None)
            if palette is not None:
                if isinstance(widget, ColorButton):
                    widget.set_color(getattr(palette, key))
                else:
                    widget.setValue(getattr(palette, key))
        self.palette_rename_button.setEnabled(palette is not None)
        self.palette_delete_button.setEnabled(palette is not None)
        cue, index = self.selected_cue(), self.selected_index()
        for spin in (self.block_from, self.block_to):
            spin.setMaximum(max(1, len(self.project.cues)))
        self.cue_palette_label.setText(tr('Frase {0}').format(index + 1) if cue else tr('Frase'))
        self.fill_palette_combo(self.cue_palette_combo, cue.palette if cue else '', tr('Colores del proyecto'))
        self.cue_palette_combo.setEnabled(cue is not None)
        timeline = self.color_timeline
        timeline.peaks, timeline.audio_duration = self.waveform.peaks, self.waveform.audio_duration
        timeline.position = self.position
        if cue is None:
            timeline.span, timeline.bars, timeline.marker = (0.0, 1.0), [], None
            self.range_index = -1
        else:
            timeline.span = (cue.start, cue.end)
            timeline.bars = [TimelineBar(0, cue.start + r.start, cue.start + r.end, self.palette_swatch(r.palette),
                                         self.palette_name(r.palette) or tr('colores del proyecto'))
                             for r in cue.color_ranges]
            pending = self.pending_range if self.pending_range and self.pending_range[0] == cue.uid else None
            timeline.marker = cue.start + pending[1] if pending else None
            if not 0 <= self.range_index < len(cue.color_ranges):
                self.range_index = -1
        timeline.selected = self.range_index
        timeline.update()
        stretch = self.current_range()
        self.fill_palette_combo(self.range_palette, stretch.palette if stretch else '', tr('Colores del proyecto'))
        for widget in (self.range_palette, self.range_fade, self.range_release):
            widget.setEnabled(stretch is not None)
        self.range_release.setChecked(bool(stretch and stretch.release))
        if stretch is not None:
            self.range_fade.setValue(stretch.fade)
            self.range_info.setText(tr('Rango +{0:.2f} s → +{1:.2f} s ({2:.2f} s)').format(
                stretch.start, stretch.end, stretch.end - stretch.start))
        else:
            self.range_info.setText(tr('Selecciona un rango en la línea de tiempo para elegir su paleta.')
                                    if cue is not None and cue.color_ranges else '')
        self.refresh_mark_group()

    def refresh_mark_group(self):
        cue = self.selected_cue()
        track = self.mark_track.currentData()
        text = getattr(cue, track) if cue else ''
        if self.mark_text.toPlainText() != text:
            self.mark_text.setPlainText(text)
            self.color_mark_index = -1
        marks = self.marks_of_track(cue)
        if not 0 <= self.color_mark_index < len(marks):
            self.color_mark_index = -1
        self.mark_list.blockSignals(True)
        self.mark_list.clear()
        for mark in marks:
            scope = tr('desde aquí') if mark.carry else tr('solo esta parte')
            self.mark_list.addItem(tr('«{0}» → {1} · {2}').format(show_breaks(text[mark.begin:mark.end], spaced=False),
                                                              self.palette_name(mark.palette) or tr('colores del proyecto'), scope))
        self.mark_list.setCurrentRow(self.color_mark_index)
        self.mark_list.blockSignals(False)
        mark = self.current_mark()
        self.fill_palette_combo(self.mark_palette, mark.palette if mark else self.mark_palette.currentData() or '',
                                tr('Colores del proyecto'))
        self.mark_mode.setCurrentIndex(1 if mark is not None and mark.carry else 0 if mark is not None else self.mark_mode.currentIndex())
        self.mark_text.setEnabled(cue is not None)

    def refresh_sub_tab(self):
        cue, index = self.selected_cue(), self.selected_index()
        timeline = self.sub_timeline
        timeline.peaks, timeline.audio_duration = self.waveform.peaks, self.waveform.audio_duration
        timeline.position = self.position
        if cue is None:
            self.sub_heading.setText(tr('Sin frase seleccionada'))
            timeline.span, timeline.bars, timeline.highlight = (0.0, 1.0), [], None
            timeline.set_lanes(1)
            self.sub_index = -1
        else:
            self.sub_heading.setText(tr('Frase {0} · {1} subfrase(s)').format(index + 1, len(cue.subs)))
            lo = min([cue.start] + [line.start for line in cue.subs])
            hi = max([cue.end] + [line.end for line in cue.subs])
            pad = max(.5, (hi - lo) * .05)
            timeline.span = (max(0.0, lo - pad), min(self.project.duration, hi + pad))
            timeline.highlight = (cue.start, cue.end)
            text = (cue.original or cue.translation).replace('\n', ' ')
            bars = [TimelineBar(0, cue.start, cue.end, PHRASE_BAR, tr('Frase {0} · {1}').format(index + 1, text), False)]
            for lane, line in enumerate(cue.subs, start=1):
                color = self.palette_swatch(line.palette) if line.palette else SUB_BAR
                text = line.translation if line.tracks == 'translation' else line.original if line.tracks == 'original' else (
                    line.original or line.translation)
                bars.append(TimelineBar(lane, line.start, line.end, color, text or tr('(sin texto)')))
            timeline.bars = bars
            timeline.set_lanes(len(bars))
            if not 0 <= self.sub_index < len(cue.subs):
                self.sub_index = 0 if cue.subs else -1
        timeline.selected = self.sub_index + 1 if self.sub_index >= 0 else -1
        timeline.update()
        s = self.project.style
        self.show_font_choice(self.sub_style_font_own, self.sub_style_font, s.sub_font, s.font)
        line = self.current_sub()
        self.fill_palette_combo(self.sub_palette, line.palette if line else '', tr('Colores de la frase'))
        self.sub_tracks.setCurrentIndex(max(0, self.sub_tracks.findData(line.tracks if line else 'both')))
        self.show_font_choice(self.sub_font_own, self.sub_font_combo, line.font if line else '', s.sub_font or s.font)
        self.sub_position_combo.setCurrentIndex(max(0, self.sub_position_combo.findData(line.position if line else '')))
        for widget in (self.sub_original, self.sub_translation, self.sub_palette, self.sub_position_combo,
                       self.sub_tracks, self.sub_font_own):
            widget.setEnabled(line is not None)
        if line is not None:
            self.sub_original.setEnabled(line.tracks in ('both', 'original'))
            self.sub_translation.setEnabled(line.tracks in ('both', 'translation'))
        else:
            self.sub_font_combo.setEnabled(False)
        if line is not None:
            if not self.sub_original.hasFocus():
                self.sub_original.setText(line.original)
            if not self.sub_translation.hasFocus():
                self.sub_translation.setText(line.translation)
            self.sub_info.setText(tr('Subfrase {0}: {1} → {2} ({3:.2f} s)').format(
                self.sub_index + 1, time_text(line.start), time_text(line.end), line.duration))
        else:
            self.sub_original.clear()
            self.sub_translation.clear()
            self.sub_info.setText(tr('«Agregar en el cursor» crea una subfrase donde está la reproducción.') if cue else '')
