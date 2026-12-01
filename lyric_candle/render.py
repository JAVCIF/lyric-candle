"""One fixed-layout painter for preview and exported frames."""
from __future__ import annotations

import math
from functools import lru_cache
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)

from .model import Project, animation_clock, animation_progress, text_area


class Run(NamedTuple):
    x: float            # Left edge inside the track block (row alignment included).
    advance: float
    span_index: int     # -1 when the text is not inside a syllable mark.
    path: QPainterPath  # Already placed at (x, row baseline).
    row: int
    span_before: float  # Width of the same mark on earlier rows (a mark may cross a line break).


class Row(NamedTuple):
    x: float            # Left edge of the row inside the block.
    y: float            # Baseline, relative to the first row's baseline.
    width: float
    before: float       # Width of the earlier rows: the plain repaint sweeps row after row.


class Geometry(NamedTuple):
    width: float        # Widest row.
    ascent: float       # Above the first baseline.
    descent: float      # Below the first baseline, through the last row.
    runs: tuple
    rows: tuple
    span_widths: dict   # Total width of each mark across rows.
    line_descent: float


@lru_cache(maxsize=1200)
def geometry(text, family, pixels, marked_ranges, align='left'):
    """Layout of one track. A line break (\n) starts another row; rows are aligned to the
    track's side (left, right or center) so a two-row phrase keeps its anchor."""
    font = QFont(family)
    font.setPixelSize(pixels)
    font.setWeight(QFont.Weight.DemiBold)
    # Disable kerning consistently so marking a boundary never shifts later letters.
    font.setKerning(False)
    fm = QFontMetricsF(font)
    parts = []
    pos = 0
    for index, (begin, end) in enumerate(marked_ranges):
        if begin > pos:
            parts.append((pos, begin, -1))
        parts.append((begin, end, index))
        pos = end
    if pos < len(text):
        parts.append((pos, len(text), -1))
    rows = [[]]
    for begin, end, span_index in parts:  # Cut every part at the line breaks it contains.
        pos = begin
        while pos < end:
            brk = text.find('\n', pos, end)
            if brk == -1:
                rows[-1].append((pos, end, span_index))
                break
            if brk > pos:
                rows[-1].append((pos, brk, span_index))
            rows.append([])
            pos = brk + 1
    widths = [sum(fm.horizontalAdvance(text[b:e]) for b, e, _ in row) for row in rows]
    width = max(widths)
    spacing = fm.lineSpacing()
    runs, row_info, span_widths = [], [], {}
    before = 0.0
    for r, (row, row_width) in enumerate(zip(rows, widths)):
        left = 0.0 if align == 'left' else width - row_width if align == 'right' else (width - row_width) / 2
        y = r * spacing
        row_info.append(Row(left, y, row_width, before))
        before += row_width
        x = left
        for begin, end, span_index in row:
            fragment = text[begin:end]
            advance = fm.horizontalAdvance(fragment)
            path = QPainterPath()
            path.addText(QPointF(x, y), font, fragment)
            span_before = span_widths.get(span_index, 0.0)
            runs.append(Run(x, advance, span_index, path, r, span_before))
            if span_index >= 0:
                span_widths[span_index] = span_before + advance
            x += advance
    return Geometry(width, fm.ascent(), fm.descent() + (len(rows) - 1) * spacing, tuple(runs), tuple(row_info),
                    span_widths, fm.descent())


def clamp(value, low=0.0, high=1.0):
    return min(high, max(low, value))


def visibility(cue, t, style):
    fades = style.mode == 'fade' or (style.mode == 'advanced' and style.fade)
    tail = style.fade_out if fades and style.crossfade else 0
    if not cue.start <= t < cue.end + tail:
        return 0.0
    if not fades:
        return 1.0
    inside = (t - cue.start) / style.fade_in if style.fade_in > 0 else 1
    end = cue.end + tail
    outside = (end - t) / style.fade_out if style.fade_out > 0 else 1
    return clamp(min(inside, outside))


def line_sides(position):
    """Horizontal anchor of the main and the secondary line."""
    crossed = {'left_right_split': ('left', 'right'), 'right_left_split': ('right', 'left')}
    if position in crossed:
        return crossed[position]
    side = 'left' if position.startswith('left') else 'right' if position.startswith('right') else 'center'
    return side, side


