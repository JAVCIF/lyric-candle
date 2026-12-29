# User guide · Lyric Candle 1.6.0-beta

[English](USER_GUIDE.en.md) · [Español](USER_GUIDE.es.md) · [Home](../README.md)

## Installation and demo

On Windows, install 64-bit Python 3.12, extract the source and run `scripts\windows\INSTALAR.bat`, then `scripts\windows\INICIAR.bat`. `requirements.txt` accepts PySide6 6.8–6.10 (Python 3.14 needs 6.10). Alternatively, download the portable ZIP or per-user Setup EXE from [Releases](https://github.com/JAVCIF/lyric-candle/releases). Neither needs Python.

The app opens a 12-second demo with original text and synthetic audio. `examples/Demo.lyric.json` is editable, `Demo.wav` contains the beat, and `Demo.mp4` is an exported example. It has no singing: use it to understand the clock and effects. `Demo-Keyframes.lyric.json` demonstrates a hold, and `Demo-Video-Pausado.lyric.json` demonstrates reopening a paused video. The latter uses already-burned-in lyrics; those pixels cannot be edited as text.

For waveform generation, export, audio-attack suggestions and video probing, put `ffmpeg.exe` and `ffprobe.exe` in `tools/` beside the executable or source entry point, or install them on PATH. Get a build with H.264 (`libx264`) and AAC encoding from the links at [ffmpeg.org](https://ffmpeg.org/download.html). Restart the app after changing PATH. These binaries are not bundled.

## Media and canvas

Start with **New**, then **Audio / video**: a song or a video with its own audio.

**Separate audio and video** (openings whose audio comes apart). The audio sets the project length; the video only provides the picture:

- *Audio first:* **Design → Choose background video**.
- *Video first:* **Add audio** appears above the waveform (then **Change audio**).

If the video is shorter than the audio, the app asks whether to fade the rest to black (one second from the last frame, then black; the lyrics stay on top). A video longer than the audio is not accepted: trim it first. Differences of half a second or less count as the same length. Loading another audio with **Audio / video** keeps the background video (same rules); loading another video replaces both. MP4 export asks whether to include the audio (with separate audio, the picture comes from the video and the sound from the audio). "Same as base video" exports the video as it is, without the separate audio.

In **Design**, choose a gradient, image or video background. **Background scale** decides how an image or video sits when its proportions differ from the canvas: **Fit** shows it whole with bars of the base colour, **Fill** covers the canvas and crops what is left over, and **Stretch** covers it by distorting. Set resolution, FPS and project duration. Font sizes and margins remain pixel values when resolution changes, so review them afterward.

**Use base video resolution and FPS** adopts display dimensions, considering non-square pixels and right-angle rotation. Common fractional rates such as 23.976 and 29.97 are accepted. This locks the resolution/FPS controls until you uncheck it; changing video reads them again. The editor retains its limits of even dimensions from 320×240 to 3840×2160 and 1–120 FPS. Older projects with this option enabled refresh their canvas on opening; save to keep corrections.

## Import original lyrics and translation

**Import lyrics** has a preview and two input formats:

- **Alternating TXT:** original line, translated line, then an optional blank separator. Consecutive pairs without separators also work. Incomplete pairs or blocks with extra lines stop import and identify the problem so translations are not silently shifted.
- **Two columns:** paste one phrase per row in each column, or open two UTF-8 text files. Use the same row count, including intermediate empty translations. The entire translation column may be empty.

The importer preserves punctuation and symbols; it does not detect languages or sung timing. Proposed phrases have provisional intervals spread across the duration. Confirm the pair preview before importing. If you uncheck **Replace all current lines**, the new phrases go after the last one: they start right where the last synced phrase ends, and provisional phrases left at the end are spread again together with them over the remaining time.

### Text layout

| Layout | Positions | Sizes |
| --- | --- | --- |
| One line | Top/bottom left, top/bottom right, center | Primary size |
| Two lines | Left or right split between top/bottom; centered stack | Primary and secondary sizes |

Choose which language is primary. In two-line mode it is above the secondary line. Left/right lines share their respective margin; centered lines share the same axis even when their lengths differ. Two lines can also be crossed (**left on top · right below**, **right on top · left below**) or use **Center · top / bottom**, which centres both lines but keeps them apart at the top and bottom. **Spacing** applies only to **Center · main on top**, which stacks them in the middle. Text is not wrapped automatically, but you can break it: press **Enter** inside the Original or Translation box of the **Line** tab and that line becomes two rows in the video, aligned to its side (the table and the `|` syllable field show the break as ↵). The plain repaint sweeps the first row, then the second; a syllable mark may cross the break. Otherwise split an overlong phrase or reduce its size when the margin warning appears; its table row also turns yellow until it fits.

**Design → Text area** sets where the lyrics are laid out: **Margin** applies to all four sides; Left, Top, Right and Bottom change one side; **Draw on the preview** lets you drag the rectangle directly (Esc cancels). Useful for 4:3 or letterboxed videos. **Use the whole canvas** goes back to a single margin. The dashed **Guides** line shows the current area.

## Mark timing by ear

1. Select the first phrase and play from before its start.
2. Press **Ctrl+M** when each phrase begins. This starts it, closes the previous phrase and prepares the next row.
3. After starting the last phrase, press **Ctrl+F** when it ends.
4. Correct starts/ends in the table or Line tab, or drag the selected phrase's waveform edges.

**Zoom line** locks the selected phrase while seeking or playing. With zoom enabled, Ctrl+M changes only its start and Ctrl+F only its end; neither advances nor closes another phrase. The opposite boundary is preserved and marks/keyframes are retimed. Turn zoom off for sequential marking and automatic following.

**Which line Ctrl+M changes** is always marked with ▶ in the # column, and every mark is confirmed in the status bar ("Line 3: start at 00:09.000"). Outside a marking sequence, Ctrl+M acts on the selected row, including a row selected automatically by Link line ↔ time; the exception is the line you just started with Ctrl+M while it is playing: then Ctrl+M starts the next one. During a sequence it continues with the next line. Whenever Ctrl+M starts a line, a previous line running past that point (for example, because of its imported length) is cut right there instead of overlapping.

**Provisional times.** Imported lyrics and new lines start with placeholder times, shown dimmed and in italics in the table and with dashed edges on the waveform. Link line ↔ time ignores them, so during the first pass the selection doesn't jump to lines that aren't being sung yet, and selecting such a row doesn't move the playhead. Marking or editing a start or end confirms the line. Projects from earlier versions count as already timed.

The table accepts seconds or `mm:ss.mmm`. Line start/end are absolute; repaint and syllable times are relative to the phrase start. The waveform shows an edge's proposed time while dragging. Slow playback, **Loop**, **Repeat line** and **Zoom line** help refine timing; exported audio always runs at normal speed.

Selecting a row resets the marking sequence to that row. **Mark end** applies to the last phrase started in a sequence, or the selected phrase if the sequence was reset.

### Link line ↔ time

When checked, manually choosing a row seeks to its start. Seeking or playback selects the active row while preserving the exact playhead time. Gaps keep the current selection. For overlaps, the selected phrase stays selected while active; otherwise the latest-starting active phrase wins.

During Ctrl+M marking, the panel follows the phrase that will start next; Ctrl+F or manual row selection restores normal following. Unapplied text temporarily blocks automatic selection changes to protect editing. Uncheck linking to inspect a row independently of playback.

## Effects and syllable emphasis

In **Effects**, choose:

1. **Repaint:** sweep a new fill color over the text while keeping the outline unchanged. Repaint start/end delimit the sweep.
2. **Fade:** animate visibility at the start/end of each phrase. Zero duration is an instant change.
3. **Advanced:** combine repaint and/or fades with marked fragments that change color, rise and scale. These options are independent.

Emphasis does not rearrange the line: fragments keep their base anchors. Lift `0` disables movement; scale `1` keeps the original size. **Overlap fade-out** extends the outgoing phrase past its end, allowing overlap with the next. Otherwise fade-out occurs inside the phrase interval. Leave room in the project duration for the last fade to finish.

### Per-track effects, palettes and sub-lines

- **Per-track effects:** in **Effects → Applies to**, "Per track" keeps separate settings for the original and the translation (mode, repaint, emphasis, lift, scale, emphasis colour and fades). Pick the track in "Editing track". When enabled, both tracks start from your current settings; "Global" goes back to a single set without deleting the per-track ones.
- **Palettes tab:** create named palettes (for example "Verse" and "Chorus"), each with initial fill, repaint, outline, outline width and emphasis colour. In "Line's block", assign one to the selected line or to a range of lines (table numbers); the table's "Block" column shows which one each line uses. Lines without a palette use the Design colours.
- **Colours inside the line** (same tab): a timeline with the line's audio; the ball moves during playback and you can drag it to listen. Press "Start here" and then "End here" where you want another colour: from that point the whole line uses the range's palette until the line ends, and the next line goes back to its colour. With "Return to the previous colour when the range ends" it only lasts the range. Drag the edges or move the range to adjust it; "Transition" 0 is a hard cut and longer blends the colours.
- **Colour by selection** (same tab): select letters of the original or the translation, as in "Syllables", pick the palette and press "Apply to selection". "Only this part" colours just those letters (for example, "die" in red and the rest as usual). "From here on" keeps that palette for the rest of the line and the following lines, until a line with its own block or another such mark; the table shows "→ palette" on the lines that inherit it. Changing a track's text deletes its colour marks (it asks first).
- **Sub-lines tab (backing vocals):** the line shows as a reference bar and each sub-line as its own bar; drag them to set when they appear and how long they last (they may continue after the line ends), or use "Start here" / "End here". While this tab is open, "Link line ↔ time" does not switch lines. Each sub-line has original and translation text: the original goes by the original line and the translation by the translation, smaller and in parentheses. "Position": *Automatic* (below, or above when below would cover another line or leave the area), *Both below* or *Both above* (if it does not fit, the line moves only in that phrase: the translation up or the original down), in the general setting or per sub-line. With "Center · main on top" they always go outside: above the original and below the translation. "Goes with" chooses whether the sub-line goes with the original, the translation or both, and the font can differ (in the general setting or per sub-line). Ctrl+M and the marking sequence leave them alone; "Shift times" moves them with the lines. In the table, `↳N` shows how many a line has.
- **Syllables on sub-lines:** "Mark syllables of this sub-line" opens Syllables with that sub-line chosen at the top (you can also pick it in the Syllables list). It is marked like a line and painted with the effect of the line it goes with; in advanced mode each mark repaints and is emphasised on time. Changing the sub-line text removes its marks, and making it longer or shorter spreads them in proportion.
- **Texts tab (extra texts on the video):** to translate signs, notes or anything written in the video without another editor. While it is open, the line table becomes the list of texts and the waveform a timeline by layers (higher layers on top; the mouse wheel zooms). "+ Text" adds one at the playhead, on the first free layer. Each text has start, end and layer (drag its bar to change the time, or up/down to change the layer; Ctrl+M and Ctrl+F mark its start and end in this tab), position, size and rotation (drag it in the preview: the corner resizes and the circle rotates, Shift for 15° steps; the number fields fine-tune), colour, optional outline, font (the lyrics font or its own), alignment, and fade in/out. They go under the lyrics and are exported.
- **Simple text tracking:** in Texts → Tracking, "Move with points in time" keeps where the text is (position, size and rotation) at different moments; between points it moves in a straight line, and before the first and after the last it stays still. With points, moving the text in the preview or in the fields changes the point at that moment or adds one there. "◀ Point" and "Point ▶" jump between them and "Remove" deletes the one at the playhead; on the timeline they show as diamonds on the text's bar.
- **Full screen with panels:** near the bottom edge a bar shows play, time and the waveform (or the layer timeline while the Texts panel is open); "Pin bar" keeps it. Right click on the video floats any editor tab over it: drag it by its title, resize it from the corner, fold it with "–". The tab returns when you close the panel or leave full screen. Shortcuts such as Ctrl+M, Ctrl+F and Ctrl+Z work in full screen too. With two monitors, **Options → Full screen → On another monitor** opens the video on the monitor without the editor, and the editor stays free with its waveform; the right-click menu also switches monitor on the spot. By default it opens on the editor's monitor.

### Create marks

Below the mark table, a timeline shows each mark as a bar over the line's audio: drag its edges or move it to set when it starts and how long it lasts.

In **Syllables**, select the original or translation track. Their marks are independent.

- Select characters and click **Mark selection**.
- Or insert `|` boundaries in the alternate field, then create marks. Example: `shi|ning a|gain`. Removing the pipes must leave exactly the stored text, including spaces. Every nonempty part becomes a mark; disable parts you do not want to emphasize.
- **Repeat in lines** marks exact matches of the selected fragment across the same track. Existing overlapping marks are skipped; new times are estimates.

Marks must not overlap within a track. Edit relative **+Start / +End** to hold or shorten an emphasis. Double-click **Part** to play from that fragment's first real onset. Double-click **Color** for its selector. Empty color/lift/scale cells inherit the global settings; filled cells override them. Use Ctrl/Shift row selection for bulk colors or to restore global inheritance. **Expand syllable editor** opens a larger view with preview and playback.

### Timing assistance

**Estimate timings** spreads marks by text-position weights within the repaint interval. **Snap marks to audio attacks** searches for nearby amplitude increases within about ±0.18 seconds, respects order and keyframe clocks, and approximately retains each mark's duration.

Neither tool detects the voice. Drums and instruments also create attacks. Start with approximate timing, use the suggestions and verify by listening.

## Keyframes: holds and accelerations

Select a phrase and open **Keyframes**. The horizontal axis is relative seconds; the vertical axis is animation progress. Choose whether the curve drives repaint, emphasis or both.

1. Enable keyframes for the phrase.
2. Seek where a hold should begin and add a point at the playhead. Edit its progress if needed.
3. Seek to the end of the held note and use **Hold until here**, repeating the previous point's progress.
4. Add/drag further points to control the remaining progression. Double-click the graph to add a point.
5. Use **Lock time (X)** or **Lock progress (Y)** to move only the other axis.

For a repaint interval from 0 to 4 seconds:

| Relative time | Progress |
| --- | --- |
| 0.0 s | 0% (automatic) |
| 1.0 s | 40% |
| 3.0 s | 40% |
| 4.0 s | 100% (automatic) |

This reaches 40% in one second, holds for two seconds and completes the rest in the final second. Interpolation is linear, times must be distinct and progress cannot decrease. The endpoints follow **Repaint from / Until**; reset removes interior points. You can disable a curve without deleting it.

The curve is shared by both language lines, while their syllable marks remain independent. When it drives emphasis, syllable times are animation-clock times; the app maps them to playback time, including for double-click seeking. Fades, phrase visibility and audio use real time. Changing phrase duration scales its marks and points; changing the repaint interval redistributes keyframes proportionally inside that interval.

## Fonts and saved video frames

Open **Design → Font**, or type to search. Hovering a font previews it temporarily. Click or confirm to apply; Esc or leaving the popup ends audition. Audition does not change the saved project or add undo steps. Saving/export uses the confirmed font. Fonts must be installed; choose a suitable font for Japanese or other required characters.

Save preserves the playhead. Reopening restores it with playback stopped and prepares its video frame in the background. Paused seeks also update the image; stale extraction results are discarded. FFmpeg provides still extraction, with Qt's muted decoder priming as fallback. Older files without a saved playhead open at zero. Burned-in text in the background remains part of the video.

## Save, drafts and recovery

**Apply text changes** commits the Line tab's edits. Changing a text with syllable marks asks before clearing that track's marks. Direct table editing commits when the cell is confirmed.

Since 0.2.4, typing marks the project as modified. **Save** and the 20-second autosave preserve unapplied drafts from the current and other rows, separately from applied lyrics and marks. They reappear in the text boxes after reopening or recovery. The header counts pending lines. Apply them before export; the preview uses applied text. Closing with unsaved changes offers Save, Discard or Cancel.

Projects are UTF-8 `.lyric.json` files. Media are linked rather than embedded. The loader tries paths relative to the project, their saved absolute location, then a same-named file beside the project. If necessary it offers to relink missing assets. Moving a project does not install its fonts.

Each window has its own recovery file and lock. At startup, autosaves from unexpectedly closed sessions can be recovered; a live window's recovery is not offered. **Undo/redo** covers applied edits, timing and design; unapplied boxes retain their edits. Use 0.2.4 or newer when resaving projects with text drafts: older versions do not preserve that field.

## Export

- **MP4 · H.264 + AAC** is the default.
- **Same as base video** attempts its container, video codec, pixel format and bitrate and copies its first audio stream. Video is re-encoded because lyrics must be drawn into frames. Unsupported encoders/containers use the implemented compatible fallback when available, with a note after export; arbitrary combinations may still fail.
- **ProRes 4444 · lyrics only with alpha** writes a ProRes 4444 `.mov` (`yuva444p10le`) with an alpha channel: just the lyrics over a transparent background, without audio, even when the project uses a gradient, image or video background. Use it to overlay the lyrics in Vegas, Premiere, DaVinci or another editor.
- Use **Use base video resolution and FPS** as well if the output should match the video's display canvas and rate.

Resolve pending text drafts and timing issues first. Projects with fixable timing problems can be opened for correction, but cannot export until fixed. An overflow warning allows you to review text that might be clipped. Preview and export share the same text renderer; guides are not exported.

Export writes a temporary file and replaces the destination only on success. Cancel or errors preserve an existing destination. The app refuses to overwrite its source media or background image. Keep the whole Windows application folder together; FFmpeg is still an external dependency of a packaged build.

## Shortcuts

| Shortcut | Action |
| --- | --- |
| Space | Play/pause outside text editors and font search |
| Shift+Enter in a phrase text cell | Line break (↵): that line becomes two rows in the video |
| Delete in the phrase table | Delete the selected phrase (Ctrl+Z brings it back) |
| F11 / double-click the preview | Full-screen preview (Space plays or pauses, Esc closes the last floating panel, then returns); also the button next to the speed. A bar with play, time and the waveform appears near the bottom edge; right click floats any editor tab over the video |
| Ctrl+M / Ctrl+F | Mark start and advance / mark end |
| Ctrl+N / Ctrl+O | New / open project |
| Ctrl+S / Ctrl+Shift+S | Save / save as |
| Ctrl+I / Ctrl+E | Import lyrics / export video |
| Ctrl+Z / Ctrl+Y | Undo / redo |
| F1 | Quick guide |

## Language and portable settings

Spanish Windows UI selects Spanish; other system languages select English. **Options → Language** lets you pick automatic, Spanish or English, applied after restart. `LYRIC_CANDLE_LANG=es` or `en` overrides selection for diagnostics/tests.

Installed mode stores settings/recovery/logs in the user's application data location. To use portable mode, create `portable.txt` beside the executable (or `main.py`); the next start stores data in the adjacent `data/` folder. If it cannot write there, it falls back to installed storage. **Options → Open data folder** opens the actual location. The CI Windows artifact includes the marker.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Source launcher does not start | Run `scripts\windows\INSTALAR.bat` again, then `scripts\windows\DIAGNOSTICO.bat`; use 64-bit supported Python. |
| EXE fails after copying | Restore the complete extracted folder, including `_internal`; the EXE alone is insufficient. |
| Export/waveform unavailable | Verify both FFmpeg tools in `tools/` or PATH; the default encoder needs `libx264` and AAC. |
| Media missing after moving a project | Relink the file offered on open and save again. |
| Unexpected glyphs or different text width | Install the same font and ensure it includes the required characters. |
| A new text edit is absent from preview | Apply it in the Line tab; a saved draft is deliberately separate from applied text. |
| Lyrics exceed margins | Press Enter in the phrase text to break it into two rows, reduce size/margin, or divide it into separate phrases. |
| Playback/codec problem | Read the media error in the status bar and try a common codec; export and playback use different decoding paths. |
| Startup error | Inspect `Lyric-Candle-startup-error.log` in your user folder. Runtime errors use `app.log` in the data folder. |

When reporting a bug, include the version, OS, Python or packaged-build source, FFmpeg version, steps and a small reproducible project. Use synthetic or shareable media rather than personal production files.
