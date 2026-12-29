"""Freeze diagnostics: if the window stops responding, write where every thread is stuck.

A background thread watches a heartbeat that the window's event loop updates; after a few
seconds without it, faulthandler dumps the Python stack of all threads to a text file, with
the last steps the app took (breadcrumbs). A native Qt call that hangs still shows up as the
Python line that called it."""
from __future__ import annotations

import collections
import faulthandler
import logging
import platform
import threading
import time
from datetime import datetime
from pathlib import Path

from PySide6 import __version__ as pyside_version
from PySide6.QtCore import QTimer, qVersion

_steps = collections.deque(maxlen=40)


def breadcrumb(text):
    """Note a step (opening a project, loading media…) for the next freeze report."""
    _steps.append(f'{datetime.now():%H:%M:%S.%f}'[:-3] + '  ' + text)


class HangWatchdog:
    def __init__(self, folder, version, limit=6.0, parent=None):
        self.folder = Path(folder)
        self.version = version
        self.limit = limit
        self.beat = time.monotonic()
        self.dumped = False
        self.stopped = threading.Event()
        self.timer = QTimer(parent)
        self.timer.timeout.connect(self.tick)
        self.timer.start(500)
        self.thread = threading.Thread(target=self.watch, name='hang-watchdog', daemon=True)
        self.thread.start()

    def tick(self):
        self.beat = time.monotonic()
        self.dumped = False

    def stop(self):
        self.stopped.set()
        self.timer.stop()

    def watch(self):
        while not self.stopped.wait(1.0):
            frozen = time.monotonic() - self.beat
            if not self.dumped and frozen > self.limit:
                self.dumped = True
                self.dump(frozen)

    def dump(self, frozen):
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            path = self.folder / f'congelado-{datetime.now():%Y%m%d-%H%M%S}.txt'
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write(f'Lyric Candle {self.version} · Qt {qVersion()} · PySide6 {pyside_version} · '
                             f'{platform.platform()} · Python {platform.python_version()}\n')
                handle.write(f'La ventana dejó de responder hace {frozen:.1f} s.\n\nÚltimos pasos:\n')
                handle.writelines(step + '\n' for step in list(_steps))
                handle.write('\nPila de cada hilo:\n')
                handle.flush()
                faulthandler.dump_traceback(handle, all_threads=True)
            logging.getLogger('lyric_candle').warning('Window frozen %.1f s; report: %s', frozen, path)
        except OSError:
            pass


def latest_report(folder, since=0.0):
    """Newest freeze report written after `since` (a timestamp), or None."""
    reports = [p for p in Path(folder).glob('congelado-*.txt') if p.stat().st_mtime > since]
    return max(reports, key=lambda p: p.stat().st_mtime) if reports else None
