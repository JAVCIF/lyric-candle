"""Playback clock, Qt Multimedia player, video frames, waveform loading."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
)

from .. import media as media_tools
from ..i18n import tr
from ..media import StillFrameWorker, WaveWorker
from ..model import time_text
from ..watchdog import breadcrumb


class TransportMixin:
    """Mixin for MainWindow: playback clock, Qt Multimedia player, video frames, waveform loading."""

    def set_guides(self, value):
        self.preview.guides = value
        self.preview.update()

    def tick(self):
        focus = QApplication.focusWidget()
        editing = (isinstance(focus, (QLineEdit, QPlainTextEdit, QAbstractSpinBox))
                   or (isinstance(focus, QComboBox) and focus.isEditable()))
        # Full screen handles Space itself: two handlers would play and pause at once.
        self.space_shortcut.setEnabled(not editing and not self.is_fullscreen_preview())
        if self.virtual_playing:
            self.set_position(self.virtual_start + self.virtual_clock.elapsed() / 1000 * self.speed.currentData())
        elif self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState and not self._warming_video:
            self.set_position(self.player.position() / 1000)
        if self.loaded_video and self.is_playing():
            self.sync_video_player()
        self.update_play_button()
        self.update_mark_target()

    def update_play_button(self, button=None):
        """Swap icon and caption only when the playback state changes."""
        playing = self.is_playing()
        if button is None:
            if playing == self._shown_playing:
                return
            self._shown_playing = playing
            button = self.play_button
        button.setIcon(self.play_icons[playing])
        button.setText(tr('Pausar') if playing else tr('Reproducir'))
        button.setToolTip((tr('Pausar') if playing else tr('Reproducir')) + tr('  [Espacio]'))

    def player_position(self, value):
        if self._warming_video or self._pending_player_seek is not None:
            return
        if (self.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState
                and abs(value/1000-self._desired_position) > .1):
            return
        if not self.virtual_playing:
            self.set_position(value / 1000, allow_loop=not self._seeking)

    def set_position(self, value, allow_loop=True):
        cue = self.selected_cue()
        if allow_loop and self.loop.isChecked() and cue and self.is_playing() and value >= cue.end:
            self.seek(cue.start)
            return
        if value >= self.project.duration:
            self.pause()
            value = self.project.duration
        self.position = max(0, value)
        self.follow_time_selection(self.position)
        self.preview.time = self.position
        self.waveform.position = self.position
        if not self.seek_slider.isSliderDown():
            was_blocked = self.seek_slider.blockSignals(True)
            self.seek_slider.setValue(int(self.position * 1000))
            self.seek_slider.blockSignals(was_blocked)
        self.time_label.setText(f'{time_text(self.position)} / {time_text(self.project.duration)}')
        self.update_keyframe_position()
        self.update_block_timelines()
        self.overlay_follow()
        self.preview.update()
        self.waveform.update()

    def seek(self, value):
        value = max(0, min(self.project.duration, value))
        if self._warming_video:
            self.finish_video_prime()
        self._desired_position = value
        if self.project.media and self.player.mediaStatus() in (QMediaPlayer.MediaStatus.NoMedia, QMediaPlayer.MediaStatus.LoadingMedia):
            self._pending_player_seek = value
        self._seeking = True
        try:
            self.player.setPosition(round(value * 1000))
        finally:
            self._seeking = False
        if self.virtual_playing:
            self.virtual_start = value
            self.virtual_clock.restart()
        self.set_position(value, allow_loop=False)
        if self.loaded_video:
            if self.is_playing():
                self.sync_video_player(force=True)
            else:
                self.video_player.setPosition(round(self.video_time(value) * 1000))
        self.request_still_frame()

    def is_playing(self):
        return self.virtual_playing or (self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState and not self._warming_video)

    def play(self):
        if self._warming_video:
            self.finish_video_prime()
        self.cancel_still_frames()
        if self.position >= self.project.duration:
            self.seek(0)
        if self.project.media and Path(self.project.media).is_file():
            self.player.play()
        else:
            self.virtual_start = self.position
            self.virtual_clock.start()
            self.virtual_playing = True
        if self.loaded_video:
            self.sync_video_player(force=True)

    def pause(self):
        if self._warming_video:
            self.finish_video_prime()
        self._desired_position = self.position
        self.virtual_playing = False
        self.player.pause()
        if self.loaded_video:
            self.video_player.pause()
            self.video_player.setPosition(round(self.video_time(self.position) * 1000))

    def toggle_play(self):
        if self.is_playing():
            self.pause()
        else:
            self.play()

    def change_speed(self):
        if self.virtual_playing:
            self.virtual_start = self.position
            self.virtual_clock.restart()
        self.player.setPlaybackRate(self.speed.currentData())
        self.video_player.setPlaybackRate(self.speed.currentData())

    def play_cue(self):
        cue = self.selected_cue()
        if cue:
            self.seek(cue.start if self.link_selection.isChecked() else max(0, cue.start - .3))
            self.play()

    def current_time(self):
        """Playback time at this instant; self.position is only refreshed every tick."""
        if self.virtual_playing:
            value = self.virtual_start + self.virtual_clock.elapsed() / 1000 * self.speed.currentData()
        elif self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState and not self._warming_video:
            value = self.player.position() / 1000
        else:
            return self.position
        return max(0.0, min(self.project.duration, value))

    # --- Separate background video ------------------------------------------------------
    # With a video loaded apart from the audio, a second, silent player shows the picture and
    # follows the audio clock; past the end of the video the preview fades it to black.
    def frame_player(self):
        """Player whose picture the preview shows."""
        return self.video_player if self.loaded_video else self.player

    def picture_file(self):
        """File the background picture comes from, if it exists."""
        path = self.loaded_video or self.project.media
        return path if path and Path(path).is_file() else ''

    def video_time(self, value):
        """Time inside the background video: past its end, its last frame (fading to black)."""
        if self.loaded_video and self.project.video_length > 0:
            return max(0.0, min(value, self.project.video_length - .05))
        return value

    def sync_video_player(self, force=False):
        """Keep the silent video player on the audio clock while playing."""
        player = self.video_player
        if player.mediaStatus() in (QMediaPlayer.MediaStatus.NoMedia, QMediaPlayer.MediaStatus.LoadingMedia,
                                    QMediaPlayer.MediaStatus.InvalidMedia):
            return
        target = self.current_time()
        end = self.project.video_length
        playing = player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        if end > 0 and target >= end - .05:
            if playing:
                player.pause()  # The last frame stays while the preview fades it out.
            return
        if force or abs(player.position() / 1000 - target) > .25:
            player.setPosition(round(target * 1000))
        if not playing:
            player.play()

    def video_status_changed(self, status):
        if status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia):
            if self.is_playing():
                self.sync_video_player()
            elif not self._warming_video:
                self.video_player.setPosition(round(self.video_time(self._desired_position) * 1000))
                if not media_tools.executable('ffmpeg'):
                    self.still_timer.start(0)
        elif status == QMediaPlayer.MediaStatus.InvalidMedia and self._warming_video:
            self.finish_video_prime()

    def video_duration(self, milliseconds):
        """The player knows the real length of the video: where the fade to black starts."""
        if self.loaded_video and milliseconds > 0 and abs(self.project.video_length - milliseconds / 1000) > .05:
            self.project.video_length = milliseconds / 1000
            self.preview.update()

    def video_frame(self, frame, generation=None, source='main'):
        if generation is not None and generation != self._source_generation:
            return
        if (source == 'video') != bool(self.loaded_video):
            return  # With a separate video, the media's own picture (if any) is not shown.
        if not frame.isValid() or self._pending_player_seek is not None:
            return
        if self.project.style.background != 'video' and not self._warming_video:
            return  # The preview does not draw video: skip the costly conversion.
        if self.is_playing():
            if self._frame_clock.isValid() and self._frame_clock.elapsed() < 30:
                return
            self._frame_clock.restart()
        start = frame.startTime()/1000000
        finish = frame.endTime()/1000000
        if not self.is_playing() and start >= 0:
            tolerance = max(.15, finish-start if finish > start else 0)
            if abs(start-self.video_time(self._desired_position)) > tolerance:
                return
        image = frame.toImage()
        if image.isNull():
            return
        self.preview.video = image
        self._video_at = self._desired_position if not self.is_playing() else start
        self.preview.update()
        if self._warming_video:
            self.finish_video_prime()

    def media_status_changed(self, status):
        if status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia):
            if self._pending_player_seek is not None:
                target = self._pending_player_seek
                self._pending_player_seek = None
                self._desired_position = target
                self._seeking = True
                try:
                    self.player.setPosition(round(target*1000))
                finally:
                    self._seeking = False
                self.set_position(target, allow_loop=False)
            if not media_tools.executable('ffmpeg') and not self.is_playing():
                self.still_timer.start(0)
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            self._pending_player_seek = None
            if self._warming_video:
                self.finish_video_prime()

    def video_available(self, available):
        if available and not self.is_playing() and not media_tools.executable('ffmpeg'):
            self.still_timer.start(0)

    def cancel_still_frames(self):
        self._still_serial += 1
        if hasattr(self, 'still_timer'):
            self.still_timer.stop()
        for job in tuple(self.still_jobs):
            if job.isRunning():
                job.cancel()

    def request_still_frame(self):
        self.cancel_still_frames()
        if self.project.style.background == 'video' and self.picture_file() and not self.is_playing():
            self.still_timer.start(100)

    def start_still_frame(self):
        picture = self.picture_file()
        if self.project.style.background != 'video' or self.is_playing() or not picture:
            return
        if not media_tools.executable('ffmpeg'):
            self.begin_video_prime()
            return
        serial, generation, target = self._still_serial, self._source_generation, self._desired_position
        job = StillFrameWorker(picture, self.video_time(target), self)
        self.still_jobs.append(job)
        job.ready.connect(lambda img, token=serial, source=generation, t=target: self.still_frame_ready(img, token, source, t))
        job.failed.connect(lambda message, token=serial, source=generation: self.still_frame_failed(message, token, source))
        job.finished.connect(lambda job=job: self.still_job_finished(job))
        job.start()

    def still_frame_ready(self, image, serial, generation, target):
        if (serial != self._still_serial or generation != self._source_generation or self.is_playing()
                or self.project.style.background != 'video' or abs(target-self._desired_position) > .001):
            return
        self.preview.video = image
        self._video_at = target
        self.preview.update()

    def still_frame_failed(self, message, serial, generation):
        if serial == self._still_serial and generation == self._source_generation and not self.is_playing():
            self.statusBar().showMessage(tr('Fotograma: ') + message, 9000)
            # Qt provides a decoder fallback if standalone FFmpeg cannot read this file.
            self.begin_video_prime()

    def still_job_finished(self, job):
        if job in self.still_jobs:
            self.still_jobs.remove(job)
        job.deleteLater()

    def begin_video_prime(self):
        if (self._warming_video or self.is_playing() or self._pending_player_seek is not None
                or self.project.style.background != 'video' or not self.frame_player().hasVideo()):
            return
        if self._video_at is not None and abs(self._video_at-self._desired_position) < .05 and self.preview.video is not None:
            return
        player = self._prime_player = self.frame_player()
        if player is self.player:  # The separate video player has no sound to hide.
            self._prime_mute_before = self.audio.isMuted()
            self.audio.setMuted(True)
        self._warming_video = True
        self.prime_timer.start(2000)
        player.setPosition(round(self.video_time(self._desired_position)*1000))
        if self._warming_video:
            player.play()

    def finish_video_prime(self):
        if not self._warming_video:
            return
        self._warming_video = False
        self.prime_timer.stop()
        player = self._prime_player or self.player
        player.pause()
        self._seeking = True
        try:
            player.setPosition(round(self.video_time(self._desired_position)*1000))
        finally:
            self._seeking = False
        if player is self.player:
            self.audio.setMuted(self._prime_mute_before)
        self._prime_player = None
        self.set_position(self._desired_position, allow_loop=False)

    def media_duration(self, milliseconds):
        if self.adopt_duration and milliseconds > 0:
            self.project.duration = milliseconds / 1000
            self.adopt_duration = False
            self.changed(panels=True)

    def abort_video_prime(self):
        """Stop a muted warm-up play for the paused frame (before switching sources)."""
        if not self._warming_video:
            return
        self._warming_video = False
        self.prime_timer.stop()
        player = self._prime_player or self.player
        player.pause()
        if player is self.player:
            self.audio.setMuted(self._prime_mute_before)
        self._prime_player = None

    def retire_wave_job(self):
        """Cancel the waveform job without blocking the window: it finishes on its own and its
        result is ignored (each job reports with its own generation)."""
        job, self.wave_job = self.wave_job, None
        if job is None:
            return
        if job.isRunning():
            job.cancel()
            self.retired_wave_jobs.append(job)
            job.finished.connect(lambda job=job: self.wave_job_finished(job))
        else:
            job.deleteLater()

    def wave_job_finished(self, job):
        if job in self.retired_wave_jobs:
            self.retired_wave_jobs.remove(job)
        job.deleteLater()

    def set_media_source(self, force=False, position=None):
        if self.loaded_sources == (self.project.media, self.project.video) and not force:
            return
        breadcrumb('cargar medio: ' + (Path(self.project.media).name if self.project.media else '(ninguno)'))
        self.pause()
        self.abort_video_prime()
        self.cancel_still_frames()
        self._source_generation += 1
        generation = self._source_generation
        target = self.position if position is None else min(self.project.duration, max(0, position))
        self._desired_position = target
        self._pending_player_seek = target if self.project.media else None
        self.loaded_media = self.project.media
        self.loaded_sources = (self.project.media, self.project.video)
        self.preview.video = None
        self._video_at = None
        old_sink = self.sink
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(lambda frame, gen=generation: self.video_frame(frame, gen))
        self.player.setVideoSink(self.sink)
        old_sink.deleteLater()
        self.video_player.stop()
        old_sink = self.video_sink
        self.video_sink = QVideoSink(self)
        self.video_sink.videoFrameChanged.connect(lambda frame, gen=generation: self.video_frame(frame, gen, 'video'))
        self.video_player.setVideoSink(self.video_sink)
        old_sink.deleteLater()
        if self.project.video and Path(self.project.video).is_file():
            self.loaded_video = self.project.video
            breadcrumb('video de fondo aparte: setSource')
            self.video_player.setSource(QUrl.fromLocalFile(self.project.video))
        else:
            self.loaded_video = ''
            self.video_player.setSource(QUrl())
            if self.project.video:
                self.statusBar().showMessage(tr('Video de fondo no encontrado. Vuelve a elegirlo en Diseño.'), 12000)
        self.waveform.peaks = []
        self.waveform.hint = tr('Preparando forma de onda…') if self.project.media else tr('Sin audio: puedes probar los efectos con el reloj de vista previa.')
        self.waveform.audio_duration = 0
        self.retire_wave_job()
        # Stop before switching: the old decoder is released before the new one opens.
        self.player.stop()
        if self.project.media and Path(self.project.media).is_file():
            breadcrumb('reproductor: setSource')
            self.player.setSource(QUrl.fromLocalFile(self.project.media))
            breadcrumb('forma de onda: iniciar ffmpeg')
            self.wave_job = WaveWorker(self.project.media, self)
            self.wave_job.ready.connect(lambda peaks, duration, gen=generation: self.wave_ready(peaks, duration)
                                        if gen == self._source_generation else None)
            self.wave_job.failed.connect(lambda message, gen=generation: self.wave_failed(message)
                                         if gen == self._source_generation else None)
            self.wave_job.start()
        else:
            self._pending_player_seek = None
            self.player.setSource(QUrl())
            if self.project.media:
                self.waveform.hint = tr('Medio no encontrado. Vuelve a vincularlo con «Audio / video».')
                self.statusBar().showMessage(self.waveform.hint, 12000)
        self.waveform.update()
        self.seek(target)

    def wave_ready(self, peaks, duration):
        self.waveform.peaks = peaks
        self.waveform.audio_duration = duration
        self.waveform.update()
        for timeline in (self.color_timeline, self.sub_timeline, self.span_timeline, self.overlay_timeline):
            timeline.peaks, timeline.audio_duration = peaks, duration
            timeline.update()

    def wave_failed(self, message):
        self.waveform.hint = message
        self.waveform.update()
        self.statusBar().showMessage(message, 12000)
