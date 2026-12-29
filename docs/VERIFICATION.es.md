# Verificación · 1.6.0-beta

## Sin publicar · 1.7: pantalla completa con paneles, seguimiento de textos y apertura sin esperas

15 pruebas nuevas (suite: **321**): puntos de seguimiento (línea recta entre puntos, editar o agregar el punto del momento, guardado y reparación, el render los sigue), en la ventana (activar, campos en otro momento, saltar entre puntos, quitar y deshacer, arrastrar en otro momento agrega un punto con un solo deshacer, duplicar no comparte puntos), pantalla completa (las pestañas flotan y regresan en orden, Esc cierra el último panel y luego sale, los atajos funcionan, la forma de onda pasa a la barra y vuelve, la barra aparece cerca del borde, la opción de otro monitor deja el editor libre), abrir un proyecto no espera a un ffprobe lento y ajusta el lienzo al llegar el resultado, ffmpeg nunca lee la consola, y el vigilante deja un diagnóstico si la ventana se congela. Se ejecutaron junto con i18n, textos, pantalla completa, audio aparte, video base, cambio de medio, bloques, estabilidad, keyframes y v1.3. Pendiente en Windows: confirmar que la primera apertura de un proyecto ya no se congela (si pasa, el diagnóstico dirá dónde).

## 1.6.0-beta

19 pruebas nuevas (suite: **306**): textos extra (también en la exportación con canal alfa; uno nuevo se ve de inmediato, guardado y reparación de valores inválidos, fundidos, solo en su tiempo, capa alta encima, posición y giro), la pestaña cambia lista y línea de tiempo y oculta el marcado de frases, capas libres al encimarse, escribir el texto, arrastrar en la vista previa para mover, escalar y girar (un solo paso de deshacer), mover barras de tiempo y capa, Ctrl+M/Ctrl+F marcan el texto, y sílabas en subfrases (guardado, reescalado, desplazamiento por paréntesis, marcar desde Sílabas y limpiar al cambiar el texto), y las frases fuera de margen en amarillo hasta corregirlas (por texto o por diseño), y la vista previa de fuente al pasar el mouse en Textos y Subfrases sin aplicarla. Se ejecutaron junto con i18n, bloques, alfa, v1.3, pantalla completa, keyframes, saltos de línea, cambio de medio, marcado y estabilidad.

## 1.5.0-beta

15 pruebas nuevas (suite: **287**): reglas de duración (igual, más corto con fundido, más largo rechazado, desconocido), guardado relativo del video de fondo, fundido a negro en el render, los dos flujos en la ventana (primero el audio → Diseño; primero el video → Agregar audio), «No» deja el proyecto igual, deshacer, un audio nuevo conserva el video, el aviso de video sin audio y una exportación real con audio aparte y video más corto (imagen roja al inicio, negro al final, audio completo), MP4 sin audio si se rechaza, la pregunta antes de elegir archivo y «Igual que el video base» sin el audio aparte. Se ejecutaron junto con i18n, cambio de medio, video base, escala del fondo, alfa, ProRes y fuentes sobre video. Pendiente en Windows: oír que el video y el audio van sincronizados durante la reproducción.

## 1.4.0-beta

34 pruebas nuevas llevan la suite a **272**: efectos por pista, paletas y asignación de bloques, rangos de color que se sostienen o regresan, color por selección (solo esta parte y desde aquí en adelante), subfrases (edición en línea de tiempo, las tres posiciones, líneas centradas, corrimiento de líneas, alcance y fuentes), el widget de línea de tiempo (saltar, arrastrar la bolita y arrastrar barras), la línea de tiempo de sílabas, la escala del fondo y el cambio de medio sin bloquear. Se ejecutaron junto con los módulos existentes afectados (render, marcado, keyframes, saltos de línea, ProRes, zona de texto, posiciones, i18n, tema, botones de paso, video base, pantalla completa) en Python 3.13 + PySide6 6.10.3. Pasan Ruff y la comprobación de enlaces de la documentación. La suite completa corre en CI en todas las parejas soportadas antes de publicar el release.

## 1.3.0-beta

15 pruebas nuevas llevan la suite a **238**: importar después de la última frase (sincronizadas, provisionales y desordenadas, sin tiempo restante, deshacer), el diálogo de color con su propia paleta, «marcar inicio y avanzar» cortando la frase anterior (pasada interrumpida, frase seguida, resincronizar frases ya cronometradas, fila elegida a mano, una frase anterior que empieza después, la última frase) y el clic directo en la línea de tiempo. Se ejecutaron junto con los módulos existentes afectados (marcado, destino de Ctrl+M, zoom de frase, seguimiento vinculado, botones de paso, reproducción, render, saltos de línea, i18n) en Python 3.13 + PySide6 6.10.3. Pasan Ruff y la comprobación de enlaces de la documentación. La suite completa corre en CI en todas las parejas soportadas antes de publicar el release.

## 1.2.0-beta

