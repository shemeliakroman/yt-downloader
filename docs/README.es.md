# YT Downloader

<p align="center">
  <img src="../icon.png" width="110" alt="logo">
</p>

<p align="center">
  <a href="../README.md">🇬🇧 English</a> ·
  <a href="README.uk.md">🇺🇦 Українська</a> ·
  <a href="README.pl.md">🇵🇱 Polski</a> ·
  <a href="README.de.md">🇩🇪 Deutsch</a> ·
  🇪🇸 <b>Español</b> ·
  <a href="README.fr.md">🇫🇷 Français</a>
</p>

<p align="center">
  <b>Aplicación sencilla para Windows: video y audio de YouTube en un clic + biblioteca y reproductor integrados.</b><br>
  Pega un enlace → elige la calidad → Descargar → mira o escucha directamente en la app.
</p>

<p align="center">
  <a href="https://github.com/shemeliakroman/yt-downloader/releases/latest"><img src="https://img.shields.io/github/v/release/shemeliakroman/yt-downloader?label=Descargar&style=for-the-badge&color=e5383b" alt="download"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-blue?style=for-the-badge" alt="windows">
  <img src="https://img.shields.io/github/license/shemeliakroman/yt-downloader?style=for-the-badge" alt="license">
  <a href="https://ko-fi.com/romashka12"><img src="https://img.shields.io/badge/Ko--fi-Apoyar-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
</p>

<p align="center">
  <img src="screenshot.png" width="46%" alt="download tab">
  &nbsp;
  <img src="library.png" width="46%" alt="library tab">
</p>

## ✨ Características

- 🎬 **Video hasta 4K / 8K**: MP4, MKV, WEBM
- 🎵 **Solo audio**: MP3 (hasta 320 kbps), M4A, OPUS, FLAC, WAV
- 📚 **Biblioteca integrada**: todo lo descargado se añade automáticamente, y también puedes agregar y escanear cualquier carpeta; portadas, búsqueda, filtros (Todos / Video / Audio), ordenación y eliminación segura a la Papelera
- ▶️ **Reproductor integrado**:
  - **Video** — ventana oscura HTML5 independiente (pantalla completa real sin barras fijas con ocultamiento automático de controles y cursor, avance, velocidad 0.5x–2x, subtítulos, PiP, lista, atajos `Space`, `←/→`, `J/L`, `M`, `F`, `N/P`, remux automático de MKV)
  - **Audio** — mini-reproductor compacto en la parte inferior (MP3/M4A/OPUS/FLAC/WAV con búsqueda instantánea en caché RAM y volumen; sigue sonando al descargar o cambiar de pestaña)
- ⚡ **Inicio rápido**: carga del motor en segundo plano, vista previa instantánea de YouTube (oEmbed) y caché de metadatos antes de descargar (4 fragmentos en paralelo)
- ⌨️ **Atajos de teclado en cualquier distribución**: `Ctrl+V/C/X/A/Z`, `Space` (play/pausa), `Ctrl+1/2` (pestañas), `Ctrl+F` (buscar)
- 🌍 **6 idiomas de interfaz** (detección automática): Español, English, Українська, Polski, Deutsch, Français
- 📋 **Pegado automático** y **varios enlaces a la vez** (separados por espacios)
- 🖼️ **Vista previa**: portada, título, canal, duración y resolución máxima
- 📂 **Listas de reproducción**: carpeta dedicada, archivos numerados e informe preciso ante errores parciales
- 🏷️ Incrusta **portada, etiquetas y subtítulos**
- 📺 **Modo de compatibilidad** (H.264, hasta 1080p) para televisores y teléfonos antiguos
- ⏸️ Botón **Detener** seguro: elimina solo archivos `.part` incompletos
- 🔔 Avisos al finalizar (sonido, destello en barra de tareas y botones **Reproducir** / **Mostrar en carpeta**)
- 💬 Mensajes de error claros y comprensibles
- 🔄 **Actualización automática** de `yt-dlp` y avisos de nuevas versiones de la app
- 💾 Guarda todos los ajustes

## 📥 Instalación

1. Descarga **`YT-Downloader.exe`** desde el [último lanzamiento](https://github.com/shemeliakroman/yt-downloader/releases/latest).
2. Ejecútalo — no requiere instalación.
3. Componentes para todas las funciones:
   - **FFmpeg** — necesario para convertir audio (MP3, M4A, OPUS, FLAC, WAV), el reproductor de audio integrado, unir video y audio, generar miniaturas y calidad superior a 720p. Sin él, el modo Audio está bloqueado y el video se descarga hasta ~720p.
   - **Deno** — requerido por YouTube para ofrecer todos los formatos y alta resolución.
   Si falta alguno, aparecerá el botón **Instalar** abajo (`winget`), o instálalo manualmente:
   ```powershell
   winget install Gyan.FFmpeg DenoLand.Deno
   ```

> [!NOTE]
> El archivo `.exe` no está firmado con un certificado digital de pago, por lo que Windows puede mostrar una advertencia. Descárgalo solo desde la página oficial de [Releases](https://github.com/shemeliakroman/yt-downloader/releases/latest); el código fuente es abierto y puedes [compilarlo tú mismo](#-compilar-desde-el-código).

## ☕ Apoyar al autor

Si la aplicación te resulta útil, puedes invitarle un café al autor en [Ko-fi](https://ko-fi.com/romashka12) ❤️

## 🛠️ Compilar desde el código

Requiere Python 3.10+.

```powershell
git clone https://github.com/shemeliakroman/yt-downloader.git
cd yt-downloader
pip install -r requirements.txt
python yt_downloader.py        # ejecutar sin compilar
.\build.bat                    # compilar dist\YT-Downloader.exe
```

El icono se genera con `make_icon.py`. Las versiones se compilan automáticamente en GitHub Actions al subir un tag `v*`.

## ⚖️ Aviso legal

Esta aplicación está pensada para **uso personal**: guardar tus propios videos, contenido con licencias libres (Creative Commons, etc.) o material para el que tengas permiso. Respeta los [Términos de servicio de YouTube](https://www.youtube.com/t/terms) y las leyes de derechos de autor de tu país. El autor no se responsabiliza del uso que se le dé.

Tecnologías utilizadas: [yt-dlp](https://github.com/yt-dlp/yt-dlp), [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter), [FFmpeg](https://ffmpeg.org), [Deno](https://deno.com).

## 📄 Licencia

[MIT](../LICENSE) © 2026 Shemeliak Roman
