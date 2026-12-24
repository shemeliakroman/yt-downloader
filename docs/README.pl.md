# YT Downloader

<p align="center">
  <img src="../icon.png" width="110" alt="logo">
</p>

<p align="center">
  <a href="../README.md">🇬🇧 English</a> ·
  <a href="README.uk.md">🇺🇦 Українська</a> ·
  🇵🇱 <b>Polski</b> ·
  <a href="README.de.md">🇩🇪 Deutsch</a> ·
  <a href="README.es.md">🇪🇸 Español</a> ·
  <a href="README.fr.md">🇫🇷 Français</a>
</p>

<p align="center">
  <b>Prosta aplikacja dla Windows: wideo i muzyka z YouTube jednym kliknięciem + wbudowana biblioteka i odtwarzacz.</b><br>
  Wklej link → wybierz jakość → Pobierz → oglądaj lub słuchaj bezpośrednio w programie.
</p>

<p align="center">
  <a href="https://github.com/shemeliakroman/yt-downloader/releases/latest"><img src="https://img.shields.io/github/v/release/shemeliakroman/yt-downloader?label=Pobierz&style=for-the-badge&color=e5383b" alt="download"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-blue?style=for-the-badge" alt="windows">
  <img src="https://img.shields.io/github/license/shemeliakroman/yt-downloader?style=for-the-badge" alt="license">
  <a href="https://ko-fi.com/romashka12"><img src="https://img.shields.io/badge/Ko--fi-Wesprzyj-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
</p>

<p align="center">
  <img src="screenshot.png" width="46%" alt="download tab">
  &nbsp;
  <img src="library.png" width="46%" alt="library tab">
</p>

## ✨ Funkcje

- 🎬 **Wideo do 4K / 8K**: MP4, MKV, WEBM
- 🎵 **Tylko audio**: MP3 (do 320 kbps), M4A, OPUS, FLAC, WAV
- 📚 **Wbudowana biblioteka**: pobrane pliki trafiają tu automatycznie, możesz też dodać i przeskanować dowolny folder; okładki, wyszukiwarka, filtry (Wszystkie / Wideo / Audio), sortowanie i bezpieczne usuwanie do Kosza
- ▶️ **Wbudowany odtwarzacz**:
  - **Wideo** — osobne ciemne okno odtwarzacza (pełny ekran bez stałych pasków z automatycznym ukrywaniem paneli i kursora, przewijanie, prędkość 0.5x–2x, napisy, PiP, playlista, skróty `Space`, `←/→`, `J/L`, `M`, `F`, `N/P`, automatyczny remux MKV w locie)
  - **Audio** — kompaktowy mini-odtwarzacz na dole aplikacji (MP3/M4A/OPUS/FLAC/WAV z natychmiastowym przewijaniem z pamięci RAM i regulacją głośności, działa podczas pobierania i przełączania kart)
- ⚡ **Szybki start**: ładowanie silnika w tle, natychmiastowy podgląd YouTube (oEmbed) oraz pamięć podręczna metadanych przed pobieraniem (4 równoległe wątki)
- ⌨️ **Skróty klawiszowe w każdym układzie klawiatury**: `Ctrl+V/C/X/A/Z`, `Space` (play/pauza), `Ctrl+1/2` (karty), `Ctrl+F` (szukaj w bibliotece)
- 🌍 **6 języków interfejsu** (wykrywany automatycznie): Polski, English, Українська, Deutsch, Español, Français
- 📋 **Automatyczne wklejanie** i **wiele linków naraz** (oddzielonych spacją)
- 🖼️ **Podgląd**: okładka, tytuł, kanał, czas trwania i maksymalna jakość
- 📂 **Playlisty**: osobny folder, ponumerowane pliki i uczciwy raport przy częściowych błędach
- 🏷️ Osadza **okładkę, tagi i napisy**
- 📺 **Tryb zgodności** (H.264, do 1080p) dla starszych telewizorów i telefonów
- ⏸️ Bezpieczny przycisk **Stop** usuwa tylko niedokończone pliki `.part`
- 🔔 Powiadomienia po zakończeniu (dźwięk, podświetlenie okna i przyciski **Odtwórz** / **Pokaż w folderze**)
- 💬 Czytelne komunikaty o błędach
- 🔄 **Automatyczna aktualizacja** silnika (`yt-dlp`) i powiadomienia o nowych wersjach aplikacji
- 💾 Zapamiętuje wszystkie ustawienia

## 📥 Instalacja

1. Pobierz **`YT-Downloader.exe`** z [najnowszego wydania](https://github.com/shemeliakroman/yt-downloader/releases/latest).
2. Uruchom — instalator nie jest potrzebny.
3. Składniki wymagane do pełnej funkcjonalności:
   - **FFmpeg** — potrzebny do konwersji audio (MP3, M4A, OPUS, FLAC, WAV), wbudowanego odtwarzacza audio, łączenia obrazu z dźwiękiem, tworzenia miniaturek i jakości powyżej 720p. Bez niego tryb Audio jest zablokowany, a wideo pobiera się jako gotowy plik do ~720p.
   - **Deno** — wymagane przez YouTube do udostępnienia wszystkich formatów i wysokiej jakości.
   Jeśli czegoś brakuje, na dole okna pojawi się przycisk **Zainstaluj** (`winget`), albo zainstaluj ręcznie:
   ```powershell
   winget install Gyan.FFmpeg DenoLand.Deno
   ```

> [!NOTE]
> Plik `.exe` nie posiada płatnego podpisu cyfrowego, więc Windows może wyświetlić ostrzeżenie. Pobieraj program wyłącznie z oficjalnej strony [Releases](https://github.com/shemeliakroman/yt-downloader/releases/latest); kod źródłowy jest otwarty i możesz [skompilować exe samodzielnie](#-kompilacja-ze-źródła).

## ☕ Wesprzyj autora

Jeśli aplikacja okazała się przydatna — możesz postawić autorowi kawę na [Ko-fi](https://ko-fi.com/romashka12) ❤️

## 🛠️ Kompilacja ze źródła

Wymagany Python 3.10+.

```powershell
git clone https://github.com/shemeliakroman/yt-downloader.git
cd yt-downloader
pip install -r requirements.txt
python yt_downloader.py        # uruchom bez kompilacji
.\build.bat                    # zbuduj dist\YT-Downloader.exe
```

Ikona generowana jest przez `make_icon.py`. Wydania budują się automatycznie przez GitHub Actions po wypchnięciu tagu `v*`.

## ⚖️ Zastrzeżenie prawne

Program przeznaczony jest wyłącznie do **użytku osobistego**: zapisywania własnych filmów, treści na wolnych licencjach (Creative Commons itp.) lub materiałów, do których masz uprawnienia. Przestrzegaj [Warunków korzystania z YouTube](https://www.youtube.com/t/terms) oraz prawa autorskiego swojego kraju. Autor nie ponosi odpowiedzialności za sposób użycia aplikacji.

Napędzane przez: [yt-dlp](https://github.com/yt-dlp/yt-dlp), [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter), [FFmpeg](https://ffmpeg.org), [Deno](https://deno.com).

## 📄 Licencja

[MIT](../LICENSE) © 2026 Shemeliak Roman
