"""Blocks: named palettes, mid-phrase palette changes and backing vocals (sub-phrases)."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)

from ..i18n import tr
from ..model import PALETTE_KEYS, ColorChange, Palette, SubLine, time_text
from ..widgets import ColorButton


class BlocksMixin:
    """Mixin for MainWindow: palette editor (Design), block assignment and backing vocals
    (Line), palette changes (Keyframes)."""

    palette_uid = ''  # Palette shown in the Design editor.

    # --- helpers --------------------------------------------------------------------------
    def palette_by_uid(self, uid):
        return next((p for p in self.project.palettes if p.uid == uid), None)

    def palette_name(self, uid):
        palette = self.palette_by_uid(uid)
        return palette.name if palette else ''

    def fill_palette_combo(self, combo, current, none_label):
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(none_label, '')
        for palette in self.project.palettes:
            combo.addItem(palette.name, palette.uid)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.blockSignals(False)

    # --- Design: palette editor ----------------------------------------------------------
    def make_palette_group(self):
        group = QGroupBox(tr('Paletas por bloques'))
        box = QVBoxLayout(group)
        row = QHBoxLayout()
        self.palette_combo = QComboBox()
        self.palette_combo.currentIndexChanged.connect(self.choose_palette)
        row.addWidget(self.palette_combo, 1)
        for caption, method in ((tr('Nueva'), self.new_palette), (tr('Renombrar'), self.rename_palette),
                                (tr('Eliminar'), self.delete_palette)):
            button = QPushButton(caption)
            button.clicked.connect(method)
            row.addWidget(button)
            if method == self.rename_palette:
                self.palette_rename_button = button
            elif method == self.delete_palette:
                self.palette_delete_button = button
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
        box.addWidget(self.help_label(tr('Una paleta reemplaza los colores de las frases de su bloque (verso, coro...). '
                                         'Créala aquí y asígnala en «Frase»; cambiar la paleta actualiza todas sus frases. '
                                         'Las frases sin bloque usan los colores de arriba.')))
        return group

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
        for cue in self.project.cues:  # Phrases of that block go back to the project colours.
            if cue.palette == palette.uid:
                cue.palette = ''
            for change in cue.color_changes:
                if change.palette == palette.uid:
                    change.palette = ''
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

    # --- Line: block assignment -----------------------------------------------------------
    def make_block_assign_group(self):
        group = QGroupBox(tr('Bloque y colores'))
        form = QFormLayout(group)
        self.cue_palette_combo = QComboBox()
        self.cue_palette_combo.currentIndexChanged.connect(self.assign_cue_palette)
        form.addRow(tr('Bloque de esta frase'), self.cue_palette_combo)
        row = QHBoxLayout()
        self.block_from = self.spin(1, 9999, decimals=0, value=1)
        self.block_to = self.spin(1, 9999, decimals=0, value=1)
        apply_range = QPushButton(tr('Aplicar al rango'))
        apply_range.clicked.connect(self.assign_palette_range)
        for widget in (self.block_from, self.block_to, apply_range):
            row.addWidget(widget)
        form.addRow(tr('Frases (de / a)'), row)
        form.addRow(self.help_label(tr('El rango usa los números de la tabla; por ejemplo, del 9 al 14 para todo el coro.')))
        return group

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

    # --- Keyframes: mid-phrase palette changes ---------------------------------------------
    def make_color_change_group(self):
        group = QGroupBox(tr('Cambios de paleta en la frase'))
        box = QVBoxLayout(group)
        self.change_list = QListWidget()
        self.change_list.setMaximumHeight(110)
        self.change_list.currentRowChanged.connect(lambda _row: self.refresh_blocks() if not self.loading else None)
        box.addWidget(self.change_list)
        form = QFormLayout()
        self.change_time = self.spin(0, 36000, decimals=2, step=.05)
        self.change_time.valueChanged.connect(lambda v: self.set_change_value('time', v))
        form.addRow(tr('+Tiempo (s)'), self.change_time)
        self.change_palette = QComboBox()
        self.change_palette.currentIndexChanged.connect(
            lambda: self.set_change_value('palette', self.change_palette.currentData() or ''))
        form.addRow(tr('Pasa a'), self.change_palette)
        self.change_fade = self.spin(0, 10, decimals=2, step=.05)
        self.change_fade.valueChanged.connect(lambda v: self.set_change_value('fade', v))
        form.addRow(tr('Transición (s)'), self.change_fade)
        box.addLayout(form)
        row = QHBoxLayout()
        add = QPushButton(tr('Agregar en el cursor'))
        add.clicked.connect(self.add_color_change)
        remove = QPushButton(tr('Eliminar cambio'))
        remove.clicked.connect(self.remove_color_change)
        row.addWidget(add)
        row.addWidget(remove)
        box.addLayout(row)
        box.addWidget(self.help_label(tr('A media frase, toda la línea pasa a otra paleta: transición 0 es un corte seco; '
                                         'más tiempo funde los colores. El tiempo es relativo al inicio de la frase y se '
                                         'ajusta solo si cambias su duración.')))
        return group

    def current_change(self):
        cue = self.selected_cue()
        row = self.change_list.currentRow()
        if cue is None or not 0 <= row < len(cue.color_changes):
            return None
        return cue.color_changes[row]

    def add_color_change(self):
        cue = self.selected_cue()
        if cue is None:
            return
        offset = min(max(0.0, self.current_time() - cue.start), cue.duration)
        target = next((p.uid for p in self.project.palettes if p.uid != cue.palette), '')
        self.record()
        change = ColorChange(time=round(offset, 3), palette=target)
        cue.color_changes.append(change)
        cue.color_changes.sort(key=lambda c: c.time)
        self.changed(panels=True)
        self.change_list.setCurrentRow(cue.color_changes.index(change))
        if not self.project.palettes:
            self.statusBar().showMessage(tr('Crea una paleta en «Diseño» para elegir a qué colores cambia.'), 6000)

    def remove_color_change(self):
        cue, change = self.selected_cue(), self.current_change()
        if change is None:
            return
        self.record()
        cue.color_changes.remove(change)
        self.changed(panels=True)

    def set_change_value(self, key, value):
        cue, change = self.selected_cue(), self.current_change()
        if self.loading or change is None or getattr(change, key) == value:
            return
        self.record(('change', cue.uid, id(change), key))
        setattr(change, key, value)
        cue.color_changes.sort(key=lambda c: c.time)
        self.changed(panels=True)
        self.change_list.setCurrentRow(cue.color_changes.index(change))

    # --- Line: backing vocals ---------------------------------------------------------------
    def make_sub_group(self):
        group = QGroupBox(tr('Subfrases (voces de fondo)'))
        box = QVBoxLayout(group)
        self.sub_list = QListWidget()
        self.sub_list.setMaximumHeight(100)
        self.sub_list.currentRowChanged.connect(lambda _row: self.refresh_blocks() if not self.loading else None)
        box.addWidget(self.sub_list)
        form = QFormLayout()
        self.sub_start = self.spin(0, 360000, decimals=3, step=.05)
        self.sub_start.valueChanged.connect(lambda v: self.set_sub_value('start', v))
        form.addRow(tr('Inicio (s)'), self.sub_start)
        self.sub_end = self.spin(0, 360000, decimals=3, step=.05)
        self.sub_end.valueChanged.connect(lambda v: self.set_sub_value('end', v))
        form.addRow(tr('Final (s)'), self.sub_end)
        self.sub_original = QLineEdit()
        self.sub_original.editingFinished.connect(lambda: self.set_sub_value('original', self.sub_original.text()))
        form.addRow(tr('Original'), self.sub_original)
        self.sub_translation = QLineEdit()
        self.sub_translation.editingFinished.connect(lambda: self.set_sub_value('translation', self.sub_translation.text()))
        form.addRow(tr('Traducción'), self.sub_translation)
        self.sub_palette = QComboBox()
        self.sub_palette.currentIndexChanged.connect(lambda: self.set_sub_value('palette', self.sub_palette.currentData() or ''))
        form.addRow(tr('Colores'), self.sub_palette)
        box.addLayout(form)
        row = QHBoxLayout()
        for caption, method in ((tr('Agregar en el cursor'), self.add_sub), (tr('Inicio aquí'), lambda: self.mark_sub('start')),
                                (tr('Final aquí'), lambda: self.mark_sub('end')), (tr('Eliminar'), self.remove_sub)):
            button = QPushButton(caption)
            button.clicked.connect(method)
            row.addWidget(button)
        box.addLayout(row)
        box.addWidget(self.help_label(tr('Una subfrase es un coro o voz de fondo de esta frase: tiene sus propios tiempos y '
                                         'texto, aparece junto a la frase (más chica, entre paréntesis) y puede seguir '
                                         'después de que termine. Ctrl+M no la toca.')))
        return group

    def make_sub_style_group(self):
        group = QGroupBox(tr('Subfrases'))
        form = QFormLayout(group)
        position = self.combo([(tr('Debajo de la frase'), 'below'), (tr('Encima de la frase'), 'above')],
                              lambda v: self.set_style('sub_position', v))
        self.style_controls['sub_position'] = position
        form.addRow(tr('Posición'), position)
        size = self.spin(8, 180, decimals=0, step=1)
        size.valueChanged.connect(lambda v: self.set_style('sub_size', int(v)))
        self.style_controls['sub_size'] = size
        form.addRow(tr('Tamaño'), size)
        parentheses = QCheckBox(tr('Entre paréntesis'))
        parentheses.toggled.connect(lambda v: self.set_style('sub_parentheses', v))
        self.style_controls['sub_parentheses'] = parentheses
        form.addRow(parentheses)
        form.addRow(self.help_label(tr('Si no cabe del lado elegido dentro de la zona de texto, pasa al otro lado.')))
        return group

    def current_sub(self):
        cue = self.selected_cue()
        row = self.sub_list.currentRow()
        if cue is None or not 0 <= row < len(cue.subs):
            return None
        return cue.subs[row]

    def add_sub(self):
        cue = self.selected_cue()
        if cue is None:
            return
        duration = self.project.duration
        start = min(max(0.0, self.current_time()), max(0.0, duration - .05))
        end = min(duration, start + 2.0) if duration - start > .05 else start + .05
        self.record()
        line = SubLine(start=round(start, 3), end=round(end, 3), palette='')
        cue.subs.append(line)
        cue.subs.sort(key=lambda item: item.start)
        self.changed(tables=True, panels=True)
        self.sub_list.setCurrentRow(cue.subs.index(line))
        self.sub_original.setFocus()

    def remove_sub(self):
        cue, line = self.selected_cue(), self.current_sub()
        if line is None:
            return
        self.record()
        cue.subs.remove(line)
        self.changed(tables=True, panels=True)

    def mark_sub(self, edge):
        line = self.current_sub()
        if line is None:
            return
        t = self.current_time()
        if edge == 'start' and t >= line.end - .05 or edge == 'end' and t <= line.start + .05:
            self.statusBar().showMessage(tr('La subfrase necesita al menos 0.05 s entre inicio y final.'), 5000)
            return
        self.set_sub_value(edge, round(t, 3))

    def set_sub_value(self, key, value):
        cue, line = self.selected_cue(), self.current_sub()
        if self.loading or line is None or getattr(line, key) == value:
            return
        if key == 'start' and value >= line.end - .01 or key == 'end' and value <= line.start + .01:
            self.refresh_blocks()  # Invalid interval: show the stored value again.
            return
        self.record(('sub', line.uid, key))
        setattr(line, key, value)
        cue.subs.sort(key=lambda item: item.start)
        self.changed(tables=True, panels=True)
        self.sub_list.setCurrentRow(cue.subs.index(line))

    # --- refresh ----------------------------------------------------------------------------
    def refresh_blocks(self):
        old_loading = self.loading
        self.loading = True
        try:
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
            cue = self.selected_cue()
            count = max(1, len(self.project.cues))
            for spin in (self.block_from, self.block_to):
                spin.setMaximum(count)
            self.fill_palette_combo(self.cue_palette_combo, cue.palette if cue else '', tr('Colores del proyecto'))
            self.cue_palette_combo.setEnabled(cue is not None)
            # Palette changes of the selected phrase.
            row = self.change_list.currentRow()
            self.change_list.blockSignals(True)
            self.change_list.clear()
            for change in (cue.color_changes if cue else []):
                fade = tr(' · fundido {0:.2f} s').format(change.fade) if change.fade > 0 else ''
                self.change_list.addItem(tr('+{0:.2f} s → {1}{2}').format(
                    change.time, self.palette_name(change.palette) or tr('colores del proyecto'), fade))
            count = self.change_list.count()
            self.change_list.setCurrentRow(min(max(row, 0), count - 1) if count else -1)
            self.change_list.blockSignals(False)
            change = self.current_change()
            self.fill_palette_combo(self.change_palette, change.palette if change else '', tr('Colores del proyecto'))
            for widget in (self.change_time, self.change_palette, self.change_fade):
                widget.setEnabled(change is not None)
            if change is not None:
                self.change_time.setMaximum(max(0.01, cue.duration))
                self.change_time.setValue(change.time)
                self.change_fade.setValue(change.fade)
            # Backing vocals of the selected phrase.
            row = self.sub_list.currentRow()
            self.sub_list.blockSignals(True)
            self.sub_list.clear()
            for line in (cue.subs if cue else []):
                text = line.original or line.translation or tr('(sin texto)')
                self.sub_list.addItem(f'{time_text(line.start)} → {time_text(line.end)} · {text}')
            count = self.sub_list.count()
            self.sub_list.setCurrentRow(min(max(row, 0), count - 1) if count else -1)
            self.sub_list.blockSignals(False)
            line = self.current_sub()
            self.fill_palette_combo(self.sub_palette, line.palette if line else '', tr('Colores de la frase'))
            for widget in (self.sub_start, self.sub_end, self.sub_original, self.sub_translation, self.sub_palette):
                widget.setEnabled(line is not None)
            if line is not None:
                self.sub_start.setValue(line.start)
                self.sub_end.setValue(line.end)
                if not self.sub_original.hasFocus():
                    self.sub_original.setText(line.original)
                if not self.sub_translation.hasFocus():
                    self.sub_translation.setText(line.translation)
            else:
                self.sub_original.clear()
                self.sub_translation.clear()
        finally:
            self.loading = old_loading
