"""Project model, validation, timing proposals and atomic persistence. No GUI dependency."""
from __future__ import annotations

import json
import math
import os
import re
import tempfile
import uuid
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .i18n import tr

EXPORT_FORMATS = ('mp4', 'source', 'prores_alpha')
# Background image/video scaling: whole picture with bars, crop to fill the canvas, or stretch.
BACKGROUND_FITS = ('fit', 'fill', 'stretch')
VIDEO_FADE = 1.0  # Seconds a separate background video takes to fade to black after it ends.
LENGTH_TOLERANCE = .5  # Seconds of difference between audio and video treated as the same length.
SIDES = ('margin_left', 'margin_top', 'margin_right', 'margin_bottom')
TRACKS = ('original', 'translation')
MODES = ('repaint', 'fade', 'advanced')
# Animation settings that «Por pista» can set separately for the original and the translation.
EFFECT_KEYS = ('mode', 'repaint', 'fade', 'crossfade', 'fade_in', 'fade_out', 'effect_color', 'lift', 'scale')
# Colours a palette (block) replaces; anything else keeps following Design and Effects.
PALETTE_KEYS = ('fill', 'painted', 'outline', 'outline_width', 'effect_color')
# auto: below or above, whichever fits without covering a line; below / above: always that side,
# moving the line in phrases that have sub-lines when there is no room.
SUB_POSITIONS = ('auto', 'below', 'above')
COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
MIN_TEXT_AREA = 32  # Pixels the text area keeps in each direction, whatever the margins.
VERSION = '1.7.0-beta'
FORMAT = 'lyric-candle'
SCHEMA = 2


def time_text(value: float) -> str:
    ms = max(0, round(value * 1000))
    minutes, rest = divmod(ms, 60000)
    seconds, milli = divmod(rest, 1000)
    return f'{minutes:02}:{seconds:02}.{milli:03}'


def parse_time(value: str) -> float:
    parts = value.strip().replace(',', '.').split(':')
    if len(parts) > 3:
        raise ValueError(tr('Tiempo inválido; usa segundos o mm:ss.mmm.'))
    result = 0.0
    for part in parts:
        result = result * 60 + float(part)
    if not math.isfinite(result) or result < 0:
        raise ValueError(tr('El tiempo debe ser finito y mayor o igual que cero.'))
    return result


@dataclass
class Span:
    begin: int = 0
    end: int = 1
    start: float = 0.0  # Relative to cue.start, in seconds.
    finish: float = 0.4
    enabled: bool = True
    color: str = ''  # Empty means global default.
    lift: float | None = None
    scale: float | None = None


@dataclass
class Keyframe:
    time: float = 0.0  # Relative seconds within the cue.
    progress: float = 0.0  # Fraction, 0..1; equal values create a hold.


@dataclass
class Palette:
    """Named colour set for a block of phrases (verse, chorus...)."""
    uid: str = field(default_factory=lambda: uuid.uuid4().hex)
    name: str = 'Bloque'
    fill: str = '#f1f4ff'
    painted: str = '#63b8ff'
    outline: str = '#17243f'
    outline_width: float = 2.5
    effect_color: str = '#ffe49c'


@dataclass
class ColorRange:
    """Stretch of a phrase in another palette; outside every range the phrase keeps its block."""
    start: float = 0.0  # Relative seconds within the cue, like keyframes.
    end: float = 1.0
    palette: str = ''  # Palette uid; '' = the project colours (Design).
    fade: float = 0.0  # Seconds blending in (and back out when it releases); 0 = hard cut.
    release: bool = False  # False: the colour holds until the phrase ends; True: back at the range end.


@dataclass
class ColorMark:
    """Part of a track's text in another palette (selected like a syllable)."""
    track: str = 'original'
    begin: int = 0
    end: int = 1
    palette: str = ''  # Palette uid; '' = the project colours (Design).
    carry: bool = False  # True: the rest of the track and the following phrases keep this palette
    # until a phrase with its own block or another carrying mark.


@dataclass
class SubLine:
    """Backing vocal shown with its phrase but on its own timing (absolute seconds)."""
    uid: str = field(default_factory=lambda: uuid.uuid4().hex)
    start: float = 0.0
    end: float = 2.0
    original: str = ''
    translation: str = ''
    palette: str = ''  # '' = the colours of its phrase at that moment.
    position: str = ''  # auto / below / above; '' = the general setting.
    tracks: str = 'both'  # Lines it goes with: both, or only original / translation.
    font: str = ''  # '' = the sub-line font of Design (or the lyrics font).
    original_spans: list[Span] = field(default_factory=list)  # Syllables, times relative to start.
    translation_spans: list[Span] = field(default_factory=list)
    # A sub-line has no repaint interval or keyframes of its own: with these it goes through
    # the same syllable tools and drawing as a phrase.
    paint_start = 0.0
    paint_end = None
    keyframes = ()
    use_keyframes = False
    keyframe_scope = 'all'

    @property
    def duration(self):
        return self.end - self.start

    def spans(self, track):
        return self.original_spans if track == 'original' else self.translation_spans


