# Verification · 1.6.0-beta

[English](VERIFICATION.en.md) · [Español](VERIFICATION.es.md) · [Home](../README.md)

## Unreleased · 1.7: full screen with panels, text tracking and opening without waits

15 new tests (suite: **321**): tracking points (straight line between points, editing or adding the point of the moment, saving and repair, the renderer follows them), in the window (turning it on, fields at another moment, jumping between points, removing and undo, dragging at another moment adds a point with one undo step, duplicates do not share points), full screen (tabs float and return in order, Esc closes the last panel then leaves, shortcuts work, the waveform moves to the bar and back, the bar shows near the edge, the other-monitor option leaves the editor free), opening a project does not wait on a slow ffprobe and fixes the canvas when the result arrives, ffmpeg never reads the console, and the watchdog leaves a report when the window freezes. They ran together with i18n, texts, full screen, separate audio, base video, media switching, blocks, stability, keyframes and v1.3. Still to check on Windows: the first opening of a project no longer freezes (if it does, the report will say where).

## 1.6.0-beta

19 new tests (suite: **306**): extra texts (also in the alpha-channel export; a new one shows at once, saving and repair of invalid values, fades, only in their time, higher layer on top, position and rotation), the tab swaps the list and timeline and hides line marking, free layers when they overlap, typing the text, dragging in the preview to move, resize and rotate (one undo step), moving bars in time and layer, Ctrl+M/Ctrl+F time the text, and syllables on sub-lines (saving, rescaling, the parenthesis shift, marking from Syllables and clearing on a text change), lines past the margins in yellow until fixed (by text or by design), and the font hover preview in Texts and Sub-lines without applying it. They ran together with i18n, blocks, alpha, v1.3, fullscreen, keyframes, line breaks, media switching, marking and stability.

## 1.5.0-beta

15 new tests (suite: **287**): length rules (same, shorter with fade, longer refused, unknown), relative saving of the background video, the fade to black in the renderer, both window flows (audio first → Design; video first → Add audio), "No" leaves the project unchanged, undo, a new audio keeps the video, the silent-video hint, and a real export with a separate audio and a shorter video (red picture at the start, black at the end, whole audio), an MP4 without audio when declined, the question before choosing a file, and "Same as base video" without the separate audio. They ran together with i18n, media switching, base video, background scale, alpha, ProRes and fonts over video. Still to check on Windows: hearing that video and audio stay in sync while playing.

## 1.4.0-beta

34 new tests bring the suite to **272**: per-track effects, palettes and block assignment, colour ranges that hold or return, colour by selection (only this part and carried from here on), sub-lines (timeline editing, the three positions, centred lines, line moves, scope and fonts), the timeline widget (seek, scrub and dragging), the syllable timeline, background scale, and switching media without blocking. They ran together with the affected existing modules (rendering, marking, keyframes, line breaks, ProRes, text area, positions, i18n, theme, step buttons, video base, full screen) on Python 3.13 + PySide6 6.10.3. Ruff and the documentation link check pass. The full suite runs in CI on every supported pair before the release is published.

## 1.3.0-beta

15 new tests bring the suite to **238**: importing after the last line (synced, provisional and unsorted lines, no room left, undo), the colour dialog keeping its own palette, «mark and advance» cutting the previous line (interrupted pass, followed line, re-sync of lines timed earlier, row picked by hand, a previous line starting later, the last line), and click-to-seek on the timeline. They ran together with the affected existing modules (marking, Ctrl+M target, zoom marking, linked following, step buttons, playback, rendering, line breaks, i18n) on Python 3.13 + PySide6 6.10.3. Ruff and the documentation link check pass. The full suite runs in CI on every supported pair before the release is published.

## 1.2.0-beta

16 new tests bring the suite to **223**: line breaks inside a phrase (text clean-up, row layout and alignment, row-by-row repaint, syllable marks across a break, phrase box, table and `|` field), Shift+Enter in a table cell, and Delete in the phrase table (including while a cell is edited). They ran together with the affected existing modules (rendering, keyframes, marking, phrase table fixes, ProRes, text area, positions, i18n) on Python 3.13 + PySide6 6.10.3. Ruff and the documentation link check pass. The full suite runs in CI on every supported pair before the release is published.

