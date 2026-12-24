# YT Downloader

<p align="center">
  <img src="../icon.png" width="110" alt="logo">
</p>

<p align="center">
  <a href="../README.md">🇬🇧 English</a> ·
  <a href="README.uk.md">🇺🇦 Українська</a> ·
  <a href="README.pl.md">🇵🇱 Polski</a> ·
  🇩🇪 <b>Deutsch</b> ·
  <a href="README.es.md">🇪🇸 Español</a> ·
  <a href="README.fr.md">🇫🇷 Français</a>
</p>

<p align="center">
  <b>Einfache Windows-App für YouTube-Videos &amp; Audio mit einem Klick — mit integrierter Bibliothek und Player.</b><br>
  Link einfügen → Qualität wählen → Herunterladen → direkt in der App ansehen oder anhören.
</p>

<p align="center">
  <a href="https://github.com/shemeliakroman/yt-downloader/releases/latest"><img src="https://img.shields.io/github/v/release/shemeliakroman/yt-downloader?label=Herunterladen&style=for-the-badge&color=e5383b" alt="download"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-blue?style=for-the-badge" alt="windows">
  <img src="https://img.shields.io/github/license/shemeliakroman/yt-downloader?style=for-the-badge" alt="license">
  <a href="https://ko-fi.com/romashka12"><img src="https://img.shields.io/badge/Ko--fi-Spenden-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
</p>

<p align="center">
  <img src="screenshot.png" width="46%" alt="download tab">
  &nbsp;
  <img src="library.png" width="46%" alt="library tab">
</p>

## ✨ Funktionen

- 🎬 **Video bis 4K / 8K**: MP4, MKV, WEBM
- 🎵 **Nur Audio**: MP3 (bis 320 kbps), M4A, OPUS, FLAC, WAV
- 📚 **Integrierte Bibliothek**: Alle Downloads erscheinen automatisch, außerdem lassen sich beliebige Ordner hinzufügen und scannen; Cover, Suche, Filter (Alle / Video / Audio), Sortierung und sicheres Löschen in den Papierkorb
- ▶️ **Integrierter Player**:
  - **Video** — separates dunkles HTML5-Player-Fenster (echter Vollbildmodus ohne störende Leisten mit automatischem Ausblenden von Steuerung &amp; Mauszeiger, Spulen, Tempo 0.5x–2x, Untertitel, PiP, Playlist, Tastenkürzel `Space`, `←/→`, `J/L`, `M`, `F`, `N/P`, automatischer MKV-Remux)
  - **Audio** — kompakter Mini-Player unten in der App (MP3/M4A/OPUS/FLAC/WAV mit verzögerungsfreiem Spulen aus dem RAM-Cache &amp; Lautstärke, läuft auch beim Download und Tab-Wechsel weiter)
- ⚡ **Schneller Start**: Laden der Engine im Hintergrund, sofortige YouTube-Vorschau (oEmbed) und Metadaten-Cache vor dem Download (4 parallele Fragmente)
- ⌨️ **Tastenkürzel auf jedem Tastaturlayout**: `Ctrl+V/C/X/A/Z`, `Space` (Play/Pause), `Ctrl+1/2` (Tabs), `Ctrl+F` (Suche)
- 🌍 **6 Sprachen** (automatisch erkannt): Deutsch, English, Українська, Polski, Español, Français
- 📋 **Automatisches Einfügen** &amp; **mehrere Links gleichzeitig** (durch Leerzeichen getrennt)
- 🖼️ **Vorschau**: Cover, Titel, Kanal, Dauer und maximale Auflösung
- 📂 **Playlists**: eigener Ordner, nummerierte Dateien und ehrlicher Bericht bei Teilfehlern
- 🏷️ Bettet **Cover, Metadaten-Tags &amp; Untertitel** ein
- 📺 **Kompatibilitätsmodus** (H.264, bis 1080p) für ältere Fernseher und Smartphones
- ⏸️ Sicherer **Stopp**-Button entfernt nur unvollständige `.part`-Dateien
- 🔔 Abschluss-Benachrichtigung (Ton, Blinken in der Taskleiste, Buttons **Abspielen** / **Im Ordner zeigen**)
- 💬 Verständliche Fehlermeldungen
- 🔄 **Auto-Update** der Download-Engine (`yt-dlp`) und Hinweise auf neue App-Versionen
- 💾 Speichert alle Einstellungen

## 📥 Installation

1. Lade **`YT-Downloader.exe`** aus dem [neuesten Release](https://github.com/shemeliakroman/yt-downloader/releases/latest) herunter.
2. Starte die Datei — keine Installation nötig.
3. Komponenten für den vollen Funktionsumfang:
   - **FFmpeg** — für Audiokonvertierung (MP3, M4A, OPUS, FLAC, WAV), den internen Audio-Player, das Zusammenführen von Video &amp; Audio, Thumbnails und Qualität über 720p. Ohne FFmpeg ist der Audio-Modus gesperrt und Videos werden als fertige Datei bis ~720p geladen.
   - **Deno** — wird von YouTube für alle Formate und hohe Auflösungen benötigt.
   Falls etwas fehlt, erscheint unten der Button **Installieren** (`winget`), oder manuell:
   ```powershell
   winget install Gyan.FFmpeg DenoLand.Deno
   ```

> [!NOTE]
> Die `.exe` besitzt kein kostenpflichtiges digitales Zertifikat, daher kann Windows eine Warnung anzeigen. Lade die App nur von der offiziellen [Releases](https://github.com/shemeliakroman/yt-downloader/releases/latest)-Seite herunter; der Quellcode ist offen und du kannst die Datei auch [selbst kompilieren](#-aus-dem-quellcode-bauen).

## ☕ Autor unterstützen

Wenn dir die App gefällt, kannst du dem Autor auf [Ko-fi](https://ko-fi.com/romashka12) einen Kaffee spendieren ❤️

## 🛠️ Aus dem Quellcode bauen

Benötigt Python 3.10+.

```powershell
git clone https://github.com/shemeliakroman/yt-downloader.git
cd yt-downloader
pip install -r requirements.txt
python yt_downloader.py        # ohne Build starten
.\build.bat                    # dist\YT-Downloader.exe bauen
```

Das Icon wird mit `make_icon.py` erzeugt. Releases werden automatisch über GitHub Actions beim Push eines `v*`-Tags gebaut.

## ⚖️ Haftungsausschluss

Diese App ist für den **privaten Gebrauch** gedacht: zum Speichern eigener Videos, frei lizenzierter Inhalte (Creative Commons usw.) oder Materialien, für die du eine Erlaubnis hast. Beachte die [Nutzungsbedingungen von YouTube](https://www.youtube.com/t/terms) und das Urheberrecht deines Landes. Der Autor übernimmt keine Haftung für die Nutzung der App.

Basiert auf: [yt-dlp](https://github.com/yt-dlp/yt-dlp), [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter), [FFmpeg](https://ffmpeg.org), [Deno](https://deno.com).

## 📄 Lizenz

[MIT](../LICENSE) © 2026 Shemeliak Roman