OVERLAY_ALIGNS = ('left', 'center', 'right')
OVERLAY_MOTION = ('x', 'y', 'size', 'rotation')  # What the tracking points of a text animate.
KEY_SNAP = .04  # Seconds: editing this close to a point changes it instead of adding one.


@dataclass
class OverlayKey:
    """A tracking point of an extra text: where it is at a moment (seconds from its start)."""
    t: float = 0.0
    x: float = .5
    y: float = .5
    size: int = 48
    rotation: float = 0.0


@dataclass
class Overlay:
    """Extra text over the video (a sign, a caption) with its own timing, independent of the
    lyrics. Higher layers are drawn on top."""
    uid: str = field(default_factory=lambda: uuid.uuid4().hex)
    start: float = 0.0
    end: float = 3.0
    text: str = ''
    layer: int = 0
    x: float = .5  # Centre, as a fraction of the canvas width / height.
    y: float = .5
    size: int = 48  # Pixels on the canvas.
    rotation: float = 0.0  # Degrees, clockwise.
    color: str = '#FFFFFF'
    outline: str = '#000000'
    outline_width: float = 0.0
    font: str = ''  # '' = the lyrics font.
    align: str = 'center'
    fade_in: float = .3
    fade_out: float = .3
    keys: list[OverlayKey] = field(default_factory=list)  # Tracking points; empty: it stays put.

    @property
    def duration(self):
        return self.end - self.start


@dataclass
class Cue:
    uid: str = field(default_factory=lambda: uuid.uuid4().hex)
    start: float = 0.0
    end: float = 3.0
    original: str = ''
    translation: str = ''
    paint_start: float = 0.0  # Relative to start.
    paint_end: float | None = None
    original_spans: list[Span] = field(default_factory=list)
    translation_spans: list[Span] = field(default_factory=list)
    keyframes: list[Keyframe] = field(default_factory=list)
    use_keyframes: bool = True
    keyframe_scope: str = 'all'  # all / paint / emphasis; fades keep real time.
    # False while start/end are only a placeholder (imported lyrics, a new phrase). Marking or
    # editing either boundary confirms them. Provisional phrases never drive linked navigation.
    timed: bool = True
    palette: str = ''  # Palette uid of its block; '' = the project colours.
    color_ranges: list[ColorRange] = field(default_factory=list)
    color_marks: list[ColorMark] = field(default_factory=list)
    subs: list[SubLine] = field(default_factory=list)

    @property
    def duration(self):
        return self.end - self.start

    def spans(self, track):
        return self.original_spans if track == 'original' else self.translation_spans


@dataclass
class Style:
    width: int = 1280
    height: int = 720
    fps: float = 30  # Presets 24/25/30/60, or the base video's rate (e.g. 23.976).
    layout: str = 'two'  # one / two
    position: str = 'left_split'
    primary: str = 'original'
    font: str = 'Segoe UI'
    size: int = 46
    secondary_size: int = 34
    margin: int = 48  # Every side unless a side below overrides it.
    # Text area: per-side margins in canvas pixels (None follows `margin`). Lets the lyrics
    # sit inside the picture of a 4:3 or letterboxed video instead of the whole canvas.
    margin_left: int | None = None
    margin_top: int | None = None
    margin_right: int | None = None
    margin_bottom: int | None = None
    gap: int = 20
    fill: str = '#f1f4ff'
    painted: str = '#63b8ff'
    outline: str = '#17243f'
    outline_width: float = 2.5
    mode: str = 'advanced'  # repaint / fade / advanced
    repaint: bool = True
    fade: bool = True
    crossfade: bool = True
    fade_in: float = 0.16
    fade_out: float = 0.28
    effect_color: str = '#ffe49c'
    lift: float = 15.0
    scale: float = 1.22
    # global: the settings above for both tracks; track: track_effects[track] overrides EFFECT_KEYS.
    effects_scope: str = 'global'
    track_effects: dict = field(default_factory=dict)
    sub_position: str = 'auto'  # One of SUB_POSITIONS (centred stacked lines: always outside).
    sub_size: int = 26
    sub_parentheses: bool = True  # Wrap backing vocals in ( ) unless they already are.
    sub_font: str = ''  # '' = the same font as the lyrics.
    background: str = 'gradient'  # gradient / image / video
    background_color: str = '#101928'
    background_fit: str = 'fit'  # One of BACKGROUND_FITS.
    match_media: bool = False  # Canvas follows the base video's resolution and FPS.
    # mp4 (H.264/AAC) / source (container and codecs of the base video) /
    # prores_alpha (ProRes 4444 .mov with only the lyrics over a transparent background)
    export_format: str = 'mp4'


