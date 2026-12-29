"""One fixed-layout painter for preview and exported frames."""
from __future__ import annotations

import math
from dataclasses import replace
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

from .model import (
    EFFECT_KEYS,
    PALETTE_KEYS,
    VIDEO_FADE,
    Project,
    animation_clock,
    animation_progress,
    overlay_state,
    text_area,
)


class Run(NamedTuple):
    x: float            # Left edge inside the track block (row alignment included).
    advance: float
    span_index: int     # -1 when the text is not inside a syllable mark.
    path: QPainterPath  # Already placed at (x, row baseline).
    row: int
    span_before: float  # Width of the same mark on earlier rows (a mark may cross a line break).
    begin: int = 0      # Text indices of the run.
    end: int = 0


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
def geometry(text, family, pixels, marked_ranges, align='left', cuts=()):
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
    if cuts:  # Extra boundaries (colour marks) that must not share a run with their neighbours.
        split = []
        for begin, end, span_index in parts:
            points = [begin, *sorted(c for c in set(cuts) if begin < c < end), end]
            split.extend((a, b, span_index) for a, b in zip(points, points[1:]))
        parts = split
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
            runs.append(Run(x, advance, span_index, path, r, span_before, begin, end))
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


def shown_tracks(style):
    """Tracks on screen, main first."""
    if style.layout != 'two':
        return [style.primary]
    return [style.primary, 'translation' if style.primary == 'original' else 'original']


def track_style(style, track):
    """Style with the track's own effects when Effects apply per track."""
    if style.effects_scope != 'track':
        return style
    overrides = {k: v for k, v in (style.track_effects.get(track) or {}).items() if k in EFFECT_KEYS}
    return replace(style, **overrides) if overrides else style


def palette_colors(project, uid, style):
    """Colours of a palette, or of the style for '' (or a palette that no longer exists)."""
    for palette in project.palettes:
        if palette.uid == uid:
            return {key: getattr(palette, key) for key in PALETTE_KEYS}
    return {key: getattr(style, key) for key in PALETTE_KEYS}


def mix_colors(a, b, k):
    """Blend two colour sets; k = 0 → a, 1 → b."""
    if k >= 1:
        return dict(b)
    if k <= 0:
        return dict(a)
    result = {}
    for key in PALETTE_KEYS:
        if key == 'outline_width':
            result[key] = a[key] + (b[key] - a[key]) * k
        else:
            ca, cb = QColor(a[key]), QColor(b[key])
            result[key] = QColor(round(ca.red() + (cb.red() - ca.red()) * k),
                                 round(ca.green() + (cb.green() - ca.green()) * k),
                                 round(ca.blue() + (cb.blue() - ca.blue()) * k)).name()
    return result


def phrase_bases(project):
    """Palette each phrase starts with: its own block; otherwise the one carried by the last
    «from here on» colour mark of an earlier phrase (until a phrase with its own block); else ''."""
    bases, carried = {}, ''
    for cue in project.cues:
        if cue.palette:
            carried = ''
        bases[cue.uid] = cue.palette or carried
        carrying = [m for m in cue.color_marks if m.carry]
        if carrying:  # The mark that comes last in reading order.
            last = max(carrying, key=lambda m: m.end / max(1, len(getattr(cue, m.track))))
            carried = last.palette
    return bases


def cue_colors(project, cue, elapsed, style, base=None):
    """Colours of a whole line at `elapsed`: its base palette (block or carried), then each colour
    range reached so far. A range holds its palette until the phrase ends, unless it releases
    (then it blends back out at its end)."""
    colors = palette_colors(project, cue.palette if base is None else base, style)
    for stretch in sorted(cue.color_ranges, key=lambda c: c.start):
        if elapsed < stretch.start:
            break
        if stretch.release and elapsed >= stretch.end:
            continue
        k = 1.0 if stretch.fade <= 0 else clamp((elapsed - stretch.start) / stretch.fade)
        if stretch.release and stretch.fade > 0:
            k = min(k, clamp((stretch.end - elapsed) / stretch.fade))
        colors = mix_colors(colors, palette_colors(project, stretch.palette, style), k)
    return colors