16 pruebas nuevas llevan la suite a **223**: saltos de línea dentro de una frase (limpieza del texto, acomodo y alineación de renglones, repintado renglón por renglón, marcas de sílabas que cruzan el salto, recuadro de la frase, tabla y campo con `|`), Shift+Enter en una celda de la tabla y Supr en la tabla de frases (también mientras se edita una celda). Se ejecutaron junto con los módulos existentes afectados (render, keyframes, marcado, correcciones de la tabla, ProRes, zona de texto, posiciones, i18n) en Python 3.13 + PySide6 6.10.3. Pasan Ruff y la comprobación de enlaces de la documentación. La suite completa corre en CI en todas las parejas soportadas antes de publicar el release.

## 1.0.1-beta

26 pruebas nuevas llevan la suite a **207**: zona de texto y herramienta de dibujo (14), posiciones nuevas de dos líneas (6), tema y campos numéricos (2) y vista previa en pantalla completa (4). Se ejecutaron junto con los módulos existentes afectados (render, controles de diseño, botones de paso, reproducción, i18n, ProRes, video base) en Python 3.13 + PySide6 6.10.3. La prueba de campos numéricos también se ejecutó con PySide6 6.12.0: falla sin el arreglo (caja de texto de 1 px) y pasa con él. Pasan Ruff y la comprobación de enlaces de la documentación. La suite completa corre en CI en todas las parejas soportadas antes de publicar el release.

## 1.0.0-beta

La suite completa pasó **181 pruebas sin omisiones** (unos 15 segundos por ejecución) con FFmpeg/ffprobe 6.1.1 en Linux y Qt sin pantalla, en tres entornos:

| Python | PySide6 | Resultado |
|---|---|---|
| 3.14.6 | 6.10.3 | 181 aprobadas |
| 3.13 | 6.8.3 | 181 aprobadas |
| 3.10.20 | 6.8.3 | 181 aprobadas |

También pasan Ruff (`ruff check .`, configurado en `pyproject.toml`) y la comprobación de enlaces de la documentación. Nuevo en esta beta: cinco pruebas de ProRes 4444 con alfa que decodifican el `.mov` exportado y comprueban transparencia, códec, perfil, formato de píxel y ausencia de audio. La división de la ventana principal se validó ejecutando la suite sin cambios sobre los nuevos módulos. El empaquetado, la instalación en Windows y la reproducción audible los cubren los jobs de Windows en CI y debes comprobarlos en tu equipo.

## Base de la Alpha 0.2.4

**146 pruebas aprobadas, sin omisiones**, ejecutando la suite completa con Python 3.12, PySide6 6.8.3 y FFmpeg/ffprobe 6.1.1 en Linux con Qt sin pantalla. Duración de la ejecución: aproximadamente 13 segundos.

Comando: `python -m unittest discover -s tests -v` (con `QT_QPA_PLATFORM=offscreen` y `LYRIC_CANDLE_LANG=es` en este entorno). En Windows puedes usar `scripts\windows\PROBAR.bat`.

## Regresiones nuevas (18 pruebas)

- Texto sin aplicar: activa el estado modificado y el aviso de cierre; cancelar conserva el texto y guardar al salir lo escribe como borrador.
- Guardar/reabrir conserva borradores de varias frases, texto vacío, saltos de línea, espacios duros y Unicode. La carga no marca falsamente el proyecto como modificado.
- Autoguardado y recuperación restituyen los borradores. Aplicar una frase conserva los demás borradores; cambios de tiempo/diseño y deshacer/rehacer no los borran.
- Exportar con texto pendiente lleva a la frase para revisarlo, sin abrir el selector de destino. El worker también rechaza proyectos guardados que todavía contienen borradores.
- Video 720×480 con SAR 32:27: fotograma pausado y salida de 854×480 sin las barras laterales que introducía la versión anterior. Se probaron MP4 y «Igual que el video base».
- Rotaciones 90°, -90° y 180°: exportación con dimensiones de visualización y posición de colores asimétricos correctas, para detectar giros repetidos o ignorados.
- Combinación de rotación y SAR: lienzo y exportación de 480×854 sin deformación ni barras añadidas.
- Relación de píxel desconocida y SAR 1:2: la imagen no se comprime ni colapsa.
- Reapertura pausada en el tiempo guardado: proporciones correctas con extracción FFmpeg y con la alternativa de Qt. Los proyectos antiguos con seguimiento del video base corrigen su lienzo.
- Compatibilidad con proyectos sin el nuevo campo de borradores y rechazo de borradores mal estructurados.

## Cobertura conservada (128 pruebas)

Se repitieron las pruebas anteriores: modelo y render, importación de letras, marcas y keyframes, vinculación de frase/tiempo, controles −/+, fuentes con hover y cancelación, restauración de video pausado, texto sin aplicar ante cambios de fila, espacios duros, historial, forma de onda, recuperación por instancia, rutas movidas, idioma inglés, guía, modo portable, icono y reproducción.

La suite incluye exportación real MP4 y AVI MPEG-4/XVID a 24000/1001 fps con audio copiado. Se revisó el registro de la ejecución completa: no hubo excepciones de Python ni pruebas omitidas. Los avisos de audio ausente, decodificación por CPU y el medio inválido creado por una prueba son esperados en este entorno.

## Pendiente en Windows

Instalación y arranque por BAT, reproducción audible, tus medios/códecs reales y la compilación opcional con PyInstaller. Este paquete incluye código fuente y lanzadores; no incluye un EXE precompilado. No se verificó salida física de audio en el entorno de pruebas.
