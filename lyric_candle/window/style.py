"""Design and Effects tabs: layout, fonts, canvas, base video and export format."""
from __future__ import annotations

import subprocess
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from .. import media as media_tools
from ..i18n import tr
from ..media import canvas_size, describe_source, frame_rate, stream_info
from ..model import EFFECT_KEYS, SIDES, TRACKS, side_margins, video_source
from ..widgets import ColorButton, HoverFontComboBox, StepSpinBox
from .common import FPS_PRESETS, RESOLUTIONS, fps_text


class StyleMixin:
    """Mixin for MainWindow: design and Effects tabs: layout, fonts, canvas, base video and export format."""

    def make_style_panel(self):
        scroll, layout = self.scroll_panel()
        form = QFormLayout()
        self.style_controls = {}
        self.layout_combo = self.combo([(tr('Una línea'), 'one'), (tr('Dos líneas'), 'two')], lambda v: self.set_style('layout', v))
        self.style_controls['layout'] = self.layout_combo
        form.addRow(tr('Distribución'), self.layout_combo)
        self.position_combo = QComboBox()
        self.position_combo.currentIndexChanged.connect(lambda: self.set_style('position', self.position_combo.currentData()) if not self.loading else None)
        form.addRow(tr('Posición'), self.position_combo)
        self.primary_combo = self.combo([(tr('Original'), 'original'), (tr('Traducción'), 'translation')], lambda v: self.set_style('primary', v))
        self.style_controls['primary'] = self.primary_combo
        form.addRow(tr('Texto principal'), self.primary_combo)
        self.font_combo = HoverFontComboBox()
        self.font_combo.fontHovered.connect(self.font_hover)
        self.font_combo.fontCommitted.connect(self.font_commit)
        self.font_combo.previewEnded.connect(self.font_preview_end)
        form.addRow(tr('Fuente'), self.font_combo)
        self.font_preview_note = self.help_label(tr('Pasa el mouse por una fuente para probarla. Clic para aplicar; Esc para cancelar.'))
        form.addRow(self.font_preview_note)
        for key, caption, lo, hi in [('size', tr('Tamaño principal'), 8, 180), ('secondary_size', tr('Tamaño secundario'), 8, 180),
                                     ('gap', tr('Separación (px)'), 0, 180)]:
            spin = StepSpinBox()
            spin.setRange(lo, hi)
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(lambda v, k=key: self.set_style(k, v))
            self.style_controls[key] = spin
            form.addRow(caption, spin)
        for key, caption in [('fill', tr('Relleno inicial')), ('painted', tr('Relleno repintado')), ('outline', tr('Contorno'))]:
            button = ColorButton(getattr(self.project.style, key))
            button.changed.connect(lambda c, k=key: self.set_style(k, c))
            self.style_controls[key] = button
            form.addRow(caption, button)
        width = self.spin(0, 12, decimals=1, step=.5)
        width.valueChanged.connect(lambda v: self.set_style('outline_width', v))
        self.style_controls['outline_width'] = width
        form.addRow(tr('Grosor del contorno'), width)
        layout.addLayout(form)
        layout.addWidget(self.help_label(tr('Principal: arriba en dos líneas; secundario: abajo. Izquierda/derecha comparten margen; centrado comparte eje. Las animaciones nunca redistribuyen las letras.')))
        layout.addWidget(self.make_text_area_group())
        group = QGroupBox(tr('Lienzo y fondo'))
        gf = QFormLayout(group)
        # Item data are strings: QComboBox.findData compares Python tuples by identity.
        self.resolution = QComboBox()
        self.resolution.currentIndexChanged.connect(self.change_resolution)
        gf.addRow(tr('Resolución'), self.resolution)
        self.fps = QComboBox()
        self.fps.currentIndexChanged.connect(self.change_fps)
        gf.addRow(tr('FPS'), self.fps)
        self.total_duration = self.spin(.1, 36000, value=12)
        self.total_duration.valueChanged.connect(self.change_duration)
        gf.addRow(tr('Duración (s)'), self.total_duration)
        self.background = self.combo([(tr('Degradado'), 'gradient'), (tr('Imagen'), 'image'), (tr('Video'), 'video')], lambda v: self.set_style('background', v))
        self.style_controls['background'] = self.background
        gf.addRow(tr('Fondo'), self.background)
        self.background_fit = self.combo([(tr('Ajustar · imagen completa'), 'fit'), (tr('Rellenar · recorta los bordes'), 'fill'),
                                          (tr('Estirar · deforma'), 'stretch')], lambda v: self.set_style('background_fit', v))
        self.background_fit.setToolTip(tr('Cómo se acomoda la imagen o el video de fondo cuando su proporción no es la del '
                                          'lienzo. Ajustar deja franjas del color base; Rellenar cubre todo y recorta lo que sobra.'))
        self.style_controls['background_fit'] = self.background_fit
        gf.addRow(tr('Escala del fondo'), self.background_fit)
        self.bgcolor = ColorButton(self.project.style.background_color)
        self.bgcolor.changed.connect(lambda c: self.set_style('background_color', c))
        self.style_controls['background_color'] = self.bgcolor
        gf.addRow(tr('Color base'), self.bgcolor)
        btn = QPushButton(tr('Elegir imagen de fondo'))
        btn.clicked.connect(self.choose_image)
        gf.addRow(btn)
        btn = QPushButton(tr('Elegir video de fondo'))
        btn.setToolTip(tr('Para openings con el audio aparte: el audio manda en la duración. Un video más corto '
                          'termina con un fundido a negro; uno más largo que el audio no se acepta.'))
        btn.clicked.connect(self.choose_background_video)
        gf.addRow(btn)
        layout.addWidget(group)
        group = QGroupBox(tr('Video base y exportación'))
        vb = QVBoxLayout(group)
        self.match_media = QCheckBox(tr('Usar resolución y FPS del video base'))
        self.match_media.setToolTip(tr('El lienzo toma el tamaño y la velocidad de fotogramas del video cargado. '
                                    'Al cambiar de video se vuelven a leer.'))
        self.match_media.toggled.connect(self.match_media_toggled)
        vb.addWidget(self.match_media)
        ef = QFormLayout()
        self.export_format = self.combo([(tr('MP4 · H.264 + AAC'), 'mp4'), (tr('Igual que el video base'), 'source'),
                                         (tr('ProRes 4444 · solo letra con alfa'), 'prores_alpha')],
                                        lambda v: self.set_style('export_format', v))
        self.export_format.setToolTip(tr('«Igual que el video base» usa su contenedor (AVI, MKV, MOV…), su códec de video, '
                                      'formato de píxel y bitrate, y copia su audio sin recodificar. «ProRes 4444 · solo letra» exporta un .mov con canal alfa: solo la letra sobre fondo transparente, sin audio, aunque el proyecto use un video de fondo.'))
        self.style_controls['export_format'] = self.export_format
        ef.addRow(tr('Exportar como'), self.export_format)
        vb.addLayout(ef)
        self.source_label = self.help_label('')
        vb.addWidget(self.source_label)
        layout.addWidget(group)
        self.media_label = self.help_label(tr('Sin medio'))
        layout.addWidget(self.media_label)
        layout.addStretch()
        return scroll

    # --- Text area ----------------------------------------------------------------------
    def make_text_area_group(self):
        group = QGroupBox(tr('Zona de texto'))
        box = QVBoxLayout(group)
        form = QFormLayout()
        spin = StepSpinBox()
        spin.setRange(0, 240)
        spin.setKeyboardTracking(False)
        spin.setToolTip(tr('Mismo margen en los cuatro lados. Cambiarlo descarta la zona dibujada o los márgenes por lado.'))
        spin.valueChanged.connect(lambda v: self.set_style('margin', v))
        self.style_controls['margin'] = spin
        form.addRow(tr('Margen (px)'), spin)
        box.addLayout(form)
        grid = QGridLayout()
        self.side_spins = {}
        captions = {'margin_left': tr('Izquierda'), 'margin_top': tr('Arriba'),
                    'margin_right': tr('Derecha'), 'margin_bottom': tr('Abajo')}
        cells = {'margin_left': (0, 0), 'margin_right': (0, 2), 'margin_top': (1, 0), 'margin_bottom': (1, 2)}
        for key in SIDES:
            spin = StepSpinBox()
            spin.setRange(0, 2160)
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(lambda v, k=key: self.set_side_margin(k, v))
            self.side_spins[key] = spin
            row, column = cells[key]
            grid.addWidget(QLabel(captions[key]), row, column)
            grid.addWidget(spin, row, column + 1)
        box.addLayout(grid)
        buttons = QHBoxLayout()
        self.area_button = QPushButton(tr('Dibujar en la vista previa'))
        self.area_button.setCheckable(True)
        self.area_button.setToolTip(tr('Arrastra un rectángulo sobre la vista previa para elegir dónde va la letra. Esc cancela.'))
        self.area_button.toggled.connect(self.area_tool_toggled)
        buttons.addWidget(self.area_button)
        reset = QPushButton(tr('Usar todo el lienzo'))
        reset.setToolTip(tr('Vuelve al mismo margen en los cuatro lados.'))
        reset.clicked.connect(self.reset_text_area)
        buttons.addWidget(reset)
        box.addLayout(buttons)
        box.addWidget(self.help_label(tr('Útil con videos 4:3 o con franjas negras: dibuja la zona sobre la imagen y la letra '
                                         'se alinea y centra dentro de ella. La línea punteada muestra la zona actual.')))
        self.preview.areaDrawn.connect(self.text_area_drawn)
        self.preview.areaToolEnded.connect(lambda: self.area_button.setChecked(False))
        return group

    def refresh_text_area(self):
        for key, value in zip(SIDES, side_margins(self.project.style)):
            self.side_spins[key].setValue(value)

    def set_side_margin(self, key, value):
        if not self.loading and side_margins(self.project.style)[SIDES.index(key)] != value:
            self.set_style(key, value)

    def area_tool_toggled(self, on):
        self.preview.set_area_tool(on)
        if on and not self.preview.area_tool:
            self.area_button.setChecked(False)

    def text_area_drawn(self, rect):
        self.area_button.setChecked(False)
        s = self.project.style
        values = (round(rect.left()), round(rect.top()), round(s.width - rect.right()), round(s.height - rect.bottom()))
        values = tuple(max(0, v) for v in values)
        if values == side_margins(s) and all(getattr(s, key) is not None for key in SIDES):
            return
        self.record()
        for key, value in zip(SIDES, values):
            setattr(s, key, value)
        self.changed(panels=True)
        self.statusBar().showMessage(tr('Zona de texto: {0} × {1} px.').format(
            s.width - values[0] - values[2], s.height - values[1] - values[3]), 6000)

    def reset_text_area(self):
        s = self.project.style
        if all(getattr(s, key) is None for key in SIDES):
            return
        self.record()
        for key in SIDES:
            setattr(s, key, None)
        self.changed(panels=True)

    # --- Base video -------------------------------------------------------------------
    def media_info(self, quiet=True, wait=False):
        """ffprobe data of the loaded media, cached per file version; None if unavailable.
        Without wait, an uncached file is read in the background (the panels refresh when it
        arrives) so refreshing the window never blocks on ffprobe."""
        media = video_source(self.project)
        if not media or not Path(media).is_file() or not media_tools.executable('ffprobe'):
            return None
        try:
            key = (media, Path(media).stat().st_mtime)
        except OSError:
            return None
        if self._media_info[0] == key:
            return self._media_info[1]
        if not wait:
            self.start_probe(key, media)
            return None
        try:
            self._media_info = (key, stream_info(media))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:  # Unreadable file or ffprobe failure.
            self._media_info = (key, None)
            if not quiet:
                self.statusBar().showMessage(tr('No se pudo leer el video: ') + str(exc)[:200], 9000)
        return self._media_info[1]

    def probing(self):
        """Waiting for the background ffprobe of the loaded media (until its result arrives)."""
        return self.probe_job is not None

    def start_probe(self, key, media):
        if self.probe_job is not None and self.probe_job.key == key:
            return
        if self.probe_job is not None:
            self.probe_jobs.append(self.probe_job)  # Let it finish; its result is ignored.
        job = self.probe_job = media_tools.ProbeWorker(key, media, self)
        job.probed.connect(self.probe_ready)
        job.finished.connect(lambda j=job: self.probe_finished(j))
        job.start()

    def probe_finished(self, job):
        if job in self.probe_jobs:
            self.probe_jobs.remove(job)
        if self.probe_job is job:  # Ended without a result: stop showing «Leyendo…».
            self.probe_job = None
            self.update_source_label()

    def probe_ready(self, key, info, error):
        if self.probe_job is not None and self.probe_job.key == key:
            self.probe_job = None
        media = video_source(self.project)
        try:
            current = (media, Path(media).stat().st_mtime) if media else None
        except OSError:
            current = None
        if key != current:
            return  # Another file was loaded meanwhile.
        self._media_info = (key, info)
        s = self.project.style
        if self.adopt_pending and s.match_media and info and info.get('video'):
            size, rate = canvas_size(info['video']), frame_rate(info['video'])
            if size and (size != (s.width, s.height) or (rate and abs(rate - s.fps) > 1e-3)):
                # «Same as the base video»: the file changed since the project was saved.
                s.width, s.height = size
                if rate:
                    s.fps = rate
                self.dirty = True
                self.adopt_pending = False
                self.refresh_all()
                return
        self.adopt_pending = False
        self.refresh_panels()

    def base_video_canvas(self):
        """(width, height, fps) of the base video for the canvas, or None with a message."""
        if not media_tools.executable('ffprobe'):
            self.statusBar().showMessage(tr('Leer el video base necesita ffprobe (tools/ o PATH).'), 9000)
            return None
        info = self.media_info(quiet=False, wait=True)
        if not info or not info.get('video'):
            self.statusBar().showMessage(tr('Carga un video con «Audio / video» para usar su resolución y FPS.'), 9000)
            return None
        size = canvas_size(info['video'])
        if size is None:
            self.statusBar().showMessage(tr('El video no informa su resolución.'), 9000)
            return None
        return (*size, frame_rate(info['video']))

    def adopt_base_video(self):
        """Copy the base video's size/rate into the style. Caller records undo first."""
        canvas = self.base_video_canvas()
        if canvas is None:
            return False
        s = self.project.style
        s.width, s.height = canvas[0], canvas[1]
        if canvas[2]:
            s.fps = canvas[2]
        return True

    def match_media_toggled(self, enabled):
        s = self.project.style
        if self.loading or enabled == s.match_media:
            return
        if enabled:
            canvas = self.base_video_canvas()
            if canvas is None:
                self.refresh_panels()
                return
            self.record()
            s.width, s.height = canvas[0], canvas[1]
            if canvas[2]:
                s.fps = canvas[2]
        else:
            self.record()  # Keep the video's values; they become editable again.
        s.match_media = enabled
        self.changed(panels=True)

    def update_source_label(self):
        s = self.project.style
        info = self.media_info()
        if not video_source(self.project):
            text = tr('Sin medio. Carga un video para usar su resolución, FPS y formato.')
        elif not media_tools.executable('ffprobe'):
            text = tr('Instala ffprobe para leer las propiedades del video base.')
        elif info is None and self.probing():
            text = tr('Leyendo las propiedades del medio…')
        elif info is None:
            text = tr('No se pudieron leer las propiedades del medio.')
        else:
            text = tr('Video base: ') + describe_source(info)
            video = info.get('video')
            if video:
                size, rate = canvas_size(video), frame_rate(video)
                if size and (size != (s.width, s.height) or (rate and abs(rate - s.fps) > 1e-3)):
                    text += tr('\nEl lienzo ({0}×{1} · {2} fps) no coincide con el video.').format(s.width, s.height, fps_text(s.fps))
                elif size and (size[0], size[1]) != (int(video.get('width') or 0), int(video.get('height') or 0)):
                    text += tr('\nLienzo ajustado a {0}×{1} (rotación, píxeles no cuadrados o límites de tamaño).').format(size[0], size[1])
        self.source_label.setText(text)
        has_video = bool(info and info.get('video'))
        self.match_media.setEnabled(has_video or s.match_media)
        self.resolution.setEnabled(not s.match_media)
        self.fps.setEnabled(not s.match_media)

    def fill_canvas_controls(self):
        s = self.project.style
        self.resolution.clear()
        for w, h in RESOLUTIONS:
            self.resolution.addItem(f'{w} × {h}', f'{w}x{h}')
        key = f'{s.width}x{s.height}'
        if self.resolution.findData(key) < 0:
            self.resolution.addItem(f'{s.width} × {s.height} · ' + ('video' if s.match_media else tr('personalizada')), key)
        self.resolution.setCurrentIndex(self.resolution.findData(key))
        self.fps.clear()
        for value in FPS_PRESETS:
            self.fps.addItem(str(value), repr(float(value)))
        key = repr(float(s.fps))
        if self.fps.findData(key) < 0:
            self.fps.addItem(fps_text(s.fps) + (tr(' · video') if s.match_media else ''), key)
        self.fps.setCurrentIndex(self.fps.findData(key))

    def make_effect_panel(self):
        scroll, layout = self.scroll_panel()
        form = QFormLayout()
        scope = self.combo([(tr('Global · igual para todo'), 'global'), (tr('Por pista · original y traducción aparte'), 'track')],
                           lambda v: self.set_style('effects_scope', v))
        scope.setToolTip(tr('Por pista: cada pista tiene su propio modo, repintado, énfasis y fundidos; por ejemplo, '
                            'el original repintado y la traducción solo con desvanecimiento.'))
        self.style_controls['effects_scope'] = scope
        form.addRow(tr('Aplicación'), scope)
        self.effect_track = 'original'
        self.effect_track_combo = QComboBox()
        self.effect_track_combo.addItem(tr('Original'), 'original')
        self.effect_track_combo.addItem(tr('Traducción'), 'translation')
        self.effect_track_combo.currentIndexChanged.connect(self.choose_effect_track)
        form.addRow(tr('Editando la pista'), self.effect_track_combo)
        self.effect_track_label = form.labelForField(self.effect_track_combo)
        self.mode_combo = self.combo([(tr('1 · Repintado'), 'repaint'), (tr('2 · Desvanecimiento'), 'fade'),
                                      (tr('3 · Avanzado por sílabas'), 'advanced')], lambda v: self.set_style('mode', v))
        self.style_controls['mode'] = self.mode_combo
        form.addRow(tr('Modo'), self.mode_combo)
        layout.addLayout(form)
        layout.addWidget(self.help_label(tr('Repintado conserva la frase hasta su salida. Desvanecimiento usa opacidad. Avanzado combina ambos con las partes marcadas en «Sílabas».')))
        for key, caption in [('repaint', tr('Repintar en modo avanzado')), ('fade', tr('Desvanecer en modo avanzado')),
                              ('crossfade', tr('Solapar la salida con la siguiente frase'))]:
            check = QCheckBox(caption)
            check.toggled.connect(lambda v, k=key: self.set_style(k, v))
            self.style_controls[key] = check
            layout.addWidget(check)
        form = QFormLayout()
        for key, caption, lo, hi, step, dec in [('fade_in', tr('Entrada (s)'), 0, 3, .05, 2),
                                              ('fade_out', tr('Salida (s)'), 0, 3, .05, 2),
                                              ('lift', tr('Subida global (px)'), -100, 160, 1, 1),
                                              ('scale', tr('Escala global'), .5, 3, .05, 2)]:
            spin = self.spin(lo, hi, decimals=dec, step=step)
            spin.valueChanged.connect(lambda v, k=key: self.set_style(k, v))
            self.style_controls[key] = spin
            form.addRow(caption, spin)
        color = ColorButton(self.project.style.effect_color)
        color.changed.connect(lambda c: self.set_style('effect_color', c))
        self.style_controls['effect_color'] = color
        form.addRow(tr('Color de énfasis'), color)
        layout.addLayout(form)
        layout.addWidget(self.help_label(tr('Subida 0 y escala 1 desactivan el movimiento y el crecimiento. Cada marca puede sobrescribir estos valores. El énfasis regresa suavemente a la posición original.')))
        layout.addWidget(self.help_label(tr('Con solapado, la salida continúa después del final de la frase. Sin solapado, termina dentro de su intervalo. La duración del proyecto siempre recorta el resultado final.')))
        btn = QPushButton(tr('Abrir editor de sílabas'))
        btn.clicked.connect(lambda: self.show_tab(self.span_tab))
        layout.addWidget(btn)
        layout.addStretch()
        return scroll

    def combo(self, items, callback):
        box = QComboBox()
        for label, data in items:
            box.addItem(label, data)
        box.currentIndexChanged.connect(lambda: callback(box.currentData()) if not self.loading else None)
        return box

    def font_hover(self, family):
        if self.loading or not self._ui_ready:
            return
        self.preview.font_override = family
        self.font_preview_note.setText(tr('Vista previa: {0} · todavía sin aplicar').format(family))
        self.preview.update()
        cue = self.selected_cue()
        effective = self.preview.effective_project()
        if cue:
            overflow = self.preview.renderer.overflow(effective, cue)
            self.overflow_label.setText(tr('⚠ Con esta fuente la frase excede los márgenes.') if overflow else '')

    def font_preview_end(self):
        self.preview.font_override = ''
        if not self._ui_ready:
            return
        self.font_preview_note.setText(tr('Pasa el mouse por una fuente para probarla. Clic para aplicar; Esc para cancelar.'))
        self.preview.update()
        if not self.loading:
            self.update_labels()
        QTimer.singleShot(0, self.restore_font_control)

    def restore_font_control(self):
        if not self.font_combo.preview_open():
            self.font_combo.setCurrentFont(QFont(self.project.style.font))

    def font_commit(self, family):
        if not self.loading:
            self.font_preview_end()
            self.set_style('font', family)

    def fill_positions(self):
        self.position_combo.clear()
        if self.project.style.layout == 'one':
            items = [(tr('Superior izquierda'), 'left_top'), (tr('Inferior izquierda'), 'left_bottom'),
                     (tr('Superior derecha'), 'right_top'), (tr('Inferior derecha'), 'right_bottom'), (tr('Centro'), 'center')]
        else:
            items = [(tr('Izquierda · arriba / abajo'), 'left_split'), (tr('Derecha · arriba / abajo'), 'right_split'),
                     (tr('Izquierda arriba · derecha abajo'), 'left_right_split'),
                     (tr('Derecha arriba · izquierda abajo'), 'right_left_split'),
                     (tr('Centro · arriba / abajo'), 'center_split'), (tr('Centro · principal arriba'), 'center')]
        for caption, data in items:
            self.position_combo.addItem(caption, data)
        idx = self.position_combo.findData(self.project.style.position)
        self.position_combo.setCurrentIndex(max(0, idx))

    def style_value(self, key):
        """Value a Design/Effects control shows: per track when Effects apply per track."""
        s = self.project.style
        if key in EFFECT_KEYS and s.effects_scope == 'track':
            return s.track_effects.get(self.effect_track, {}).get(key, getattr(s, key))
        return getattr(s, key)

    def choose_effect_track(self):
        if self.loading or not getattr(self, '_ui_ready', False):
            return
        self.effect_track = self.effect_track_combo.currentData()
        self.refresh_all()

    def set_style(self, key, value):
        s = self.project.style
        if not self.loading and key in EFFECT_KEYS and s.effects_scope == 'track':
            if value is None or self.style_value(key) == value:
                return
            self.record(('effect', self.effect_track, key))
            s.track_effects.setdefault(self.effect_track, {})[key] = value
            self.changed(panels=True)
            return
        if self.loading or value is None or getattr(self.project.style, key) == value:
            return
        if key == 'effects_scope' and value == 'track':
            # Both tracks start from the current settings, so nothing changes until edited.
            self.record()
            for track in TRACKS:
                values = s.track_effects.setdefault(track, {})
                for effect in EFFECT_KEYS:
                    values.setdefault(effect, getattr(s, effect))
            s.effects_scope = 'track'
            self.changed(panels=True)
            return
        self.record(('style', key))
        setattr(self.project.style, key, value)
        if key == 'margin':  # «Margen» is every side: it replaces a drawn area.
            for side in SIDES:
                setattr(self.project.style, side, None)
        if key == 'layout':
            pos = self.project.style.position
            if value == 'one':
                # Crossed positions keep the main line's side.
                self.project.style.position = ('left_top' if pos.startswith('left') else
                                               'right_top' if pos.startswith('right') else 'center')
            else:
                self.project.style.position = 'left_split' if pos.startswith('left') else 'right_split' if pos.startswith('right') else 'center'
        self.changed(panels=True)
        if key == 'background' and value == 'video':
            self.request_still_frame()

    def change_resolution(self):
        data = self.resolution.currentData()
        if self.loading or not data:
            return
        width, height = (int(v) for v in data.split('x'))
        if (width, height) == (self.project.style.width, self.project.style.height):
            return
        self.record()
        self.project.style.width, self.project.style.height = width, height
        self.changed(panels=True)

    def change_fps(self):
        data = self.fps.currentData()
        if not self.loading and data:
            self.set_style('fps', float(data))

    def change_duration(self, value):
        if self.loading or value == self.project.duration:
            return
        self.record('duration')
        self.project.duration = value
        self.changed()