def mark_palette(marks, run):
    """Palette uid for a run from the track's colour marks, or None when no mark applies:
    inside a mark → its palette; after a «from here on» mark → that palette."""
    for mark in marks:
        if mark.begin <= run.begin and run.end <= mark.end:
            return mark.palette
    after = [m for m in marks if m.carry and m.end <= run.begin]
    return max(after, key=lambda m: m.end).palette if after else None


def sub_mode(style, line, track):
    """Side of a sub-line part: centred lines always go outside (original above, translation
    below); otherwise the sub-line's own setting or the general one."""
    if style.position == 'center':
        return 'above' if track == 'original' else 'below'
    return line.position or style.sub_position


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


def overlay_alpha(overlay, t):
    """Opacity of an extra text at t: 0 outside its time, fading in and out at its edges."""
    if not overlay.start <= t < overlay.end:
        return 0.0
    alpha = 1.0
    if overlay.fade_in > 0:
        alpha = min(alpha, (t - overlay.start) / overlay.fade_in)
    if overlay.fade_out > 0:
        alpha = min(alpha, (overlay.end - t) / overlay.fade_out)
    return clamp(alpha)


def video_fade(project, t):
    """Black over a separate background video once it has ended: 0 (none) to 1 (fully black)."""
    end = project.video_length
    if not project.video or end <= 0 or t <= end:
        return 0.0
    return min(1.0, (t - end) / VIDEO_FADE)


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
            self.draw_background(p, project, video, t)
        self.draw_overlays(p, project, t)
        tracks = shown_tracks(s)
        self.bases = phrase_bases(project)
        for cue in project.cues:
            if any(visibility(cue, t, track_style(s, track)) for track in tracks):
                self.draw_cue(p, project, cue, t)
        self.draw_subs(p, project, t)

    def draw_background(self, p, project, video=None, t=0.0):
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
            fade = video_fade(project, t)
            if fade > 0:
                p.fillRect(rect, QColor(0, 0, 0, round(255 * fade)))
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
        """Layout of a phrase's tracks. Colour marks cut the runs at their edges. With sub-lines
        set to always go below (or above), a line without room on that side moves to make it."""
        s = project.style
        tracks = shown_tracks(s)
        result = []
        for i, (track, side) in enumerate(zip(tracks, line_sides(s.position))):
            spans = cue.spans(track)
            cuts = tuple(sorted({edge for m in cue.color_marks if m.track == track for edge in (m.begin, m.end)}))
            g = geometry(getattr(cue, track), s.font, s.size if i == 0 else s.secondary_size,
                         tuple((span.begin, span.end) for span in spans), side, cuts)
            result.append((track, spans, g))
        positions = line_positions(s, [a[2][0] for a in result], [a[2][1] for a in result],
                                   [a[2][2] for a in result])
        if cue.subs:
            x0, y0, x1, y1 = text_area(s)
            for i, (track, _, g) in enumerate(result):
                below = above = 0.0
                for line in cue.subs:
                    mode = sub_mode(s, line, track)
                    row = self.sub_row(s, line, track, i)
                    if row is None or mode == 'auto':
                        continue
                    need = row[0].ascent + row[0].descent + row[1]
                    if mode == 'below':
                        below = max(below, need)
                    else:
                        above = max(above, need)
                x, y = positions[i]
                if below and y + g.descent + below > y1:
                    y = y1 - below - g.descent
                if above and y - g.ascent - above < y0:
                    y = y0 + above + g.ascent
                positions[i] = (x, y)
        return result, positions

    @staticmethod
    def sub_row(style, line, track, index):
        """(geometry, gap) of one part of a sub-line, or None when that part has no text or the
        sub-line goes only with the other line."""
        raw = getattr(line, track)
        text = raw.strip()
        if not text or line.tracks not in ('both', track):
            return None
        shift = -(len(raw) - len(raw.lstrip()))  # Syllable marks count from the untrimmed text.
        if style.sub_parentheses and not (text.startswith('(') and text.endswith(')')):
            text = f'({text})'
            shift += 1
        marked = tuple((max(0, span.begin + shift), min(len(text), span.end + shift)) for span in line.spans(track))
        marked = tuple(m for m in marked if m[0] < m[1])
        size = style.sub_size if index == 0 else max(8, round(style.sub_size * style.secondary_size / max(1, style.size)))
        side = line_sides(style.position)[index]
        font = line.font or style.sub_font or style.font
        return geometry(text, font, size, marked, side), max(3.0, size * .25)

    def overflow(self, project, cue):
        """True when a line is wider than the text area or the lines do not fit in its height."""
        s = project.style
        result, _positions = self.cue_geometry(project, cue)
        x0, y0, x1, y1 = text_area(s)
        height = sum(g[1] + g[2] for _, _, g in result)
        if len(result) == 2 and s.position == 'center':
            height += s.gap
        return any(g[0] > x1 - x0 + .5 for _, _, g in result) or height > y1 - y0 + .5

    def draw_cue(self, p, project, cue, t, opacity=None):
        """Each track uses its own effective style: its effects (global or per track), then the
        colours of the phrase's block and any mid-phrase palette change. opacity forces one value."""
        s = project.style
        result, positions = self.cue_geometry(project, cue)
        elapsed = t - cue.start
        paint_end = cue.duration if cue.paint_end is None else cue.paint_end
        progress = (animation_progress(cue, elapsed) if cue.keyframe_scope in ('all', 'paint') else
                    clamp((elapsed - cue.paint_start) / max(0.001, paint_end - cue.paint_start)))
        emphasis_time = animation_clock(cue, elapsed) if cue.keyframe_scope in ('all', 'emphasis') else elapsed
        base = self.base_palette(project, cue)
        for (track, spans, g), (x, y) in zip(result, positions):
            ts = track_style(s, track)
            alpha = visibility(cue, t, ts) if opacity is None else opacity
            if not alpha:
                continue
            line_style = replace(ts, **cue_colors(project, cue, elapsed, ts, base))
            marks = [m for m in cue.color_marks if m.track == track]
            run_styles = None
            if marks:
                cache = {}
                run_styles = []
                for run in g.runs:
                    uid = mark_palette(marks, run)
                    if uid is not None and uid not in cache:
                        cache[uid] = replace(ts, **palette_colors(project, uid, ts))
                    run_styles.append(cache.get(uid) if uid is not None else None)
            self.draw_line(p, g, spans, x, y, line_style, alpha, progress, emphasis_time, cue, elapsed, run_styles)

    def base_palette(self, project, cue):
        bases = getattr(self, 'bases', None)
        if not bases or cue.uid not in bases:
            bases = self.bases = phrase_bases(project)
        return bases[cue.uid]

    def draw_line(self, p, g, spans, x, y, s, opacity, progress, emphasis_time, cue, elapsed, run_styles=None):
        """One track (all its rows) at (x, y) with the effective style s; run_styles may give a
        run its own colours (colour marks)."""
        line_style = s
        repaint = s.mode == 'repaint' or (s.mode == 'advanced' and s.repaint)
        ascent, line_descent = g.ascent, g.line_descent
        swept = sum(row.width for row in g.rows) * progress  # Plain repaint: row after row.
        p.save()
        p.translate(x, y)
        p.setOpacity(opacity)
        for number, run in enumerate(g.runs):
            s = (run_styles[number] if run_styles else None) or line_style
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

    def sub_layout(self, project, cue, line, with_track=False):
        """Rows of a sub-line: (geometry, (x, baseline)) per shown track, each part next to its
        own line. below / above: always that side (the phrase layout already made room);
        auto: below, or above when below would leave the text area or cover another line."""
        s = project.style
        result, positions = self.cue_geometry(project, cue)
        boxes = [(y - g.ascent, y + g.descent) for (_, _, g), (_, y) in zip(result, positions)]
        x0, y0, x1, y1 = text_area(s)
        placed, taken = [], []
        for i, ((track, _, main), (_, y)) in enumerate(zip(result, positions)):
            row = self.sub_row(s, line, track, i)
            if row is None:
                continue
            g, gap = row
            height = g.ascent + g.descent
            below, above = y + main.descent + gap, y - main.ascent - gap - height
            mode = sub_mode(s, line, track)
            if mode == 'below':
                top = below
            elif mode == 'above':
                top = above
            else:
                others = [box for j, box in enumerate(boxes) if j != i] + taken
                top = next((c for c in (below, above) if y0 - .5 <= c and c + height <= y1 + .5
                            and all(c + height <= a or c >= b for a, b in others)), below)
            taken.append((top, top + height))
            side = line_sides(s.position)[i]
            x = x0 if side == 'left' else x1 - g.width if side == 'right' else x0 + (x1 - x0 - g.width) / 2
            placed.append((g, (x, top + g.ascent), track) if with_track else (g, (x, top + g.ascent)))
        return placed

    def draw_subs(self, p, project, t):
        """Backing vocals: own timing; each part painted like the line it goes with (its effect
        mode, syllable marks included); colours of their palette, or of their phrase at that
        moment (including its mid-phrase changes)."""
        s = project.style
        base = track_style(s, s.primary)
        for cue in project.cues:
            for line in cue.subs:
                alpha = visibility(line, t, base)
                if not alpha:
                    continue
                elapsed = t - line.start
                progress = clamp(elapsed / max(0.001, line.duration))
                for g, (x, y), track in self.sub_layout(project, cue, line, with_track=True):
                    ts = track_style(s, track)
                    colors = (palette_colors(project, line.palette, ts) if line.palette else
                              cue_colors(project, cue, t - cue.start, ts, self.base_palette(project, cue)))
                    # Smaller text: the outline shrinks in proportion so the letters stay readable.
                    colors['outline_width'] *= min(1.0, s.sub_size / max(1, s.size))
                    self.draw_line(p, g, line.spans(track), x, y, replace(ts, **colors), alpha, progress,
                                   elapsed, line, elapsed)

    # --- Extra texts (Texts tab) ---------------------------------------------------------
    @staticmethod
    def overlay_geometry(project, overlay, size=None):
        """Layout of an extra text with its centre at (0, 0): (geometry, box)."""
        text = overlay.text if overlay.text.strip() else ' '
        g = geometry(text, overlay.font or project.style.font, size or overlay.size, (), overlay.align)
        top = -(g.ascent + g.descent) / 2
        return g, QRectF(-g.width / 2, top, g.width, g.ascent + g.descent)

    def draw_overlays(self, p, project, t):
        """Extra texts over the video, by layer (higher on top), with their fades."""
        s = project.style
        for overlay in sorted(project.overlays, key=lambda o: o.layer):
            alpha = overlay_alpha(overlay, t)
            if not alpha or not overlay.text.strip():
                continue
            x, y, size, rotation = overlay_state(overlay, t)
            g, box = self.overlay_geometry(project, overlay, size)
            p.save()
            p.translate(x * s.width, y * s.height)
            p.rotate(rotation)
            p.translate(box.left(), box.top() + g.ascent)
            p.setOpacity(alpha)
            pen = (QPen(QColor(overlay.outline), overlay.outline_width, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin) if overlay.outline_width > 0 else None)
            for run in g.runs:
                if pen is not None:  # Outline under the fill, so thin letters keep their shape.
                    p.strokePath(run.path, pen)
                p.fillPath(run.path, QColor(overlay.color))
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
