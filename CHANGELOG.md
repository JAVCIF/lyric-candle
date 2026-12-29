# Changelog / Cambios

[English overview](README.md) · [Resumen en español](README.es.md)

## Sin publicar / Unreleased

**English:** *Full screen with floating panels*: a bar with play, time and the waveform (or the layer timeline of Texts) appears near the bottom edge, and a right click floats any editor tab over the video; shortcuts work there too. With two monitors it can open on the other one (Options → Full screen), leaving the editor free. *Simple text tracking*: tracking points keep position, size and rotation of an extra text at moments, moving in a straight line between them; dragging the text at another moment adds a point. *Opening a project no longer waits on ffprobe*: the media is read in the background (the first run of ffprobe after starting Windows could freeze the window), ffmpeg never polls the console, and if the window freezes anyway a report with where it got stuck is saved and shown on the next start.

**Español:** *Pantalla completa con paneles flotantes*: al acercar el mouse abajo aparece una barra con reproducir, el tiempo y la forma de onda (o la línea de tiempo por capas de Textos), y con clic derecho cualquier pestaña del editor flota sobre el video; los atajos también funcionan ahí. Con dos monitores puede abrirse en el otro (Opciones → Pantalla completa) y dejar el editor libre. *Seguimiento simple de textos*: puntos en el tiempo guardan posición, tamaño y giro de un texto extra, que avanza en línea recta entre ellos; arrastrar el texto en otro momento agrega un punto. *Abrir un proyecto ya no espera a ffprobe*: el medio se lee en segundo plano (la primera ejecución de ffprobe tras encender Windows podía congelar la ventana), ffmpeg ya no consulta la consola, y si aun así la ventana se congela se guarda un diagnóstico de dónde se trabó y se avisa al abrir de nuevo.

## 1.6.0-beta — 2026-12-16

**English:** *Texts tab* for signs and notes written in the video: its own list and a timeline by layers replace the line table and the waveform while it is open; each text has time, layer, position, size and rotation (dragged in the preview, with number fields to fine-tune), colour, optional outline, font (the lyrics font or its own), alignment and fades, and it is exported with the video. *Syllables on sub-lines*: marked in Syllables like a line and painted with the effect of the line they go with. Lines past the video margins turn yellow in the table until they fit. The font lists of Texts and Sub-lines preview the hovered font, as in Design.

**Español:** *Pestaña Textos* para carteles y notas escritos en el video: mientras está abierta, su lista y una línea de tiempo por capas reemplazan la tabla de frases y la forma de onda; cada texto tiene tiempo, capa, posición, tamaño y giro (se arrastran en la vista previa, con campos numéricos para afinar), color, contorno opcional, fuente (la de la letra o una propia), alineación y fundidos, y sale en la exportación. *Sílabas en subfrases*: se marcan en Sílabas como una frase y se pintan con el efecto de la línea a la que acompañan. Las frases que se salen de los márgenes del video se marcan en amarillo en la tabla hasta que quepan. Las listas de fuentes de Textos y Subfrases muestran la fuente al pasar el mouse, como en Diseño.

## 1.5.0-beta — 2026-12-06

**English:** *Separate audio and background video*, for openings whose audio comes apart. Audio first: **Design → Choose background video**. Video first: **Add audio** above the waveform. The audio sets the length; a shorter video asks whether to fade the rest to black, a longer one is refused (half a second of difference counts as the same length). The preview plays the video in sync with the audio. MP4 export asks whether to include the audio; "Same as base video" exports the video as it is, without the separate audio. And a video without sound now says to use Add audio instead of showing an FFmpeg error.

**Español:** *Audio y video de fondo por separado*, para openings con el audio aparte. Primero el audio: **Diseño → Elegir video de fondo**. Primero el video: **Agregar audio** sobre la forma de onda. El audio manda en la duración; si el video dura menos, pregunta si dejar lo que sobra con fundido a negro, y si dura más no se acepta (medio segundo de diferencia cuenta como la misma duración). La vista previa reproduce el video sincronizado con el audio. Exportar en MP4 pregunta si incluir el audio; «Igual que el video base» exporta el video tal cual, sin el audio aparte. Y un video sin sonido ahora indica usar Agregar audio en vez de mostrar un error de FFmpeg.

## 1.4.0-beta — 2026-12-01