@dataclass
class Project:
    title: str = 'Mi video lyrics'
    duration: float = 12.0
    media: str = ''  # Audio (and, without `video`, also the background video).
    image: str = ''
    video: str = ''  # Background video loaded apart from the audio; empty: the media's own picture.
    video_length: float = 0.0  # Length of `video` in seconds; after it the picture fades to black.
    style: Style = field(default_factory=Style)
    cues: list[Cue] = field(default_factory=list)
    palettes: list[Palette] = field(default_factory=list)
    overlays: list[Overlay] = field(default_factory=list)  # Extra texts (Texts tab).
    playhead: float = 0.0  # Saved view position; does not affect export duration.
    text_drafts: dict[str, dict[str, str]] = field(default_factory=dict)

    def problems(self):
        """Readable issues in the interface language."""
        return [text for _code, text in self.problem_items()]

    def problem_items(self):
        """(code, text) pairs. Code compares by kind, never by translated text:
        duration, cue_range, after_end, paint, keyframes, spans, span_time, span_scale."""
        issues = []

        def add(code, text):
            issues.append((code, text))
        track_names = {'original': tr('original'), 'translation': tr('traducción')}
        if not math.isfinite(self.duration) or self.duration <= 0:
            add('duration', tr('La duración del proyecto debe ser positiva.'))
        for i, cue in enumerate(self.cues, 1):
            if not all(math.isfinite(v) for v in (cue.start, cue.end)) or cue.start < 0 or cue.end <= cue.start:
                add('cue_range', tr('Frase {0}: el final debe ser mayor que el inicio.').format(i))
                continue
            if cue.end > self.duration + 0.001:
                add('after_end', tr('Frase {0}: termina después del proyecto.').format(i))
            paint_end = cue.duration if cue.paint_end is None else cue.paint_end
            if not (0 <= cue.paint_start < paint_end <= cue.duration + 0.001):
                add('paint', tr('Frase {0}: revisa el intervalo de repintado.').format(i))
            if cue.keyframe_scope not in ('all', 'paint', 'emphasis'):
                add('keyframes', tr('Frase {0}: destino de keyframes inválido.').format(i))
            previous_time, previous_progress = cue.paint_start, 0.0
            for point in cue.keyframes:
                if (not math.isfinite(point.time) or not math.isfinite(point.progress)
                        or not previous_time < point.time < paint_end
                        or not previous_progress <= point.progress <= 1):
                    add('keyframes', tr('Frase {0}: keyframes fuera del intervalo, repetidos o con avance decreciente.').format(i))
                    break
                previous_time, previous_progress = point.time, point.progress
            for track in ('original', 'translation'):
                text = getattr(cue, track)
                prev = 0
                for span in sorted(cue.spans(track), key=lambda s: s.begin):
                    if not (prev <= span.begin < span.end <= len(text)):
                        add('spans', tr('Frase {0}: marcas superpuestas o fuera del texto ({1}).').format(i, track_names[track]))
                    if not (0 <= span.start < span.finish <= cue.duration + 0.001):
                        add('span_time', tr('Frase {0}: tiempo de sílaba fuera de la frase ({1}).').format(i, track_names[track]))
                    if span.scale is not None and not (0.5 <= span.scale <= 3):
                        add('span_scale', tr('Frase {0}: escala de sílaba inválida.').format(i))
                    prev = span.end
        return issues

def side_margins(style):
    """Raw (left, top, right, bottom) margins as set by the user."""
    return tuple(style.margin if getattr(style, key) is None else getattr(style, key) for key in SIDES)


def text_area(style):
    """(x0, y0, x1, y1) of the area the lyrics are laid out in, always inside the canvas.
    Margins that leave less than MIN_TEXT_AREA shrink proportionally (e.g. after a smaller resolution)."""
    left, top, right, bottom = side_margins(style)

    def fit(a, b, size):
        a, b = max(0, a), max(0, b)
        room = max(0, size - MIN_TEXT_AREA)
        if a + b > room:
            k = room / (a + b)
            a, b = a * k, b * k
        return a, b

    left, right = fit(left, right, style.width)
    top, bottom = fit(top, bottom, style.height)
    return left, top, style.width - right, style.height - bottom


def clamp_cue(cue: Cue):
    cue.end = max(cue.start + 0.05, cue.end)
    cue.paint_start = min(max(0, cue.paint_start), cue.duration - 0.01)
    if cue.paint_end is not None:
        cue.paint_end = min(cue.duration, max(cue.paint_start + 0.01, cue.paint_end))
    for track in ('original', 'translation'):
        for s in cue.spans(track):
            s.start = min(max(0, s.start), cue.duration - 0.01)
            s.finish = min(cue.duration, max(s.start + 0.01, s.finish))