def line_positions(style, widths, ascents, descents):
    """Aligned anchors depend on layout and font metrics, never on animated bounds."""
    x0, y0, x1, y1 = text_area(style)
    position = style.position
    xs = []
    for side, width in zip(line_sides(position), widths):
        xs.append(x0 if side == 'left' else x1 - width if side == 'right' else x0 + (x1 - x0 - width) / 2)
    if len(widths) == 1:
        if position.endswith('top'):
            ys = [y0 + ascents[0]]
        elif position.endswith('bottom'):
            ys = [y1 - descents[0]]
        else:
            ys = [(y0 + y1 + ascents[0] - descents[0]) / 2]
    elif position.endswith('split'):
        ys = [y0 + ascents[0], y1 - descents[1]]
    else:
        total = sum(a + d for a, d in zip(ascents, descents)) + style.gap
        top = y0 + (y1 - y0 - total) / 2
        ys = [top + ascents[0], top + ascents[0] + descents[0] + style.gap + ascents[1]]
    return list(zip(xs, ys))


class Renderer:
    def __init__(self):
        self.image_path = None
        self.background_image = QImage()

    def draw(self, p: QPainter, project: Project, t: float, video=None, transparent=False):
        """Compose one frame. transparent=True draws only the lyrics (no background at all)."""
        s = project.style
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if not transparent:
            self.draw_background(p, project, video)
        for cue in project.cues:
            opacity = visibility(cue, t, s)
            if opacity:
                self.draw_cue(p, project, cue, t, opacity)

    def draw_background(self, p, project, video=None):
        s = project.style
        rect = QRectF(0, 0, s.width, s.height)
        p.fillRect(rect, QColor(s.background_color))
        if s.background == 'image':
            if self.image_path != project.image:
                self.image_path = project.image
                self.background_image = QImage(project.image) if project.image else QImage()
            self.draw_fit(p, rect, self.background_image, s.background_fit)
        elif s.background == 'video' and video is not None and not video.isNull():
            self.draw_fit(p, rect, video, s.background_fit)
        else:
            gradient = QLinearGradient(0, 0, s.width, s.height)
            gradient.setColorAt(0, QColor(s.background_color))
            gradient.setColorAt(0.65, QColor('#192d49'))
            gradient.setColorAt(1, QColor('#342b49'))
            p.fillRect(rect, gradient)

    @staticmethod
    def draw_fit(p, rect, img, mode='fit'):
        """fit: whole picture, centred, bars of the base colour; fill: keeps the aspect ratio and
        crops the centre to cover the canvas; stretch: covers the canvas, distorting."""
        if img.isNull():
            return
        if mode == 'stretch':
            p.drawImage(rect, img)
        elif mode == 'fill':
            scale = max(rect.width() / img.width(), rect.height() / img.height())
            w, h = rect.width() / scale, rect.height() / scale
            p.drawImage(rect, img, QRectF((img.width() - w) / 2, (img.height() - h) / 2, w, h))
        else:
            size = img.size().scaled(rect.size().toSize(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRectF((rect.width() - size.width()) / 2, (rect.height() - size.height()) / 2,
                            size.width(), size.height())
            p.drawImage(target, img)

    def cue_geometry(self, project, cue):
        s = project.style
        tracks = [s.primary]
        if s.layout == 'two':
            tracks.append('translation' if s.primary == 'original' else 'original')
        result = []
        for i, (track, side) in enumerate(zip(tracks, line_sides(s.position))):
            spans = cue.spans(track)
            g = geometry(getattr(cue, track), s.font, s.size if i == 0 else s.secondary_size,
                         tuple((span.begin, span.end) for span in spans), side)
            result.append((track, spans, g))
        positions = line_positions(s, [a[2][0] for a in result], [a[2][1] for a in result],
                                   [a[2][2] for a in result])
        return result, positions

    def overflow(self, project, cue):
        """True when a line is wider than the text area or the lines do not fit in its height."""
        s = project.style
        result, _positions = self.cue_geometry(project, cue)
        x0, y0, x1, y1 = text_area(s)
        height = sum(g[1] + g[2] for _, _, g in result)
        if len(result) == 2 and s.position == 'center':
            height += s.gap
        return any(g[0] > x1 - x0 + .5 for _, _, g in result) or height > y1 - y0 + .5

    def draw_cue(self, p, project, cue, t, opacity):
        s = project.style
        result, positions = self.cue_geometry(project, cue)
        elapsed = t - cue.start
        paint_end = cue.duration if cue.paint_end is None else cue.paint_end
        progress = (animation_progress(cue, elapsed) if cue.keyframe_scope in ('all', 'paint') else
                    clamp((elapsed - cue.paint_start) / max(0.001, paint_end - cue.paint_start)))
        emphasis_time = animation_clock(cue, elapsed) if cue.keyframe_scope in ('all', 'emphasis') else elapsed
        repaint = s.mode == 'repaint' or (s.mode == 'advanced' and s.repaint)
        for (_, spans, g), (x, y) in zip(result, positions):
            ascent, line_descent = g.ascent, g.line_descent
            swept = sum(row.width for row in g.rows) * progress  # Plain repaint: row after row.
            p.save()
            p.translate(x, y)
            p.setOpacity(opacity)
            for run in g.runs:
                run_x, run_width, span_index, path = run.x, run.advance, run.span_index, run.path
                row = g.rows[run.row]
                span = spans[span_index] if span_index >= 0 else None
                active = bool(s.mode == 'advanced' and span and span.enabled and span.start <= emphasis_time < span.finish)
                fill = QColor(s.fill)
                p.save()
                if active:
                    phase = clamp((emphasis_time - span.start) / max(0.001, span.finish - span.start))
                    envelope = math.sin(math.pi * phase) ** 0.7
                    lift = span.lift if span.lift is not None else s.lift
                    scale_to = span.scale if span.scale is not None else s.scale
                    scale = 1 + (scale_to - 1) * envelope
                    center = run_x + run_width / 2
                    p.translate(center, row.y - lift * envelope)  # Scale around this row's baseline.
                    p.scale(scale, scale)
                    p.translate(-center, -row.y)
                    fill = QColor(span.color or s.effect_color)
                pen = QPen(QColor(s.outline), s.outline_width,
                           Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                # Paint fills first; stroke last so repaint never covers its inner edge.
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fill)
                p.drawPath(path)
                if repaint and not active:
                    if s.mode == 'advanced' and span and span.enabled:
                        # Repaint follows the configured clock independently of emphasis. A mark split
                        # by a line break sweeps its first part, then the rest.
                        paint_time = animation_clock(cue, elapsed) if cue.keyframe_scope in ('all', 'paint') else elapsed
                        local = clamp((paint_time - span.start) / max(0.001, span.finish - span.start))
                        boundary = run_x + local * g.span_widths[span_index] - run.span_before
                    else:
                        boundary = row.x + swept - row.before
                    # Clip the entire fill path, not the outline; completed runs include overhang.
                    clip_right = boundary if boundary < run_x + run_width else run_x + run_width + 20
                    p.save()
                    p.setClipRect(QRectF(run_x - 20, row.y - ascent - 30,
                                        max(0, clip_right - run_x + 20), ascent + line_descent + 60))
                    if boundary <= run_x:
                        p.setClipRect(QRectF(0, 0, 0, 0))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(s.painted))
                    p.drawPath(path)
                    p.restore()
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
                p.restore()
            p.restore()

    def frame(self, project, t, video=None, transparent=False):
        """RGBA8888 frame for FFmpeg. With transparent=True the alpha channel is straight
        (not premultiplied), as FFmpeg's rgba input expects."""
        if transparent:
            # Paint premultiplied (exact edges, fast), then un-premultiply for FFmpeg.
            image = QImage(project.style.width, project.style.height, QImage.Format.Format_RGBA8888_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            p = QPainter(image)
            self.draw(p, project, t, None, transparent=True)
            p.end()
            return image.convertToFormat(QImage.Format.Format_RGBA8888)
        image = QImage(project.style.width, project.style.height, QImage.Format.Format_RGBA8888)
        image.fill(QColor('black'))
        p = QPainter(image)
        self.draw(p, project, t, video)
        p.end()
        return image