## 1.0.1-beta

26 new tests bring the suite to **207**: text area and draw tool (14), new two-line positions (6), theme and numeric fields (2) and full-screen preview (4). They ran together with the affected existing modules (rendering, design controls, step buttons, playback, i18n, ProRes, video base) on Python 3.13 + PySide6 6.10.3. The numeric-field test was also run on PySide6 6.12.0, where it fails without the fix (1 px text box) and passes with it. Ruff and the documentation link check pass. The full suite runs in CI on every supported pair before the release is published.

## 1.0.0-beta

The full suite passed **181 tests with no skips** (about 15 seconds each run) with FFmpeg/ffprobe 6.1.1 on Linux, Qt offscreen, in three environments:

| Python | PySide6 | Result |
|---|---|---|
| 3.14.6 | 6.10.3 | 181 passed |
| 3.13 | 6.8.3 | 181 passed |
| 3.10.20 | 6.8.3 | 181 passed |

Ruff (`ruff check .`, configuration in `pyproject.toml`) and the documentation link check also pass. New in this beta: five ProRes 4444 alpha tests that decode the exported `.mov` and check transparency, codec, profile, pixel format and the absence of audio. The main-window split was validated by running the unchanged suite against the new modules. Windows packaging, installation and audible playback are covered by the Windows CI jobs and must still be checked on your own machine.

## 0.2.4-alpha baseline

The full local baseline passed **146 tests with no skips** in about 13 seconds, using Python 3.12, PySide6 6.8.3 and FFmpeg/ffprobe 6.1.1 on Linux with Qt offscreen.

```sh
python -m unittest discover -s tests -v
```

Use `scripts\windows\PROBAR.bat` on Windows after installation. Media tests may skip when FFmpeg is absent; install both tools for complete coverage. GitHub Actions results are independent of this recorded local baseline and are visible in the repository's Actions tab.

## 18 stabilization regressions

- Typing sets unsaved state; canceling close retains text; saving on close persists it as a draft.
- Save/reopen restores current/other-row drafts, empty text, newlines, non-breaking spaces and Unicode without replacing applied lyrics or deleting marks.
- Autosave/recovery restores drafts. Applying one keeps others; timing/style changes and undo/redo do not erase pending text.
- Export directs the user to pending text before asking for a destination. The worker rejects saved projects with unapplied drafts too.
- A 720×480 SAR 32:27 video produces a square-pixel 854×480 still and export without introduced side bars; both default MP4 and source-format export are tested.
- Asymmetric colored clips at 90°, -90° and 180° check display dimensions and actual orientation, catching ignored or double rotations.
- Rotation combined with non-square pixels exports 480×854 without added bars. Unknown SAR and SAR 1:2 also retain the image.
- Paused reopening restores the saved time/aspect via FFmpeg extraction and Qt's fallback; older tracked canvases are corrected.
- Old projects without the draft field remain compatible; malformed draft structures are rejected.

## Retained coverage: 128 tests

Model/rendering, paired TXT import, Unicode ranges, keyframes, linked navigation, marking, numeric −/+ controls, font hover/search/Esc/commit, paused-video restore, text edits across row changes, undo grouping, waveform peaks, per-window recovery, moved paths, base-video settings, English UI/dictionary, guide, portable mode, branding and transport controls.

Real export tests include MP4 with audio and AVI MPEG-4/XVID at 24000/1001 FPS with copied audio. The full local log had no Python exceptions or skipped tests. Missing-audio-device/CPU-decoder notices and an intentionally invalid test media file are expected.

## Manual checks still required

Windows BAT startup, audible output, personal codec combinations, high-DPI behavior and running a packaged EXE on a target machine. A passing packaging workflow shows the EXE was built; it does not establish these manual checks. No physical audio output was available for local verification. macOS packaging has not been tested or supplied.