def retime_cue(cue: Cue, previous_duration: float):
    """Keep relative vocal anchors proportional when changing the phrase interval."""
    ratio = cue.duration / max(0.001, previous_duration)
    cue.paint_start *= ratio
    if cue.paint_end is not None:
        cue.paint_end *= ratio
    for point in cue.keyframes:
        point.time *= ratio
    for stretch in cue.color_ranges:
        stretch.start *= ratio
        stretch.end *= ratio
        stretch.fade *= ratio
    for track in ('original', 'translation'):
        for span in cue.spans(track):
            span.start *= ratio
            span.finish *= ratio
    clamp_cue(cue)


def retime_sub(line: SubLine, previous_duration: float):
    """Syllable marks of a resized sub-line keep their place in proportion."""
    ratio = line.duration / max(0.001, previous_duration)
    for track in TRACKS:
        for span in line.spans(track):
            span.start = min(span.start * ratio, max(0.0, line.duration - .01))
            span.finish = min(line.duration, max(span.start + .01, span.finish * ratio))


def keyframe_points(cue: Cue):
    end = cue.duration if cue.paint_end is None else cue.paint_end
    return [(cue.paint_start, 0.0), *[(p.time, p.progress) for p in cue.keyframes], (end, 1.0)]


def animation_progress(cue: Cue, elapsed: float):
    end = cue.duration if cue.paint_end is None else cue.paint_end
    if not cue.use_keyframes or not cue.keyframes:
        return min(1.0, max(0.0, (elapsed-cue.paint_start)/max(.001, end-cue.paint_start)))
    points = keyframe_points(cue)
    if elapsed <= points[0][0]:
        return 0.0
    for (a, pa), (b, pb) in zip(points, points[1:]):
        if elapsed <= b:
            fraction = min(1.0, max(0.0, (elapsed-a)/max(1e-9, b-a)))
            return pa + (pb-pa)*fraction
    return 1.0


def animation_clock(cue: Cue, elapsed: float):
    """Virtual time drives emphasis; appearance/fade remain on the actual timeline."""
    end = cue.duration if cue.paint_end is None else cue.paint_end
    if not cue.use_keyframes or not cue.keyframes or elapsed < cue.paint_start or elapsed > end:
        return elapsed
    return cue.paint_start + animation_progress(cue, elapsed)*(end-cue.paint_start)


def animation_to_elapsed(cue: Cue, clock: float):
    """Earliest real instant at which a virtual anchor is reached, including holds."""
    end = cue.duration if cue.paint_end is None else cue.paint_end
    if not cue.use_keyframes or not cue.keyframes or not cue.paint_start <= clock <= end:
        return clock
    target = (clock-cue.paint_start)/max(.001, end-cue.paint_start)
    points = keyframe_points(cue)
    if target <= 0:
        return points[0][0]
    for (a, pa), (b, pb) in zip(points, points[1:]):
        if target <= pb:
            return a if pb == pa else a+(b-a)*(target-pa)/(pb-pa)
    return end


def retime_keyframes(cue: Cue, old_start: float, old_end: float):
    """Preserve the curve's proportions when moving the repaint window."""
    new_end = cue.duration if cue.paint_end is None else cue.paint_end
    for point in cue.keyframes:
        point.time = cue.paint_start+(point.time-old_start)*(new_end-cue.paint_start)/max(.001, old_end-old_start)


BREAK_MARK = '↵'  # How a line break looks in single-line fields (phrase table, | splitting).


def clean_lines(text: str) -> str:
    """Phrase text as stored. A line break (\\n) is kept: it splits the line in the video. Blank
    lines and ordinary spaces around breaks go; text without breaks is returned untouched
    (U+00A0 and every other character survive)."""
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    if '\n' not in text:
        return text
    return '\n'.join(line for line in (part.strip(' \t') for part in text.split('\n')) if line)


def show_breaks(text: str, spaced=True) -> str:
    """Single-line form of a phrase text: ↵ marks each line break."""
    return text.replace('\n', f' {BREAK_MARK} ' if spaced else BREAK_MARK)


def read_breaks(text: str) -> str:
    """Inverse of show_breaks for text typed in a single-line field."""
    return clean_lines(text.replace(BREAK_MARK, '\n'))


def add_span(cue: Cue, track: str, begin: int, end: int) -> Span:
    if not 0 <= begin < end <= len(getattr(cue, track)):
        raise ValueError(tr('Selecciona uno o más caracteres completos.'))
    if any(begin < s.end and end > s.begin for s in cue.spans(track)):
        raise ValueError(tr('La selección se cruza con una marca existente. Elimínala primero.'))
    span = Span(begin, end)
    span.start, span.finish = estimate_span(cue, track, begin, end)
    cue.spans(track).append(span)
    cue.spans(track).sort(key=lambda s: s.begin)
    return span


