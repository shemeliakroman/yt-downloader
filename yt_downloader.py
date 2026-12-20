"""YT Downloader — скачування відео/аудіо з YouTube по посиланню."""
import ctypes
import io
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from tkinter import filedialog, messagebox

APP_NAME = "YT Downloader"
APP_VERSION = "2.0"
APP_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "YTDownloader"
APP_DIR.mkdir(parents=True, exist_ok=True)
PYZ = APP_DIR / "yt-dlp.pyz"          # оновлена версія yt-dlp (качається самою програмою)
SETTINGS_FILE = APP_DIR / "settings.json"
FROZEN = getattr(sys, "frozen", False)
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _import_ytdlp():
    """Якщо є свіжіший yt-dlp.pyz — використовуємо його, інакше вбудований."""
    if PYZ.exists():
        sys.path.insert(0, str(PYZ))
        try:
            import yt_dlp  # noqa: F401
            return sys.modules["yt_dlp"], True
        except Exception:
            sys.path.remove(str(PYZ))
            for m in [m for m in sys.modules if m == "yt_dlp" or m.startswith("yt_dlp.")]:
                del sys.modules[m]
    import yt_dlp
    return yt_dlp, False


yt_dlp, USING_PYZ = _import_ytdlp()
from yt_dlp.utils import DownloadCancelled  # noqa: E402

import customtkinter as ctk  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

YTDLP_VERSION = yt_dlp.version.__version__

# ---------------------------------------------------------------- константи UI
VIDEO_FORMATS = ["MP4", "MKV", "WEBM"]
AUDIO_FORMATS = ["MP3", "M4A", "OPUS", "FLAC", "WAV"]
VIDEO_Q = {"Найкраща": None, "4K · 2160p": 2160, "2K · 1440p": 1440, "Full HD · 1080p": 1080,
           "HD · 720p": 720, "480p": 480, "360p": 360}
AUDIO_Q = {"Найкраща": "0", "320 kbps": "320K", "256 kbps": "256K", "192 kbps": "192K", "128 kbps": "128K"}

ACCENT, ACCENT_HOVER = "#e5383b", "#b81d24"
BG, CARD, CARD2, MUTED = "#141418", "#1e1e24", "#2a2a32", "#8b8b99"
FONT = "Segoe UI"

DEFAULTS = {
    "folder": str(Path.home() / "Downloads"),
    "mode": "Відео", "vformat": "MP4", "aformat": "MP3",
    "vquality": "Найкраща", "aquality": "Найкраща",
    "thumb": True, "subs": False, "playlist": False, "compat": False,
    "last_update_check": 0,
}


# ---------------------------------------------------------------- утиліти
def resource(name):
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / name


def exe_dir():
    return Path(sys.executable).parent if FROZEN else Path(__file__).parent


def find_tool(name, winget_glob):
    local = exe_dir() / "tools" / f"{name}.exe"
    if local.exists():
        return str(local)
    p = shutil.which(name)
    if p:
        return p
    wg = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet"
    cands = [wg / "Links" / f"{name}.exe"]
    if (wg / "Packages").exists():
        cands += list((wg / "Packages").glob(winget_glob))
    cands += [Path.home() / ".deno" / "bin" / f"{name}.exe"]
    for c in cands:
        if c.exists():
            return str(c)
    return None


def find_ffmpeg():
    return find_tool("ffmpeg", "*FFmpeg*/**/bin/ffmpeg.exe")


def find_deno():
    return find_tool("deno", "DenoLand.Deno*/**/deno.exe")


def load_settings():
    s = dict(DEFAULTS)
    try:
        s.update(json.loads(SETTINGS_FILE.read_text("utf-8")))
    except Exception:
        pass
    return s


def save_settings(s):
    try:
        SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), "utf-8")
    except Exception:
        pass


def fmt_bytes(n):
    if not n:
        return "?"
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit in ("Б", "КБ") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.2f} ТБ"


def fmt_time(sec):
    if sec is None:
        return "—"
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def ver_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "0"))


def http_get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def looks_like_url(text):
    return bool(re.match(r"^\s*(https?://)?([\w-]+\.)+[\w-]+/\S+", text or ""))


def rounded(img, radius):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1], radius=radius, fill=255)
    img = img.convert("RGBA")
    img.putalpha(mask)
    return img


class Logger:
    """Ловить помилки yt-dlp, щоб показати їх користувачу."""
    def __init__(self):
        self.errors = []

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        self.errors.append(re.sub(r"^ERROR:\s*", "", str(msg)))