**English:** *Per-track effects* (Effects → Applies to: Global or Per track, with separate mode, repaint, emphasis and fades for the original and the translation). New *Palettes* tab: named colour sets (fill, repaint, outline, width, emphasis) assigned to a line or a range of lines, with a "Block" column in the table; a timeline of the selected line where Start here / End here create colour ranges that hold until the line ends (or return at the range end, optional; hard cut or blend); and *Colour by selection*: selected letters in a palette, only that part or from there on (the rest of the line and the following lines until a line with its own block). New *Sub-lines* tab: backing vocals as draggable bars next to their line's bar, with their own timing and text; each part sits by its own line, Automatic or both below / both above (moving the line in that phrase when there is no room), always outside centred stacked lines; each sub-line goes with the original, the translation or both, and may use its own font (or a general sub-line font). The syllable marks also show as draggable bars over the line's audio, and every timeline's ball can be dragged to scrub. The Effects tab is now the last one. Switching projects or media no longer blocks the window while the previous waveform finishes, and a paused-frame warm-up is cancelled before the source changes (it could freeze or close the app). *Background scale* in Design: **Fit** (whole picture with bars of the base colour, as before), **Fill** (covers the canvas keeping the aspect ratio and cropping the edges) or **Stretch**. It applies to background images and to the media video background; projects from 1.3 keep Fit.

**Español:** *Efectos por pista* (Efectos → Aplicación: Global o Por pista, con modo, repintado, énfasis y fundidos separados para original y traducción). Pestaña nueva *Paletas*: juegos de colores con nombre (relleno, repintado, contorno, grosor, énfasis) asignados a una frase o a un rango de frases, con columna «Bloque» en la tabla; una línea de tiempo de la frase seleccionada donde «Inicio aquí» / «Fin aquí» crean rangos de color que se sostienen hasta que termina la frase (o regresan al terminar el rango, opcional; corte seco o fundido); y *Color por selección*: letras seleccionadas en una paleta, solo esa parte o desde ahí en adelante (el resto de la línea y las frases siguientes hasta una frase con bloque propio). Pestaña nueva *Subfrases*: voces de fondo como barras arrastrables junto a la barra de su frase, con tiempos y texto propios; cada parte va junto a su línea, en Automática o ambas debajo / ambas encima (recorriendo la línea en esa frase si no hay espacio), y siempre por fuera en líneas centradas apiladas; cada subfrase acompaña al original, a la traducción o a ambas, y puede usar su propia fuente (o una general para subfrases). Las marcas de sílabas también se ven como barras arrastrables sobre el audio de la frase, y la bolita de cada línea de tiempo se puede arrastrar. La pestaña Efectos pasa al final. Cambiar de proyecto o de medio ya no bloquea la ventana mientras termina la forma de onda anterior, y la preparación del fotograma en pausa se cancela antes de cambiar de fuente (podía congelar o cerrar la app). *Escala del fondo* en Diseño: **Ajustar** (imagen completa con franjas del color base, como antes), **Rellenar** (cubre el lienzo conservando la proporción y recortando los bordes) o **Estirar**. Aplica a imágenes de fondo y al video del medio como fondo; los proyectos de la 1.3 siguen en Ajustar.

## 1.3.0-beta — 2026-11-29

**English:** «Mark start and advance» is the smooth path: whenever Ctrl+M starts a line, the previous line is cut at that exact point if its block ran past it (imported lengths in long songs, an interrupted sequence), instead of overlapping. With Link line ↔ time, Ctrl+M inside the line you just started now starts the next one instead of moving that line later; lines timed earlier are still marked again, so re-sync passes keep working, and a row picked by hand counts for one mark. Importing without «Replace» adds the new lines after the last one, starting where the last synced line ends (trailing provisional lines are spread again with them). The colour picker no longer takes the chosen colour as its background. A click on the playback timeline jumps exactly there.

**Español:** «Marcar inicio y avanzar» es el camino fluido: cada vez que Ctrl+M inicia una frase, la anterior se corta en ese punto exacto si su bloque se pasaba (duraciones importadas en canciones largas, una secuencia interrumpida), en vez de encimarse. Con Vincular frase ↔ tiempo, Ctrl+M dentro de la frase que acabas de iniciar ahora inicia la siguiente en lugar de recorrerla; las frases sincronizadas antes se siguen volviendo a marcar, así que resincronizar sigue funcionando, y una fila elegida a mano cuenta para una marca. Importar sin «Reemplazar» agrega las frases nuevas después de la última, empezando donde termina la última frase sincronizada (las provisionales del final se reparten de nuevo con ellas). El selector de color ya no se pinta del color elegido. Un clic en la línea de tiempo del reproductor salta exactamente ahí.

## 1.2.0-beta — 2026-11-28

**English:** line breaks inside a phrase. Press Enter in the Original or Translation box and that line becomes two (or more) rows in the video, aligned to its side, so a long Spanish or Japanese line no longer needs a separate phrase. The plain repaint sweeps row after row, syllable marks may cross the break, and the margin warning measures the widest row and the whole block. The phrase table and the `|` syllable field show the break as ↵; Shift+Enter adds one while editing a table cell. Delete in the phrase table removes the selected phrase (undoable).