def split_spans(cue: Cue, track: str, marked: str):
    """Pipes mark boundaries; plain text must remain byte-for-byte equivalent."""
    if marked.replace('|', '') != getattr(cue, track):
        raise ValueError(tr('Al quitar |, el texto debe ser idéntico al de la frase. Conserva los espacios.'))
    result = []
    pos = 0
    for part in marked.split('|'):
        if part.strip():
            result.append(Span(pos, pos + len(part)))
        pos += len(part)
    cue.spans(track)[:] = result
    propose_spans(cue, track)


def estimate_span(cue: Cue, track: str, begin: int, end: int):
    """Text-position weighted estimate inside the repaint interval, so a new mark is
    emphasized when the repaint sweep reaches it. Does not analyze or align vocals."""
    text = getattr(cue, track)
    weights = [1.0 if c.isalnum() else 0.2 for c in text]
    total = sum(weights) or 1
    low = cue.paint_start
    high = cue.duration if cue.paint_end is None else cue.paint_end
    start = low + (high - low) * sum(weights[:begin]) / total
    finish = max(start + 0.005, low + (high - low) * sum(weights[:end]) / total)
    return start, min(finish, cue.duration)


def propose_spans(cue: Cue, track: str):
    """Text-position weighted estimate. Does not analyze or claim to align vocals."""
    for span in cue.spans(track):
        span.start, span.finish = estimate_span(cue, track, span.begin, span.end)


def snap_spans_to_audio(cue: Cue, track: str, peaks, audio_duration, radius=0.18):
    """Nudge existing anchors toward nearby amplitude attacks, never infer lyrics.

    Span times live on the animation clock. When keyframes drive emphasis, convert them
    to real time before comparing with the audio, and back afterwards."""
    if not peaks or audio_duration <= 0 or max(peaks) <= 0:
        return 0
    curve = cue.use_keyframes and cue.keyframes and cue.keyframe_scope in ('all', 'emphasis')
    to_real = (lambda v: animation_to_elapsed(cue, v)) if curve else (lambda v: v)
    to_clock = (lambda r: animation_clock(cue, r)) if curve else (lambda r: r)
    dt = audio_duration / len(peaks)
    changed = 0
    previous = -1.0  # Real time of the previous snapped anchor.
    for span in sorted(cue.spans(track), key=lambda s: s.begin):
        if not span.enabled:
            continue
        real_start = to_real(span.start)
        absolute = cue.start + real_start
        left = max(1, int((absolute - radius) / dt))
        right = min(len(peaks) - 1, int((absolute + radius) / dt))
        candidates = []
        for i in range(left, right + 1):
            rel = i * dt - cue.start
            if not max(0, previous + .005) <= rel < cue.duration - .01:
                continue
            attack = peaks[i] - sum(peaks[max(0, i-3):i]) / min(i, 3)
            if attack > 0:
                proximity = 1 - .6 * abs(i * dt - absolute) / radius
                candidates.append((attack * proximity, rel))
        if candidates:
            target_real = max(candidates)[1]
            target = to_clock(target_real)
            length = span.finish - span.start
            if abs(span.start - target) > .001:
                changed += 1
            span.start = min(target, cue.duration - .01)
            span.finish = min(cue.duration, span.start + length)
            real_start = target_real
        previous = real_start
    return changed


def to_dict(project: Project, base: Path | None = None):
    data = asdict(project)
    data.update(format=FORMAT, schema=SCHEMA, app_version=VERSION)
    if base:
        for name in ('media', 'image', 'video'):
            value = data[name]
            if value:
                # The absolute path lets a project file moved on its own find its media.
                data[name + '_absolute'] = str(Path(value).resolve())
                try:
                    data[name] = os.path.relpath(value, base)
                except ValueError:  # Different Windows drive.
                    pass
    return data


def locate_asset(stored: str, absolute: str, base: Path) -> str:
    """Relative to the project (both moved together), then the absolute path at save time
    (only the project moved), then a file with the same name next to the project."""
    candidates = [base / stored]
    if absolute:
        candidates.append(Path(absolute))
    candidates.append(base / Path(stored.replace('\\', '/')).name)
    for candidate in candidates:
        try:
            if candidate.is_file():
                return str(candidate.resolve())
        except OSError:
            continue
    return str(candidates[0].resolve())


class ProjectIssues(ValueError):
    """The file is a valid project, but its timings or marks need review."""
    def __init__(self, issues):
        super().__init__('\n'.join(issues[:12]))
        self.issues = issues


POSITIONS = {'one': ('left_top', 'left_bottom', 'right_top', 'right_bottom', 'center'),
             # *_split: main line at the top of the text area, secondary at the bottom.
             # left_right_split / right_left_split: crossed sides (main / secondary); center: stacked.
             'two': ('left_split', 'right_split', 'left_right_split', 'right_left_split', 'center_split', 'center')}


def _filtered(cls, data):
    allowed = {f.name for f in fields(cls)}
    return {k: v for k, v in data.items() if k in allowed}


