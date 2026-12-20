# YT Downloader

<p align="center">
  <img src="icon.png" width="110" alt="logo">
</p>

<p align="center">
  <b>Проста програма для Windows: відео та музика з YouTube в один клік.</b><br>
  Встав посилання → обери якість → «Скачати». Все.
</p>

<p align="center">
  <a href="../../releases/latest"><img src="https://img.shields.io/github/v/release/shemeliakroman/yt-downloader?label=%D0%97%D0%B0%D0%B2%D0%B0%D0%BD%D1%82%D0%B0%D0%B6%D0%B8%D1%82%D0%B8&style=for-the-badge&color=e5383b" alt="download"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-blue?style=for-the-badge" alt="windows">
  <img src="https://img.shields.io/github/license/shemeliakroman/yt-downloader?style=for-the-badge" alt="license">
</p>

<p align="center">
  <img src="docs/screenshot.png" width="520" alt="screenshot">
</p>

## ✨ Можливості

- 🎬 **Відео до 4K / 8K**: MP4, MKV, WEBM
- 🎵 **Тільки аудіо**: MP3 (до 320 kbps), M4A, OPUS, FLAC, WAV
- 📋 **Автовставка**: скопіюй посилання, і програма сама його підхопить
- 🖼️ **Прев'ю**: обкладинка, назва, канал, тривалість і максимальна якість
- 📚 **Плейлисти**: окрема папка, файли пронумеровані
- 🏷️ Вшиває **обкладинку, теги й субтитри** (укр/англ)
- 📺 **Режим сумісності** (H.264): грає на будь-якому телевізорі чи телефоні
- ⏸️ Кнопка «Стоп» прибирає недокачане
- 🔄 **Автооновлення** рушія завантаження: YouTube часто щось змінює, програма підлаштовується сама
- 💾 Запам'ятовує всі налаштування

## 📥 Встановлення

1. Завантаж **`YT-Downloader.exe`** з [останнього релізу](../../releases/latest).
2. Запусти його. Встановлювати нічого не треба.
3. Для найкращої якості потрібні **ffmpeg** і **Deno**. Якщо їх немає, внизу вікна з'явиться кнопка **«Встановити»**, яка поставить їх автоматично через `winget`. Можна й вручну:
   ```powershell
   winget install Gyan.FFmpeg DenoLand.Deno
   ```

> [!NOTE]
> Windows SmartScreen або антивірус можуть попередити про «невідомого видавця». Це нормально для програм без платного цифрового підпису. Натисни «Докладніше» → «Виконати в будь-якому разі». Код відкритий, тож можна перевірити самому або [зібрати exe власноруч](#-збірка-з-коду).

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

[MIT](LICENSE) © 2026 Shemeliak Roman

---

<details>
<summary>🇬🇧 English</summary>

**YT Downloader** is a simple Windows app to download YouTube videos (up to 4K/8K) or audio (MP3/M4A/OPUS/FLAC/WAV) by link. It has a clean UI, video previews, playlist support, embedded thumbnails/metadata/subtitles and self-updates its download engine (yt-dlp).
Grab the `.exe` from [Releases](../../releases/latest). ffmpeg and Deno are needed for best quality; the app can install them via `winget`. The UI is in Ukrainian. For personal use only, so respect YouTube's Terms of Service and copyright.

</details>