**Español:** saltos de línea dentro de una frase. Pulsa Enter en el recuadro Original o Traducción y esa línea pasa a dos (o más) renglones en el video, alineados a su lado, así una línea larga en español o japonés ya no necesita una frase aparte. El repintado simple recorre renglón tras renglón, las marcas de sílabas pueden cruzar el salto y el aviso de márgenes mide el renglón más ancho y el bloque completo. La tabla de frases y el campo de sílabas con `|` muestran el salto como ↵; Shift+Enter agrega uno al editar una celda de la tabla. Supr en la tabla de frases borra la frase seleccionada (se puede deshacer).

## 1.0.1-beta — 2026-10-31

**English:** rectangular text area. Design → Text area sets the margin of each side, or **Draw on the preview** lets you drag the rectangle the lyrics are laid out in (Esc cancels; **Use the whole canvas** resets it). Alignment, centring and the margin warning follow that area, which also checks the lines fit in its height. New two-line positions: left on top · right below, right on top · left below, and Center · top / bottom (both lines centred but kept at the top and bottom of the area). Full-screen preview: the button next to the speed, F11 or a double click; Space plays or pauses and Esc returns. Projects from 1.0.0 open unchanged. Numeric fields place their text box themselves: with Qt 6.12 it collapsed to 1 px and the numbers disappeared. The app also always uses Qt's Fusion style with its own dark palette, so Windows 11's native style no longer colours selections with the system accent.

**Español:** zona de texto rectangular. Diseño → Zona de texto define el margen de cada lado, o **Dibujar en la vista previa** permite arrastrar el rectángulo donde se acomoda la letra (Esc cancela; **Usar todo el lienzo** lo restablece). La alineación, el centrado y el aviso de márgenes siguen esa zona, que además comprueba que las líneas quepan a lo alto. Posiciones nuevas para dos líneas: izquierda arriba · derecha abajo, derecha arriba · izquierda abajo, y Centro · arriba / abajo (las dos centradas pero separadas arriba y abajo de la zona). Vista previa en pantalla completa: el botón junto a la velocidad, F11 o doble clic; Espacio reproduce o pausa y Esc vuelve. Los proyectos de la 1.0.0 abren igual. Los campos numéricos acomodan su caja de texto por su cuenta: con Qt 6.12 quedaba de 1 px y los números desaparecían. Además la app usa siempre el estilo Fusion de Qt con su propia paleta oscura, así el estilo nativo de Windows 11 ya no pinta las selecciones con el color de acento del sistema.

## 1.0.0-beta — 2026-10-20