def _dicts(value):
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _number(value, lo, hi):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and lo <= value <= hi


def valid_effect(key, value):
    """Whether a per-track effect value is usable (hand-edited files fall back to Effects)."""
    if key == 'mode':
        return value in MODES
    if key in ('repaint', 'fade', 'crossfade'):
        return isinstance(value, bool)
    if key == 'effect_color':
        return isinstance(value, str) and bool(COLOR_RE.match(value))
    limits = {'fade_in': (0, 3), 'fade_out': (0, 3), 'lift': (-100, 160), 'scale': (.5, 3)}
    return _number(value, *limits[key])


def _clean_spans(text, spans, duration):
    """Syllable marks of a sub-line that fit its text and time; hand-edited leftovers are dropped."""
    kept, previous = [], 0
    for span in sorted((x for x in spans if isinstance(x.begin, int) and isinstance(x.end, int)
                        and not isinstance(x.begin, bool) and not isinstance(x.end, bool)), key=lambda x: x.begin):
        if not (previous <= span.begin < span.end <= len(text)) or not (_number(span.start, 0, 36000)
                                                                       and _number(span.finish, 0, 36000)):
            continue
        span.start = min(span.start, max(0.0, duration - .01))
        span.finish = min(duration, max(span.start + .01, span.finish))
        span.enabled = bool(span.enabled)
        span.color = span.color if isinstance(span.color, str) and COLOR_RE.match(span.color) else ''
        span.lift = span.lift if _number(span.lift, -100, 160) else None
        span.scale = span.scale if _number(span.scale, .5, 3) else None
        kept.append(span)
        previous = span.end
    return kept


def _valid_overlay(o):
    """Keep an extra text when its timing is usable; fix out-of-range settings to defaults."""
    if not (isinstance(o.uid, str) and isinstance(o.text, str) and _number(o.start, 0, 360000)
            and _number(o.end, 0, 360000) and o.end > o.start):
        return False
    defaults = Overlay()
    checks = {'layer': lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 20,
              'x': lambda v: _number(v, -.5, 1.5), 'y': lambda v: _number(v, -.5, 1.5),
              'size': lambda v: isinstance(v, int) and not isinstance(v, bool) and 6 <= v <= 600,
              'rotation': lambda v: _number(v, -360, 360),
              'color': lambda v: isinstance(v, str) and bool(COLOR_RE.match(v)),
              'outline': lambda v: isinstance(v, str) and bool(COLOR_RE.match(v)),
              'outline_width': lambda v: _number(v, 0, 40),
              'font': lambda v: isinstance(v, str) and len(v) <= 120,
              'align': lambda v: v in OVERLAY_ALIGNS,
              'fade_in': lambda v: _number(v, 0, 30), 'fade_out': lambda v: _number(v, 0, 30)}
    for key, ok in checks.items():
        if not ok(getattr(o, key)):
            setattr(o, key, getattr(defaults, key))
    kept = {}
    for k in o.keys if isinstance(o.keys, list) else []:
        if not (isinstance(k, OverlayKey) and _number(k.t, 0, 36000)):
            continue
        for key in OVERLAY_MOTION:
            if not checks[key](getattr(k, key)):
                setattr(k, key, getattr(o, key))
        kept.setdefault(round(k.t, 3), k)  # One point per moment.
    o.keys = [kept[t] for t in sorted(kept)]
    return True


