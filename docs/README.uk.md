# YT Downloader

<p align="center">
  <img src="../icon.png" width="110" alt="logo">
</p>

<p align="center">
  <a href="../README.md">🇬🇧 English</a> ·
  🇺🇦 <b>Українська</b> ·
  <a href="README.pl.md">🇵🇱 Polski</a> ·
  <a href="README.de.md">🇩🇪 Deutsch</a> ·
  <a href="README.es.md">🇪🇸 Español</a> ·
  <a href="README.fr.md">🇫🇷 Français</a>
</p>

<p align="center">
  <b>Проста програма для Windows: відео та музика з YouTube в один клік + вбудована бібліотека й плеєр.</b><br>
  Встав посилання → обери якість → «Скачати» → дивись або слухай прямо в програмі.
</p>

<p align="center">
  <a href="https://github.com/shemeliakroman/yt-downloader/releases/latest"><img src="https://img.shields.io/github/v/release/shemeliakroman/yt-downloader?label=%D0%97%D0%B0%D0%B2%D0%B0%D0%BD%D1%82%D0%B0%D0%B6%D0%B8%D1%82%D0%B8&style=for-the-badge&color=e5383b" alt="download"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-blue?style=for-the-badge" alt="windows">
  <img src="https://img.shields.io/github/license/shemeliakroman/yt-downloader?style=for-the-badge" alt="license">
  <a href="https://ko-fi.com/romashka12"><img src="https://img.shields.io/badge/Ko--fi-%D0%9F%D1%96%D0%B4%D1%82%D1%80%D0%B8%D0%BC%D0%B0%D1%82%D0%B8-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
</p>

<p align="center">
  <img src="screenshot.png" width="46%" alt="download tab">
  &nbsp;
  <img src="library.png" width="46%" alt="library tab">
</p>

## ✨ Можливості

- 🎬 **Відео до 4K / 8K**: MP4, MKV, WEBM
- 🎵 **Тільки аудіо**: MP3 (до 320 kbps), M4A, OPUS, FLAC, WAV
- 📚 **Вбудована бібліотека**: усе завантажене потрапляє туди автоматично, можна додати й просканувати будь-яку папку; обкладинки, пошук, фільтри (Усі / Відео / Аудіо), сортування, безпечне видалення у Кошик
- ▶️ **Вбудований плеєр**:
  - **Відео** — окреме темне вікно плеєра (справжній повний екран без постійних панелей із автоприховуванням та курсора, перемотка, швидкість 0.5x–2x, субтитри, PiP, плейлист, гарячі клавіші `Space`, `←/→`, `J/L`, `M`, `F`, `N/P`, автоконвертація MKV на льоту)
  - **Аудіо** — компактний міні-плеєр прямо внизу програми (MP3/M4A/OPUS/FLAC/WAV із миттєвою перемоткою з кешу й гучністю, грає навіть під час завантажень і перемикання вкладок)
- ⚡ **Швидкий старт**: фонове завантаження рушія, миттєве YouTube-прев'ю та кешування метаданих перед завантаженням (4 паралельні потоки)
- ⌨️ **Гарячі клавіші на будь-якій розкладці** (зокрема українській): `Ctrl+V/C/X/A/Z`, `Space` (play/pause), `Ctrl+1/2` (вкладки), `Ctrl+F` (пошук)
- 🌍 **6 мов інтерфейсу** (визначається автоматично): Українська, English, Polski, Deutsch, Español, Français
- 📋 **Автовставка** та **кілька посилань одразу** (через пробіл)
- 🖼️ **Прев'ю**: обкладинка, назва, канал, тривалість і максимальна якість
- 📂 **Плейлисти**: окрема папка, файли пронумеровані, чесний звіт при часткових помилках
- 🏷️ Вшиває **обкладинку, теги й субтитри**
- 📺 **Режим сумісності** (H.264, до 1080p): грає на будь-якому телевізорі чи телефоні
- ⏸️ Кнопка «Стоп» безпечно прибирає лише недокачані `.part`-файли
- 🔔 Сповіщення про завершення (звук, підсвітка вікна і кнопки «Відтворити» / «Показати у папці»)
- 💬 Зрозумілі повідомлення про помилки
- 🔄 **Автооновлення** рушія завантаження (`yt-dlp`) і сповіщення про нові версії програми
- 💾 Запам'ятовує всі налаштування

## 📥 Встановлення

1. Завантаж **`YT-Downloader.exe`** з [останнього релізу](https://github.com/shemeliakroman/yt-downloader/releases/latest).
2. Запусти його. Встановлювати нічого не треба.
3. Залежності для повної роботи:
   - **FFmpeg** — потрібен для конвертації аудіо (MP3, M4A, OPUS, FLAC, WAV), вбудованого аудіоплеєра, зшивання відео й аудіо, генерації обкладинок та якості понад 720p. Без нього режим «Аудіо» заблоковано, а відео качається готовим файлом до ~720p.
   - **Deno** — потрібен YouTube, щоб віддавати всі формати й високу якість.
   Якщо чогось немає, внизу вікна з'явиться кнопка **«Встановити»** (через `winget`), або постав вручну:
   ```powershell
   winget install Gyan.FFmpeg DenoLand.Deno
   ```

> [!NOTE]
> Виконуваний файл `.exe` не має платного цифрового підпису, тому Windows може показувати попередження. Завантажуй програму лише з офіційної сторінки [Releases](https://github.com/shemeliakroman/yt-downloader/releases/latest); вихідний код відкритий, і за бажанням ти можеш [зібрати exe самостійно](#-збірка-з-коду).

## ☕ Підтримати автора

Якщо програма стала в пригоді — можна пригостити автора кавою на [Ko-fi](https://ko-fi.com/romashka12) ❤️

## 🛠️ Збірка з коду

Потрібен Python 3.10+.

```powershell
git clone https://github.com/shemeliakroman/yt-downloader.git
cd yt-downloader
pip install -r requirements.txt
python yt_downloader.py        # запустити без збірки
.\build.bat                    # зібрати dist\YT-Downloader.exe
```

Іконка генерується скриптом `make_icon.py`. Релізи збираються автоматично через GitHub Actions при пуші тегу `v*`.

## ⚖️ Відмова від відповідальності

Програма призначена для **особистого використання**: збереження власних відео, контенту з вільними ліцензіями (Creative Commons тощо) або матеріалів, на які у тебе є дозвіл. Дотримуйся [Умов використання YouTube](https://www.youtube.com/t/terms) і законів про авторське право своєї країни. Автор не несе відповідальності за те, як використовується програма.

Під капотом: [yt-dlp](https://github.com/yt-dlp/yt-dlp), [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter), [FFmpeg](https://ffmpeg.org), [Deno](https://deno.com).

## 📄 Ліцензія

[MIT](../LICENSE) © 2026 Shemeliak Roman