**English:** first beta. Export only the lyrics as ProRes 4444 with an alpha channel. PySide6 `>=6.8,<6.11` adds Python 3.14 support (tested on 3.10, 3.13 and 3.14). The main window is split into responsibility modules without behaviour changes; the repository root is tidied (notes in `docs/releases/`, guides in `docs/`, launchers in `scripts\windows\`); `pyproject.toml` and Ruff join CI, which also tests Python 3.14 and the oldest supported pair. 181 tests.

**Español:** primera beta. Exportar solo la letra en ProRes 4444 con canal alfa. PySide6 `>=6.8,<6.11` agrega Python 3.14 (probado en 3.10, 3.13 y 3.14). La ventana principal se divide en módulos por responsabilidad sin cambios de comportamiento; la raíz del repositorio se ordena (notas en `docs/releases/`, guías en `docs/`, lanzadores en `scripts\windows\`); `pyproject.toml` y Ruff se suman a CI, que además prueba Python 3.14 y la pareja más antigua soportada. 181 pruebas.

## 0.2.6-alpha — 2026-10-20

**English:** Ctrl+M always changes the line on screen: outside a marking sequence it uses the selected row, also when Link line ↔ time selected it. A ▶ marks the Ctrl+M target and every mark is confirmed in the status bar. Imported and new lines keep provisional times (dimmed, saved in the project) that automatic following ignores, so the first pass with linking enabled no longer jumps ahead. The target has one source shared by ▶ and Ctrl+M (no hidden target after opening/recovering a project), hand-picked provisional rows stay selected during playback, and a zoomed mark on the placeholder time confirms it. Each zoomed Ctrl+M/Ctrl+F is its own undo step. Undo/redo restore the marking sequence, deleting rows keeps it on the same phrases, and holding Ctrl+M/Ctrl+F no longer repeats. Repeated final Ctrl+F corrections keep the sequence closed. Twenty-two regression tests.

**Español:** Ctrl+M siempre cambia la frase en pantalla: fuera de una secuencia usa la fila seleccionada, también si la eligió «Vincular frase ↔ tiempo». Una ▶ marca el destino de Ctrl+M y cada marca se confirma en la barra de estado. La letra importada y las frases nuevas conservan tiempos provisionales (atenuados y guardados en el proyecto) que el seguimiento automático ignora, así la primera pasada con vinculación ya no salta. El destino tiene una sola fuente compartida por ▶ y Ctrl+M (sin destino oculto tras abrir o recuperar un proyecto), las filas provisionales elegidas a mano se conservan al reproducir y marcar con zoom el tiempo provisional lo confirma. Cada Ctrl+M/Ctrl+F con zoom es su propio paso de deshacer. Deshacer/rehacer restauran la secuencia de marcado, borrar filas la mantiene en las mismas frases y mantener pulsado Ctrl+M/Ctrl+F ya no repite. Repetir Ctrl+F al corregir el final conserva la secuencia cerrada. Veintidós regresiones.

## 0.2.5-alpha — 2026-10-20

**English:** fix start/end marking in Zoom line so only the selected phrase changes. Keep selection during zoomed seeking/playback; preserve the opposite boundary and undo/redo. Add eight regression tests. Adopt MIT and publish Windows portable ZIP and per-user installer with checksums, bilingual notes and automatic package smoke checks.

**Español:** corregir el marcado de inicio/final con Zoom frase para modificar solo la frase seleccionada. Mantener selección al buscar/reproducir con zoom, conservar el otro límite y deshacer/rehacer. Agregar ocho regresiones. Adoptar MIT y publicar portable ZIP e instalador por usuario con SHA-256, notas bilingües y comprobación automática de paquetes.

## 0.2.4-alpha — 2026-10-20

### English

- Preserve unapplied text from the current and other lines in saved projects and autosaves; restore drafts after reopening or recovery.
- Mark typed changes as unsaved, show a pending-text counter and require applying drafts before export.
- Normalize non-square pixels before paused-frame extraction and video export; handle missing SAR and narrow pixels.
- Read 90°/180°/270° rotation when adopting video dimensions; refresh a tracked canvas when opening older projects.
- Add 18 regression tests; the complete 146-test baseline passed on Linux with real exports.
- Prepare the public repository with English/Spanish documentation, synthetic demos, CI and Windows packaging.
- Release the player's media source on close so closed windows do not retain Windows file locks. Use native Windows fonts and current FFmpeg frame-sync options in cross-platform tests.

### Español

- Conservar los borradores de la frase actual y otras filas al guardar y autoguardar; recuperarlos al reabrir o restaurar la sesión.
- Marcar el texto escrito como cambio sin guardar, mostrar pendientes y pedir aplicarlos antes de exportar.
- Normalizar píxeles no cuadrados en el fotograma pausado y la exportación; contemplar SAR ausente y píxeles estrechos.
- Interpretar la rotación de 90°/180°/270° al adoptar resolución y actualizar lienzos vinculados de proyectos anteriores.
- Agregar 18 regresiones; la base completa de 146 pruebas pasó en Linux con exportaciones reales.
- Preparar el repositorio público con documentación bilingüe, demos sintéticas, CI y empaquetado para Windows.
- Liberar el medio del reproductor al cerrar para evitar bloqueos de archivos en Windows. Usar las fuentes nativas y opciones vigentes de sincronización FFmpeg en las pruebas multiplataforma.

## 0.2.3-alpha

**English:** improve sequential phrase marking, text drafts between rows, non-breaking spaces, syllable timing, grouped undo, waveform peaks, recovery per window, moved-media lookup, base-video canvas/export, keyframe axis locks, branding, UI language and portable settings.

**Español:** mejorar marcado consecutivo, borradores entre filas, espacios duros, tiempos de sílabas, deshacer agrupado, picos de onda, recuperación por ventana, búsqueda de medios movidos, lienzo/exportación del video base, bloqueos de ejes, identidad visual, idioma y ajustes portables.

## Earlier alphas / Alphas anteriores

| Version | English | Español |
| --- | --- | --- |
| 0.2.2 | Explicit −/+ numeric buttons | Botones numéricos −/+ explícitos |
| 0.2.1 | Font hover preview and paused saved-video frame | Prueba de fuentes y fotograma guardado en pausa |
| 0.2 | Linked phrase/time selection and animation keyframes | Selección vinculada y keyframes de animación |
| 0.1.x | Initial editor, paired TXT input, syllable marks and MP4 export | Editor inicial, TXT emparejado, marcas y exportación MP4 |

Detailed historical notes live in `docs/releases/` (0.2.4 and earlier in Spanish). / Las notas históricas detalladas están en `docs/releases/`.