def _check_blocks(project):
    """Palettes, mid-phrase changes, backing vocals and per-track effects of a loaded file."""
    s = project.style
    seen = set()
    palettes = []
    defaults = Palette()
    for palette in project.palettes:
        if not isinstance(palette.uid, str) or not palette.uid or palette.uid in seen:
            continue
        seen.add(palette.uid)
        palette.name = str(palette.name)[:60] or defaults.name
        for key in ('fill', 'painted', 'outline', 'effect_color'):
            if not isinstance(getattr(palette, key), str) or not COLOR_RE.match(getattr(palette, key)):
                setattr(palette, key, getattr(defaults, key))
        if not _number(palette.outline_width, 0, 20):
            palette.outline_width = defaults.outline_width
        palettes.append(palette)
    project.palettes = palettes
    for cue in project.cues:
        if cue.palette not in seen:
            cue.palette = ''
        ranges = []
        for stretch in cue.color_ranges:
            if (_number(stretch.start, 0, 36000) and _number(stretch.end, 0, 36000) and stretch.end > stretch.start
                    and _number(stretch.fade, 0, 60)):
                stretch.palette = stretch.palette if stretch.palette in seen else ''
                stretch.release = bool(stretch.release)
                ranges.append(stretch)
        cue.color_ranges = sorted(ranges, key=lambda c: c.start)
        marks = []
        for mark in cue.color_marks:
            text = getattr(cue, mark.track, None) if mark.track in TRACKS else None
            if (text is not None and isinstance(mark.begin, int) and isinstance(mark.end, int)
                    and not isinstance(mark.begin, bool) and 0 <= mark.begin < mark.end <= len(text)):
                mark.palette = mark.palette if mark.palette in seen else ''
                mark.carry = bool(mark.carry)
                marks.append(mark)
        cue.color_marks = sorted(marks, key=lambda m: (m.track, m.begin))
        cue.subs = [sub for sub in cue.subs
                    if _number(sub.start, 0, 360000) and _number(sub.end, 0, 360000) and sub.end > sub.start
                    and isinstance(sub.original, str) and isinstance(sub.translation, str)]
        for sub in cue.subs:
            sub.palette = sub.palette if sub.palette in seen else ''
            sub.position = sub.position if sub.position in SUB_POSITIONS else ''
            sub.tracks = sub.tracks if sub.tracks in ('both', *TRACKS) else 'both'
            sub.font = sub.font[:120] if isinstance(sub.font, str) else ''
            for track in TRACKS:
                setattr(sub, track + '_spans', _clean_spans(getattr(sub, track), sub.spans(track), sub.duration))
    project.overlays = [o for o in project.overlays if _valid_overlay(o)]
    if s.effects_scope not in ('global', 'track'):
        s.effects_scope = 'global'
    track_effects = s.track_effects if isinstance(s.track_effects, dict) else {}
    s.track_effects = {track: {key: value for key, value in track_effects[track].items()
                               if key in EFFECT_KEYS and valid_effect(key, value)}
                       for track in TRACKS if isinstance(track_effects.get(track), dict)}
    if s.sub_position not in SUB_POSITIONS:
        s.sub_position = 'auto'
    if isinstance(s.sub_size, bool) or not isinstance(s.sub_size, int) or not 8 <= s.sub_size <= 180:
        s.sub_size = 26
    s.sub_parentheses = bool(s.sub_parentheses)
    s.sub_font = s.sub_font[:120] if isinstance(s.sub_font, str) else ''


def from_dict(data, base: Path | None = None, strict=True):
    """strict=False opens projects whose timings need review; structure is always checked."""
    if data.get('format') != FORMAT or data.get('schema') not in (1, 2):
        raise ValueError(tr('Este archivo no es un proyecto Lyric Candle compatible (schema 1 o 2).'))
    params = _filtered(Project, data)
    params['style'] = Style(**_filtered(Style, data.get('style', {})))
    params['cues'] = []
    for item in data.get('cues', []):
        cp = _filtered(Cue, item)
        for key in ('original_spans', 'translation_spans'):
            cp[key] = [Span(**_filtered(Span, s)) for s in item.get(key, [])]
        cp['keyframes'] = [Keyframe(**_filtered(Keyframe, p)) for p in item.get('keyframes', [])]
        cp['timed'] = bool(cp.get('timed', True))
        cp['color_ranges'] = [ColorRange(**_filtered(ColorRange, c)) for c in _dicts(item.get('color_ranges'))]
        cp['color_marks'] = [ColorMark(**_filtered(ColorMark, c)) for c in _dicts(item.get('color_marks'))]
        cp['subs'] = []
        for c in _dicts(item.get('subs')):
            sub = SubLine(**_filtered(SubLine, c))
            for key in ('original_spans', 'translation_spans'):
                setattr(sub, key, [Span(**_filtered(Span, x)) for x in _dicts(c.get(key))])
            cp['subs'].append(sub)
        params['cues'].append(Cue(**cp))
    params['palettes'] = [Palette(**_filtered(Palette, c)) for c in _dicts(data.get('palettes'))]
    params['overlays'] = []
    for c in _dicts(data.get('overlays')):
        overlay = Overlay(**_filtered(Overlay, c))
        overlay.keys = [OverlayKey(**_filtered(OverlayKey, k)) for k in _dicts(c.get('keys'))]
        params['overlays'].append(overlay)
    for key in ('media', 'image', 'video'):
        if params.get(key) and base:
            params[key] = locate_asset(params[key], str(data.get(key + '_absolute') or ''), base)
    project = Project(**params)
    if not isinstance(project.text_drafts, dict) or any(
            not isinstance(uid, str) or not isinstance(tracks, dict) or any(
                track not in ('original', 'translation') or not isinstance(text, str)
                for track, text in tracks.items())
            for uid, tracks in project.text_drafts.items()):
        raise ValueError(tr('Borradores de texto inválidos.'))
    cue_ids = {cue.uid for cue in project.cues}
    project.text_drafts = {uid: tracks for uid, tracks in project.text_drafts.items() if uid in cue_ids}
    if not isinstance(project.playhead, (int, float)) or not math.isfinite(project.playhead) or project.playhead < 0:
        raise ValueError(tr('Posición guardada inválida.'))
    project.playhead = min(project.playhead, project.duration)
    if not isinstance(project.video, str):
        raise ValueError(tr('Video de fondo inválido.'))
    if (isinstance(project.video_length, bool) or not isinstance(project.video_length, (int, float))
            or not math.isfinite(project.video_length) or project.video_length < 0):
        project.video_length = 0.0
    s = project.style
    if s.width < 320 or s.height < 240 or s.width > 3840 or s.height > 2160 or s.width % 2 or s.height % 2:
        raise ValueError(tr('Resolución inválida.'))
    if (isinstance(s.fps, bool) or not isinstance(s.fps, (int, float)) or not math.isfinite(s.fps)
            or not 1 <= s.fps <= 120 or s.layout not in ('one', 'two') or s.mode not in ('repaint', 'fade', 'advanced')):
        raise ValueError(tr('Configuración de proyecto inválida.'))
    _check_blocks(project)
    if s.background_fit not in BACKGROUND_FITS:
        s.background_fit = 'fit'
    if s.export_format not in EXPORT_FORMATS:
        s.export_format = 'mp4'
    s.match_media = bool(s.match_media)
    if isinstance(s.margin, bool) or not isinstance(s.margin, int) or not 0 <= s.margin <= 240:
        s.margin = 48
    for key in SIDES:
        value = getattr(s, key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 2160):
            setattr(s, key, None)
    if not (8 <= s.size <= 180 and 8 <= s.secondary_size <= 180):
        raise ValueError(tr('Tamaño de fuente inválido.'))
    # Hand-edited or older files: map values the editor cannot show to the nearest valid ones.
    if s.primary not in ('original', 'translation'):
        s.primary = 'original'
    if s.position not in POSITIONS[s.layout]:
        side = next((x for x in ('left', 'right') if str(s.position).startswith(x)), '')
        s.position = (side + ('_top' if s.layout == 'one' else '_split')) if side else 'center'
    # A saved draft may contain phrases beyond a shortened project duration.
    # Preserve that work and let the editor flag it; export still validates all issues.
    issues = [text for code, text in project.problem_items() if code != 'after_end']
    if issues and strict:
        raise ProjectIssues(issues)
    return project