# ---------------------------------------------------------------- програма
class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        self.s = load_settings()
        self.ffmpeg, self.deno = find_ffmpeg(), find_deno()
        self.msgs = queue.Queue()
        self.busy = False
        self.cancel_flag = threading.Event()
        self.preview_token = 0
        self.preview_after = None
        self.last_file = None
        self.part_files = set()
        self.thumb_img = None

        self.title(APP_NAME)
        self.geometry("620x740")
        self.minsize(560, 720)
        try:
            self.iconbitmap(str(resource("icon.ico")))
        except Exception:
            pass

        self._build()
        self._apply_mode()
        self._refresh_tools()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<FocusIn>", self._on_focus)
        self.after(100, self._poll)
        self.after(400, self._clipboard_autofill)
        self.after(1500, self._auto_update_check)
        self._autotest = os.environ.get("YTD_AUTOTEST")  # url|папка|файл-результату
        if self._autotest:
            url, folder, _ = self._autotest.split("|")
            self._finished_actions = lambda f: None
            self._save = lambda *a: None  # тест не чіпає налаштування користувача
            self.url_var.set(url)
            self.folder_var.set(folder)
            self.after(1000, self.start)

    # ------------------------------------------------------------ побудова UI
    def _font(self, size=13, weight="normal"):
        return ctk.CTkFont(FONT, size, weight)

    def _card(self, row, pady=(0, 10)):
        f = ctk.CTkFrame(self, fg_color=CARD, corner_radius=14)
        f.grid(row=row, column=0, sticky="ew", padx=18, pady=pady)
        return f

    def _build(self):
        self.grid_columnconfigure(0, weight=1)

        # --- шапка
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 12))
        try:
            logo = ctk.CTkImage(Image.open(resource("icon.png")), size=(38, 38))
            ctk.CTkLabel(head, image=logo, text="").pack(side="left")
        except Exception:
            pass
        tbox = ctk.CTkFrame(head, fg_color="transparent")
        tbox.pack(side="left", padx=10)
        ctk.CTkLabel(tbox, text=APP_NAME, font=self._font(20, "bold")).pack(anchor="w")
        ctk.CTkLabel(tbox, text="Відео та музика з YouTube в один клік", font=self._font(12),
                     text_color=MUTED).pack(anchor="w")

        # --- посилання
        c = self._card(1)
        c.grid_columnconfigure(0, weight=1)
        self.url_var = ctk.StringVar()
        self.url_entry = ctk.CTkEntry(c, textvariable=self.url_var, height=40, corner_radius=10,
                                      placeholder_text="Встав посилання на відео або плейлист…",
                                      font=self._font(13), fg_color=CARD2, border_width=0)
        self.url_entry.grid(row=0, column=0, sticky="ew", padx=(12, 6), pady=12)
        self.url_entry.bind("<Return>", lambda e: self.start())
        ctk.CTkButton(c, text="Вставити", width=90, height=40, corner_radius=10, fg_color=CARD2,
                      hover_color="#3a3a44", font=self._font(13), command=self.paste
                      ).grid(row=0, column=1, padx=(0, 6))
        ctk.CTkButton(c, text="✕", width=40, height=40, corner_radius=10, fg_color=CARD2,
                      hover_color="#3a3a44", command=self.clear_url).grid(row=0, column=2, padx=(0, 12))
        self.url_var.trace_add("write", lambda *a: self._schedule_preview())

        # --- прев'ю
        self.prev = self._card(2)
        self.prev.grid_columnconfigure(1, weight=1)
        self.thumb_lbl = ctk.CTkLabel(self.prev, text="", width=160, height=90, fg_color=CARD2,
                                      corner_radius=10)
        self.thumb_lbl.grid(row=0, column=0, rowspan=2, padx=12, pady=12)
        self.p_title = ctk.CTkLabel(self.prev, text="Тут з'явиться інформація про відео", anchor="w",
                                    justify="left", wraplength=360, font=self._font(14, "bold"))
        self.p_title.grid(row=0, column=1, sticky="sw", padx=(0, 12), pady=(14, 0))
        self.p_meta = ctk.CTkLabel(self.prev, text="Скопіюй посилання — воно підхопиться саме",
                                   anchor="w", justify="left", font=self._font(12), text_color=MUTED)
        self.p_meta.grid(row=1, column=1, sticky="nw", padx=(0, 12), pady=(2, 14))

        # --- налаштування
        o = self._card(3)
        o.grid_columnconfigure(1, weight=1)
        lbl = dict(font=self._font(13), text_color=MUTED, anchor="w")
        menu = dict(height=34, corner_radius=8, fg_color=CARD2, button_color=CARD2,
                    button_hover_color="#3a3a44", dropdown_fg_color=CARD2, dropdown_hover_color="#3a3a44",
                    font=self._font(13), dropdown_font=self._font(13), dynamic_resizing=False)

        ctk.CTkLabel(o, text="Що качати", **lbl).grid(row=0, column=0, sticky="w", padx=14, pady=(14, 6))
        self.mode_var = ctk.StringVar(value=self.s["mode"])
        ctk.CTkSegmentedButton(o, values=["Відео", "Аудіо"], variable=self.mode_var, height=34,
                               font=self._font(13, "bold"), selected_color=ACCENT,
                               selected_hover_color=ACCENT_HOVER, unselected_color=CARD2,
                               unselected_hover_color="#3a3a44", fg_color=CARD2,
                               command=lambda v: self._apply_mode()
                               ).grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=(14, 6))

        ctk.CTkLabel(o, text="Формат", **lbl).grid(row=1, column=0, sticky="w", padx=14, pady=6)
        self.fmt_var = ctk.StringVar()
        self.fmt_menu = ctk.CTkOptionMenu(o, variable=self.fmt_var, command=lambda v: self._on_fmt(), **menu)
        self.fmt_menu.grid(row=1, column=1, sticky="ew", padx=(0, 14), pady=6)

        ctk.CTkLabel(o, text="Якість", **lbl).grid(row=2, column=0, sticky="w", padx=14, pady=6)
        self.q_var = ctk.StringVar()
        self.q_menu = ctk.CTkOptionMenu(o, variable=self.q_var, command=lambda v: self._save(), **menu)
        self.q_menu.grid(row=2, column=1, sticky="ew", padx=(0, 14), pady=6)

        ctk.CTkLabel(o, text="Папка", **lbl).grid(row=3, column=0, sticky="w", padx=14, pady=6)
        fbox = ctk.CTkFrame(o, fg_color="transparent")
        fbox.grid(row=3, column=1, sticky="ew", padx=(0, 14), pady=6)
        fbox.grid_columnconfigure(0, weight=1)
        self.folder_var = ctk.StringVar(value=self.s["folder"])
        ctk.CTkEntry(fbox, textvariable=self.folder_var, height=34, corner_radius=8, fg_color=CARD2,
                     border_width=0, font=self._font(12)).grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(fbox, text="Змінити", width=78, height=34, corner_radius=8, fg_color=CARD2,
                      hover_color="#3a3a44", font=self._font(12), command=self.pick_folder
                      ).grid(row=0, column=1, padx=(6, 0))
        ctk.CTkButton(fbox, text="📂", width=38, height=34, corner_radius=8, fg_color=CARD2,
                      hover_color="#3a3a44", command=self.open_folder).grid(row=0, column=2, padx=(6, 0))

        chk = ctk.CTkFrame(o, fg_color="transparent")
        chk.grid(row=4, column=0, columnspan=2, sticky="ew", padx=14, pady=(8, 14))
        chk.grid_columnconfigure((0, 1), weight=1)
        cb = dict(font=self._font(12), fg_color=ACCENT, hover_color=ACCENT_HOVER, corner_radius=6,
                  border_width=2, checkbox_width=20, checkbox_height=20, command=self._save)
        self.thumb_var = ctk.BooleanVar(value=self.s["thumb"])
        self.subs_var = ctk.BooleanVar(value=self.s["subs"])
        self.pl_var = ctk.BooleanVar(value=self.s["playlist"])
        self.compat_var = ctk.BooleanVar(value=self.s["compat"])
        self.cb_thumb = ctk.CTkCheckBox(chk, text="Обкладинка й теги", variable=self.thumb_var, **cb)
        self.cb_thumb.grid(row=0, column=0, sticky="w", pady=4)
        self.cb_subs = ctk.CTkCheckBox(chk, text="Субтитри (укр/англ)", variable=self.subs_var, **cb)
        self.cb_subs.grid(row=0, column=1, sticky="w", pady=4)
        ctk.CTkCheckBox(chk, text="Весь плейлист", variable=self.pl_var,
                        **{**cb, "command": self._on_playlist_toggle}).grid(row=1, column=0, sticky="w", pady=4)
        self.cb_compat = ctk.CTkCheckBox(chk, text="Сумісність (H.264, до 1080p)", variable=self.compat_var, **cb)
        self.cb_compat.grid(row=1, column=1, sticky="w", pady=4)

        # --- кнопка + прогрес
        act = ctk.CTkFrame(self, fg_color="transparent")
        act.grid(row=4, column=0, sticky="ew", padx=18, pady=(4, 0))
        act.grid_columnconfigure(0, weight=1)
        self.dl_btn = ctk.CTkButton(act, text="↓   Скачати", height=48, corner_radius=12, fg_color=ACCENT,
                                    hover_color=ACCENT_HOVER, font=self._font(16, "bold"), command=self.start)
        self.dl_btn.grid(row=0, column=0, sticky="ew")
        self.cancel_btn = ctk.CTkButton(act, text="Стоп", width=90, height=48, corner_radius=12,
                                        fg_color=CARD2, hover_color="#3a3a44", font=self._font(14),
                                        command=self.cancel)

        self.bar = ctk.CTkProgressBar(self, height=8, corner_radius=4, progress_color=ACCENT, fg_color=CARD2)
        self.bar.grid(row=5, column=0, sticky="ew", padx=18, pady=(14, 6))
        self._bar(0)
        self.status = ctk.CTkLabel(self, text="Готово до роботи", anchor="w", font=self._font(12),
                                   text_color=MUTED)
        self.status.grid(row=6, column=0, sticky="ew", padx=20)

        # --- футер
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=7, column=0, sticky="sew", padx=18, pady=(8, 12))
        self.grid_rowconfigure(7, weight=1)
        foot.grid_columnconfigure(0, weight=1)
        self.tools_lbl = ctk.CTkLabel(foot, text="", anchor="w", font=self._font(11), text_color=MUTED)
        self.tools_lbl.grid(row=0, column=0, sticky="w")
        self.install_btn = ctk.CTkButton(foot, text="Встановити", width=90, height=24, corner_radius=6,
                                         fg_color=ACCENT, hover_color=ACCENT_HOVER, font=self._font(11),
                                         command=self.install_tools)
        self.upd_btn = ctk.CTkButton(foot, text=f"yt-dlp {YTDLP_VERSION} · оновити", height=24, width=10,
                                     corner_radius=6, fg_color="transparent", hover_color=CARD2,
                                     text_color=MUTED, font=self._font(11),
                                     command=lambda: self.update_ytdlp(manual=True))
        self.upd_btn.grid(row=0, column=2, sticky="e")

    # ------------------------------------------------------------ стан UI
    def _apply_mode(self):
        video = self.mode_var.get() == "Відео"
        fmts = VIDEO_FORMATS if video else AUDIO_FORMATS
        qs = list(VIDEO_Q if video else AUDIO_Q)
        self.fmt_menu.configure(values=fmts)
        self.q_menu.configure(values=qs)
        f = self.s["vformat" if video else "aformat"]
        q = self.s["vquality" if video else "aquality"]
        self.fmt_var.set(f if f in fmts else fmts[0])
        self.q_var.set(q if q in qs else qs[0])
        self._on_fmt(save=False)

    def _on_fmt(self, save=True):
        video = self.mode_var.get() == "Відео"
        f = self.fmt_var.get()
        lossless = f in ("FLAC", "WAV")
        self.q_menu.configure(state="disabled" if lossless else "normal")
        if lossless:
            self.q_var.set("Найкраща")
        self.cb_subs.configure(state="normal" if video else "disabled")
        self.cb_compat.configure(state="normal" if video and f != "WEBM" else "disabled")
        self.cb_thumb.configure(state="disabled" if f in ("WEBM", "WAV") else "normal")
        if save:
            self._save()

    def _save(self):
        video = self.mode_var.get() == "Відео"
        self.s.update(mode=self.mode_var.get(), folder=self.folder_var.get(),
                      thumb=self.thumb_var.get(), subs=self.subs_var.get(),
                      playlist=self.pl_var.get(), compat=self.compat_var.get())
        self.s["vformat" if video else "aformat"] = self.fmt_var.get()
        if self.q_menu.cget("state") != "disabled":
            self.s["vquality" if video else "aquality"] = self.q_var.get()
        save_settings(self.s)

    def _on_playlist_toggle(self):
        self._save()
        self._schedule_preview()

    def _refresh_tools(self):
        ok = lambda v: "✓" if v else "✗"  # noqa: E731
        self.tools_lbl.configure(text=f"ffmpeg {ok(self.ffmpeg)}   deno {ok(self.deno)}"
                                      + ("" if self.ffmpeg and self.deno else "   — без них якість обмежена"))
        if self.ffmpeg and self.deno:
            self.install_btn.grid_forget()
        else:
            self.install_btn.grid(row=0, column=1, padx=8)

    def _set_busy(self, busy):
        self.busy = busy
        if busy:
            self.dl_btn.configure(state="disabled", text="Качаю…")
            self.cancel_btn.grid(row=0, column=1, padx=(8, 0))
        else:
            self.dl_btn.configure(state="normal", text="↓   Скачати")
            self.cancel_btn.grid_forget()

    def _bar(self, v):
        # на нулі ховаємо «крапку», яку малює CTkProgressBar
        self.bar.configure(progress_color=ACCENT if v > 0.005 else CARD2)
        self.bar.set(v)

    def _status(self, text, color=MUTED):
        self.status.configure(text=text, text_color=color)
        if getattr(self, "_autotest", None) and not self.busy and text[:1] in ("✅", "❌"):
            Path(self._autotest.split("|")[2]).write_text(f"{text}\n{self.last_file}", "utf-8")
            self.after(500, self.destroy)

    # ------------------------------------------------------------ дії
    def paste(self):
        try:
            self.url_var.set(self.clipboard_get().strip())
        except Exception:
            pass

    def clear_url(self):
        self.url_var.set("")
        self.url_entry.focus()

    def _clipboard_autofill(self):
        if self.url_var.get().strip() or self.busy:
            return
        try:
            clip = self.clipboard_get().strip()
        except Exception:
            return
        if re.search(r"(youtube\.com|youtu\.be)/", clip) and looks_like_url(clip):
            self.url_var.set(clip)

    def _on_focus(self, event):
        if event.widget is self:
            self._clipboard_autofill()

    def pick_folder(self):
        d = filedialog.askdirectory(initialdir=self.folder_var.get() or str(Path.home()))
        if d:
            self.folder_var.set(os.path.normpath(d))
            self._save()

    def open_folder(self):
        folder = self.folder_var.get()
        os.makedirs(folder, exist_ok=True)
        os.startfile(folder)

    def _on_close(self):
        self._save()
        if self.busy and not messagebox.askyesno(APP_NAME, "Йде скачування. Точно закрити?"):
            return
        self.cancel_flag.set()
        self.destroy()

    # ------------------------------------------------------------ прев'ю
    def _schedule_preview(self):
        if self.preview_after:
            self.after_cancel(self.preview_after)
        self.preview_after = self.after(500, self._start_preview)

    def _base_opts(self):
        o = {"quiet": True, "no_warnings": True, "noprogress": True, "logger": Logger()}
        if self.deno:
            o["js_runtimes"] = {"deno": {"path": self.deno}}
        return o

    def _start_preview(self):
        url = self.url_var.get().strip()
        self.preview_token += 1
        token = self.preview_token
        if not looks_like_url(url):
            self.thumb_lbl.configure(image=None)
            self.thumb_img = None
            self.p_title.configure(text="Тут з'явиться інформація про відео")
            self.p_meta.configure(text="Скопіюй посилання — воно підхопиться саме")
            return
        self.p_title.configure(text="Шукаю відео…")
        self.p_meta.configure(text=url[:70])
        threading.Thread(target=self._preview_worker, args=(url, token, self.pl_var.get()), daemon=True).start()

    def _preview_worker(self, url, token, playlist):
        try:
            opts = self._base_opts()
            opts.update(skip_download=True, extract_flat="in_playlist", noplaylist=not playlist)
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False, process=False)
            if info.get("_type") in ("playlist", "multi_video"):
                entries = info.get("entries") or []
                try:
                    entries = list(entries)
                except Exception:
                    entries = []
                n = info.get("playlist_count") or len(entries)
                title = info.get("title") or "Плейлист"
                meta = f"Плейлист · {n} відео" + (f" · {info['uploader']}" if info.get("uploader") else "")
                vid = entries[0].get("id") if entries else None
                thumbs = info.get("thumbnails") or (entries[0].get("thumbnails") if entries else None) or []
            else:
                title = info.get("title") or "Без назви"
                parts = [info.get("uploader") or info.get("channel")]
                if info.get("duration"):
                    parts.append(fmt_time(info["duration"]))
                heights = [f.get("height") for f in info.get("formats") or [] if f.get("height")]
                if heights:
                    h = max(heights)
                    parts.append({2160: "до 4K", 4320: "до 8K", 1440: "до 2K"}.get(h, f"до {h}p"))
                if info.get("live_status") == "is_live":
                    parts.append("🔴 наживо")
                meta = " · ".join(p for p in parts if p)
                vid = info.get("id")
                thumbs = info.get("thumbnails") or []
            img = None
            urls = []
            if vid and "youtube" in (info.get("extractor_key") or info.get("ie_key") or "Youtube").lower():
                urls.append(f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg")
            urls += [t["url"] for t in reversed(thumbs) if t.get("url")][:2]
            for u in urls:
                try:
                    img = Image.open(io.BytesIO(http_get(u, 10)))
                    img.load()
                    break
                except Exception:
                    continue
            self.msgs.put(("preview", (token, title, meta, img)))
        except Exception as e:
            msg = str(e).replace("ERROR: ", "")
            self.msgs.put(("preview_err", (token, msg)))

    def _show_preview(self, token, title, meta, img):
        if token != self.preview_token:
            return
        self.p_title.configure(text=title if len(title) < 110 else title[:107] + "…")
        self.p_meta.configure(text=meta)
        if img is not None:
            tw, th = 320, 180  # cover-кроп 16:9 у 2x для чіткості
            r = max(tw / img.width, th / img.height)
            img = img.convert("RGB").resize((int(img.width * r) + 1, int(img.height * r) + 1), Image.LANCZOS)
            l, t = (img.width - tw) // 2, (img.height - th) // 2
            img = rounded(img.crop((l, t, l + tw, t + th)), 20)
            self.thumb_img = ctk.CTkImage(img, size=(160, 90))
            self.thumb_lbl.configure(image=self.thumb_img)
        else:
            self.thumb_lbl.configure(image=None)

    # ------------------------------------------------------------ скачування
    def _build_args(self, s, folder, outtmpl):
        a = ["--ignore-config", "--no-mtime", "--windows-filenames", "-P", folder, "-o", outtmpl,
             "--yes-playlist" if s["playlist"] else "--no-playlist"]
        if self.ffmpeg:
            a += ["--ffmpeg-location", self.ffmpeg]
        if self.deno:
            a += ["--js-runtimes", f"deno:{self.deno}"]
        fmt = s["format"]
        if s["mode"] == "Відео":
            h = VIDEO_Q.get(s["quality"])
            if not self.ffmpeg:
                a += ["-f", f"b[height<={h}]/b" if h else "b"]  # без ffmpeg — лише готові файли
            else:
                if fmt == "WEBM":
                    a += ["-f", "bv*[ext=webm]+ba[ext=webm]/b[ext=webm]/bv*+ba/b"]
                else:
                    a += ["-f", "bv*+ba/b"]
                sort = []
                if s["compat"] and fmt != "WEBM":
                    sort += ["vcodec:h264"]
                sort += [f"res:{h}"] if h else ["res"]
                if fmt == "MP4" or (s["compat"] and fmt != "WEBM"):
                    sort += ["acodec:aac"]
                a += ["-S", ",".join(sort), "--merge-output-format", fmt.lower()]
                if fmt != "WEBM":
                    a += ["--remux-video", fmt.lower()]
                if s["subs"]:
                    a += ["--write-auto-subs", "--sub-langs", "uk,en", "--embed-subs"]
                if s["thumb"] and fmt != "WEBM":
                    a += ["--embed-thumbnail", "--embed-metadata"]
        else:
            a += ["-f", "ba/b"]
            if self.ffmpeg:
                a += ["-x", "--audio-format", fmt.lower(), "--audio-quality", AUDIO_Q.get(s["quality"], "0")]
                if s["thumb"] and fmt != "WAV":
                    a += ["--embed-thumbnail", "--embed-metadata"]
                elif s["thumb"]:
                    a += ["--embed-metadata"]
        return a

    def start(self):
        if self.busy:
            return
        url = self.url_var.get().strip()
        if not looks_like_url(url):
            self._status("Встав посилання на відео 🙂", "#f4a261")
            self.url_entry.focus()
            return
        folder = self.folder_var.get().strip() or DEFAULTS["folder"]
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Не можу створити папку:\n{e}")
            return
        self._save()
        s = dict(mode=self.mode_var.get(), format=self.fmt_var.get(), quality=self.q_var.get(),
                 thumb=self.thumb_var.get(), subs=self.subs_var.get(), playlist=self.pl_var.get(),
                 compat=self.compat_var.get())
        self.cancel_flag.clear()
        self.last_file = None
        self.part_files.clear()
        self._set_busy(True)
        self._bar(0)
        self._status("Отримую інформацію…")
        threading.Thread(target=self._download_worker, args=(url, folder, s), daemon=True).start()

    def cancel(self):
        self.cancel_flag.set()
        self._status("Зупиняю…")

    def _download_worker(self, url, folder, s):
        logger = Logger()
        try:
            outtmpl = "%(title).150B [%(id)s].%(ext)s"
            if s["playlist"]:
                o = self._base_opts()
                o.update(extract_flat="in_playlist", noplaylist=False, skip_download=True)
                with yt_dlp.YoutubeDL(o) as ydl:
                    info = ydl.extract_info(url, download=False, process=False)
                if info.get("_type") in ("playlist", "multi_video"):
                    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", info.get("title") or "Плейлист").strip(" .")
                    folder = os.path.join(folder, name[:120] or "Плейлист")
                    outtmpl = "%(playlist_index)03d - %(title).150B.%(ext)s"
            if self.cancel_flag.is_set():
                raise DownloadCancelled()
            opts = yt_dlp.parse_options(self._build_args(s, folder, outtmpl)).ydl_opts
            opts.update(quiet=True, no_warnings=True, noprogress=True, logger=logger,
                        progress_hooks=[self._hook], postprocessor_hooks=[self._pp_hook])
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            if self.cancel_flag.is_set():
                raise DownloadCancelled()
            if logger.errors and not self.last_file:
                self.msgs.put(("error", logger.errors[-1]))
            else:
                self.msgs.put(("done", (len(logger.errors), folder)))
        except DownloadCancelled:
            self._cleanup_parts()
            self.msgs.put(("cancelled", None))
        except SystemExit:
            self.msgs.put(("error", "Неправильні параметри завантаження"))
        except Exception as e:
            if self.cancel_flag.is_set():
                self._cleanup_parts()
                self.msgs.put(("cancelled", None))
            else:
                self.msgs.put(("error", logger.errors[-1] if logger.errors else str(e)))

    def _cleanup_parts(self):
        time.sleep(0.3)
        for p in list(self.part_files):
            for f in (p, p + ".ytdl"):
                try:
                    os.remove(f)
                except OSError:
                    pass

    def _hook(self, d):
        if self.cancel_flag.is_set():
            raise DownloadCancelled()
        info = d.get("info_dict") or {}
        prefix = ""
        if info.get("playlist_index") and (info.get("n_entries") or info.get("playlist_count")):
            prefix = f"[{info['playlist_index']}/{info.get('n_entries') or info.get('playlist_count')}]  "
        if d["status"] == "downloading":
            if d.get("tmpfilename"):
                self.part_files.add(d["tmpfilename"])
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            frac = done / total if total else 0
            kind = "аудіо" if info.get("vcodec") == "none" else ("відео" if info.get("acodec") == "none" else "файл")
            speed = d.get("speed")
            txt = (f"{prefix}Качаю {kind}: {frac * 100:.1f}%  ·  {fmt_bytes(done)} / {fmt_bytes(total)}"
                   f"  ·  {fmt_bytes(speed) + '/с' if speed else '…'}  ·  залишилось {fmt_time(d.get('eta'))}")
            self.msgs.put(("progress", (frac, txt)))
        elif d["status"] == "finished":
            self.msgs.put(("progress", (1, f"{prefix}Обробляю…")))

    PP_NAMES = {"Merger": "Зшиваю відео й аудіо", "FFmpegExtractAudio": "Конвертую аудіо",
                "EmbedThumbnail": "Вшиваю обкладинку", "FFmpegMetadata": "Записую теги",
                "FFmpegEmbedSubtitle": "Вшиваю субтитри", "FFmpegVideoRemuxer": "Пакую у контейнер",
                "FFmpegThumbnailsConvertor": "Готую обкладинку"}

    def _pp_hook(self, d):
        if d["status"] == "started":
            name = self.PP_NAMES.get(d.get("postprocessor"))
            if name:
                self.msgs.put(("progress", (1, f"{name}…")))
        elif d["status"] == "finished":
            fp = (d.get("info_dict") or {}).get("filepath")
            if fp and d.get("postprocessor") == "MoveFiles":
                self.last_file = fp

    # ------------------------------------------------------------ інструменти/оновлення
    def install_tools(self):
        if not shutil.which("winget"):
            messagebox.showinfo(APP_NAME, "winget не знайдено. Встанови ffmpeg і Deno вручну:\n"
                                          "https://ffmpeg.org  та  https://deno.com")
            return
        self.install_btn.configure(state="disabled", text="Ставлю…")

        def work():
            ids = ([] if self.ffmpeg else ["Gyan.FFmpeg"]) + ([] if self.deno else ["DenoLand.Deno"])
            for pkg in ids:
                subprocess.run(["winget", "install", "-e", "--id", pkg, "--silent",
                                "--accept-source-agreements", "--accept-package-agreements"],
                               creationflags=NO_WINDOW, capture_output=True)
            self.msgs.put(("tools", None))
        threading.Thread(target=work, daemon=True).start()

    def _auto_update_check(self):
        if time.time() - self.s.get("last_update_check", 0) > 24 * 3600:
            self.update_ytdlp(manual=False)

    def update_ytdlp(self, manual):
        self.upd_btn.configure(text="перевіряю оновлення…", state="disabled")

        def work():
            try:
                data = json.loads(http_get("https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"))
                latest = data["tag_name"]
                self.s["last_update_check"] = time.time()
                if ver_tuple(latest) <= ver_tuple(YTDLP_VERSION):
                    self.msgs.put(("upd", ("latest", latest, manual)))
                    return
                asset = next(a["browser_download_url"] for a in data["assets"] if a["name"] == "yt-dlp")
                blob = http_get(asset, 120)
                tmp = PYZ.with_suffix(".tmp")
                tmp.write_bytes(blob)
                os.replace(tmp, PYZ)
                self.msgs.put(("upd", ("updated", latest, manual)))
            except Exception as e:
                self.msgs.put(("upd", ("error", str(e), manual)))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ цикл повідомлень
    def _poll(self):
        try:
            while True:
                kind, data = self.msgs.get_nowait()
                if kind == "progress":
                    if self.busy:
                        self._bar(data[0])
                        self._status(data[1])
                elif kind == "preview":
                    self._show_preview(*data)
                elif kind == "preview_err":
                    token, msg = data
                    if token == self.preview_token:
                        self.thumb_lbl.configure(image=None)
                        self.p_title.configure(text="Не вдалося знайти відео")
                        self.p_meta.configure(text=msg[:90])
                elif kind == "done":
                    errors, folder = data
                    self._set_busy(False)
                    self._bar(1)
                    name = os.path.basename(self.last_file) if self.last_file else "готово"
                    extra = f"  (з помилками: {errors})" if errors else ""
                    self._status(f"✅ {name}{extra}", "#5cd67a")
                    self._finished_actions(folder)
                elif kind == "error":
                    self._set_busy(False)
                    self._bar(0)
                    self._status("❌ Помилка скачування", "#ff6b6b")
                    if getattr(self, "_autotest", None):
                        Path(self._autotest.split("|")[2]).write_text("❌ " + data, "utf-8")
                        continue
                    messagebox.showerror(APP_NAME, data[:1500])
                elif kind == "cancelled":
                    self._set_busy(False)
                    self.bar.set(0)
                    self._bar(0)
                    self._status("Скачування зупинено")
                elif kind == "tools":
                    self.ffmpeg, self.deno = find_ffmpeg(), find_deno()
                    self.install_btn.configure(state="normal", text="Встановити")
                    self._refresh_tools()
                elif kind == "upd":
                    state, val, manual = data
                    save_settings(self.s)
                    self.upd_btn.configure(state="normal")
                    if state == "latest":
                        self.upd_btn.configure(text=f"yt-dlp {YTDLP_VERSION} · актуальна ✓")
                        if manual:
                            messagebox.showinfo(APP_NAME, f"yt-dlp вже найновіший ({YTDLP_VERSION}).")
                    elif state == "updated":
                        self.upd_btn.configure(text=f"yt-dlp {val} завантажено · перезапусти програму")
                        if manual:
                            messagebox.showinfo(APP_NAME, f"yt-dlp оновлено до {val}.\nПерезапусти програму.")
                    else:
                        self.upd_btn.configure(text=f"yt-dlp {YTDLP_VERSION} · оновити")
                        if manual:
                            messagebox.showwarning(APP_NAME, f"Не вдалося оновити:\n{val}")
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _finished_actions(self, folder):
        if self.last_file and os.path.exists(self.last_file):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self.last_file)])
        else:
            os.startfile(folder)


def main():
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("sheme.ytdownloader")
        except Exception:
            pass
    ctk.set_appearance_mode("dark")
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