def load(path, strict=True):
    path = Path(path)
    return from_dict(json.loads(path.read_text(encoding='utf-8')), path.parent, strict)


def save(project, path, relative=True):
    """Write through a sibling temporary file; an interrupted write keeps the old save."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = to_dict(project, path.parent if relative else None)
    fd, tmp = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def video_source(project: Project) -> str:
    """File whose picture is the background video: the separate video, else the media itself."""
    return project.video or project.media


def compare_lengths(audio: float | None, video: float | None, tolerance: float = LENGTH_TOLERANCE) -> str:
    """How a background video fits an audio: 'same', 'shorter' (the rest fades to black),
    'longer' (not allowed) or 'unknown' when either length could not be read."""
    if not audio or not video or audio <= 0 or video <= 0:
        return 'unknown'
    if video > audio + tolerance:
        return 'longer'
    if video < audio - tolerance:
        return 'shorter'
    return 'same'


def overlay_state(overlay, t):
    """(x, y, size, rotation) of an extra text at t: its tracking points, interpolated in a
    straight line, or its fixed values without points."""
    keys = overlay.keys
    if not keys:
        return overlay.x, overlay.y, overlay.size, overlay.rotation
    rel = t - overlay.start
    if rel <= keys[0].t:
        k = keys[0]
        return k.x, k.y, k.size, k.rotation
    if rel >= keys[-1].t:
        k = keys[-1]
        return k.x, k.y, k.size, k.rotation
    for a, b in zip(keys, keys[1:]):
        if a.t <= rel < b.t:
            f = (rel - a.t) / max(1e-6, b.t - a.t)
            return (a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f, round(a.size + (b.size - a.size) * f),
                    a.rotation + (b.rotation - a.rotation) * f)
    k = keys[-1]
    return k.x, k.y, k.size, k.rotation


def overlay_key_at(overlay, t):
    """The tracking point at t (within KEY_SNAP), or None."""
    rel = t - overlay.start
    return next((k for k in overlay.keys if abs(k.t - rel) <= KEY_SNAP), None)


def set_overlay_state(overlay, t, **values):
    """Change where a text is at t. With tracking points, the point at t changes (or a new one
    is added there); without them, its fixed values."""
    if not overlay.keys:
        for key, value in values.items():
            setattr(overlay, key, value)
        return
    point = overlay_key_at(overlay, t)
    if point is None:
        x, y, size, rotation = overlay_state(overlay, t)
        rel = round(min(max(0.0, t - overlay.start), overlay.duration), 3)
        point = OverlayKey(rel, x, y, size, rotation)
        overlay.keys.append(point)
        overlay.keys.sort(key=lambda k: k.t)
    for key, value in values.items():
        setattr(point, key, value)
