"""YT Downloader — download video/audio from YouTube, built-in library & player."""
import copy
import ctypes
from ctypes import wintypes
import functools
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
import tkinter as tk
from tkinter import filedialog, messagebox
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

if os.name == "nt":
    import winsound

import i18n
from i18n import LANGS, detect_lang, get_lang, set_lang, t
from library import Library, extract_yt_id
from player import AudioEngine, MediaServer

APP_NAME = "YT Downloader"
APP_VERSION = "2.3.0"
REPO = "shemeliakroman/yt-downloader"
KOFI_URL = "https://ko-fi.com/romashka12"
APP_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "YTDownloader"
APP_DIR.mkdir(parents=True, exist_ok=True)
PYZ = APP_DIR / "yt-dlp.pyz"
SETTINGS_FILE = APP_DIR / "settings.json"
FROZEN = getattr(sys, "frozen", False)
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
LIB_PAGE_SIZE = 30
INFO_CACHE_TTL = 180
INFO_CACHE_MAX = 10

# Static hint so PyInstaller bundles yt_dlp and runs hook-yt_dlp.py
if False:
    import yt_dlp  # noqa: F401

yt_dlp = None
DownloadCancelled = Exception
USING_PYZ = False
YTDLP_VERSION = "…"
_ytdlp_event = threading.Event()
_ytdlp_lock = threading.Lock()


def _load_ytdlp():
    """Lazily import yt-dlp.pyz if available, otherwise bundled yt-dlp."""
    global yt_dlp, DownloadCancelled, USING_PYZ, YTDLP_VERSION
    if _ytdlp_event.is_set():
        return yt_dlp
    with _ytdlp_lock:
        if _ytdlp_event.is_set():
            return yt_dlp
        if PYZ.exists():
            sys.path.insert(0, str(PYZ))
            try:
                import yt_dlp as _mod  # noqa: F401
                yt_dlp = sys.modules["yt_dlp"]
                USING_PYZ = True
            except Exception:
                if str(PYZ) in sys.path:
                    sys.path.remove(str(PYZ))
                for m in [m for m in sys.modules if m == "yt_dlp" or m.startswith("yt_dlp.")]:
                    del sys.modules[m]
        if yt_dlp is None:
            import yt_dlp as _mod
            yt_dlp = _mod
            USING_PYZ = False
        from yt_dlp.utils import DownloadCancelled as _dc
        DownloadCancelled = _dc
        YTDLP_VERSION = yt_dlp.version.__version__
        _ytdlp_event.set()
        return yt_dlp


def _ensure_ytdlp():
    if not _ytdlp_event.is_set():
        return _load_ytdlp()
    return yt_dlp


import customtkinter as ctk  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

# ---------------------------------------------------------------- UI constants
VIDEO_FORMATS = ["MP4", "MKV", "WEBM"]
AUDIO_FORMATS = ["MP3", "M4A", "OPUS", "FLAC", "WAV"]
VIDEO_Q_IDS = ["best", 2160, 1440, 1080, 720, 480, 360]
VIDEO_Q_TEXT = {
    2160: "4K · 2160p",
    1440: "2K · 1440p",
    1080: "Full HD · 1080p",
    720: "HD · 720p",
    480: "480p",
    360: "360p",
}
AUDIO_Q_IDS = ["best", "320", "256", "192", "128"]

ACCENT, ACCENT_HOVER = "#e5383b", "#b81d24"
KOFI_COLOR, KOFI_HOVER = "#FF5E5B", "#e04946"
BG, CARD, CARD2, MUTED = "#141418", "#1e1e24", "#2a2a32", "#8b8b99"
FONT = "Segoe UI"

DEFAULTS = {
    "folder": str(Path.home() / "Downloads"),
    "mode": "video",
    "vformat": "MP4",
    "aformat": "MP3",
    "vquality": "best",
    "aquality": "best",
    "thumb": True,
    "subs": False,
    "playlist": False,
    "compat": False,
    "last_update_check": 0,
    "lang": None,
    "downloads": 0,
    "volume": 0.85,
}


# ---------------------------------------------------------------- helpers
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
    if os.environ.get("YTD_NO_FFMPEG") == "1":
        return None
    return find_tool("ffmpeg", "*FFmpeg*/**/bin/ffmpeg.exe")


def find_deno():
    return find_tool("deno", "DenoLand.Deno*/**/deno.exe")


def load_settings():
    s = dict(DEFAULTS)
    try:
        raw = json.loads(SETTINGS_FILE.read_text("utf-8"))
        if isinstance(raw, dict):
            s.update(raw)
    except Exception:
        pass
    if s.get("mode") not in ("video", "audio"):
        s["mode"] = "audio" if s.get("mode") == "Аудіо" else "video"
    vq = s.get("vquality")
    if isinstance(vq, str) and vq.isdigit() and int(vq) in VIDEO_Q_IDS:
        s["vquality"] = int(vq)
    elif vq not in VIDEO_Q_IDS:
        s["vquality"] = "best"
    aq = str(s.get("aquality"))
    s["aquality"] = aq if aq in AUDIO_Q_IDS else "best"
    if s.get("vformat") not in VIDEO_FORMATS:
        s["vformat"] = "MP4"
    if s.get("aformat") not in AUDIO_FORMATS:
        s["aformat"] = "MP3"
    if s.get("lang") not in LANGS:
        s["lang"] = None
    try:
        s["downloads"] = int(s.get("downloads") or 0)
    except Exception:
        s["downloads"] = 0
    try:
        v = float(s.get("volume", 0.85))
        s["volume"] = max(0.0, min(1.0, v))
    except Exception:
        s["volume"] = 0.85
    return s


def save_settings(s):
    try:
        SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), "utf-8")
    except Exception:
        pass


def fmt_bytes(n):
    if not n:
        return "?"
    units = t("units").split(",")
    for unit in units[:-1]:
        if n < 1024:
            return f"{n:.0f} {unit}" if unit in units[:2] else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.2f} {units[-1]}"


def fmt_time(sec):
    if sec is None:
        return "—"
    sec = max(0, int(sec))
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


def parse_urls(text):
    text = (text or "").strip()
    urls = re.findall(r"https?://\S+", text)
    if urls:
        return urls
    return [text] if looks_like_url(text) else []


def rounded(img, radius):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1], radius=radius, fill=255)
    img = img.convert("RGBA")
    img.putalpha(mask)
    return img


@functools.lru_cache(maxsize=32)
def make_placeholder_thumb(kind, ext, size=(224, 126), radius=16):
    w, h = size
    bg = (42, 34, 46) if kind == "audio" else (34, 38, 48)
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    cx, cy = w // 2, h // 2 - 8
    if kind == "audio":
        accent = (229, 56, 59)
        draw.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=accent)
        # simple music note shape
        draw.ellipse((cx - 9, cy + 4, cx - 1, cy + 12), fill=(255, 255, 255))
        draw.rectangle((cx - 2, cy - 11, cx + 1, cy + 8), fill=(255, 255, 255))
        draw.polygon([(cx + 1, cy - 11), (cx + 11, cy - 7), (cx + 11, cy - 2), (cx + 1, cy - 6)], fill=(255, 255, 255))
    else:
        draw.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=(229, 56, 59))
        draw.polygon([(cx - 6, cy - 10), (cx - 6, cy + 10), (cx + 11, cy)], fill=(255, 255, 255))
    label = (ext or ("AUDIO" if kind == "audio" else "VIDEO")).upper()[:6]
    try:
        font = ImageFont.truetype("segoeui.ttf", 18)
    except Exception:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    draw.text(((w - tw) // 2, h - 32), label, fill=(185, 185, 200), font=font)
    return rounded(img, radius)


def draw_icon(kind, size=14, color=(255, 255, 255, 255)):
    """Draw crisp supersampled RGBA icons (play, pause, prev, next) with Pillow."""
    scale = 4
    S = size * scale
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if kind == "play":
        d.polygon([(S * 0.24, S * 0.14), (S * 0.24, S * 0.86), (S * 0.86, S * 0.50)], fill=color)
    elif kind == "pause":
        d.rounded_rectangle([S * 0.20, S * 0.15, S * 0.42, S * 0.85], radius=S * 0.06, fill=color)
        d.rounded_rectangle([S * 0.58, S * 0.15, S * 0.80, S * 0.85], radius=S * 0.06, fill=color)
    elif kind == "prev":
        d.rounded_rectangle([S * 0.14, S * 0.18, S * 0.27, S * 0.82], radius=S * 0.04, fill=color)
        d.polygon([(S * 0.84, S * 0.18), (S * 0.84, S * 0.82), (S * 0.30, S * 0.50)], fill=color)
    elif kind == "next":
        d.rounded_rectangle([S * 0.73, S * 0.18, S * 0.86, S * 0.82], radius=S * 0.04, fill=color)
        d.polygon([(S * 0.16, S * 0.18), (S * 0.16, S * 0.82), (S * 0.70, S * 0.50)], fill=color)
    return img.resize((size, size), Image.LANCZOS)


def friendly_error(msg):
    raw = str(msg or "")
    low = raw.lower()
    rules = (
        (("private video",), "err_private"),
        (("confirm your age", "age-restricted"), "err_age"),
        (("not a bot",), "err_bot"),
        (("not available in your country", "geo"), "err_geo"),
        (("video unavailable", "video is unavailable"), "err_unavailable"),
        (("unsupported url", "is not a valid url"), "err_url"),
        (("http error 403",), "err_403"),
        (("getaddrinfo", "timed out", "connection", "network is unreachable"), "err_network"),
        (("live event will begin", "premieres in"), "err_upcoming"),
    )
    for needles, key in rules:
        if any(n in low for n in needles):
            return f"{t(key)}\n\n{t('details')}: {raw[:800]}"
    return raw[:1500]


def _flash_window(hwnd):
    if os.name != "nt":
        return
    try:
        class FLASHWINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("hwnd", wintypes.HWND),
                ("dwFlags", wintypes.DWORD),
                ("uCount", wintypes.UINT),
                ("dwTimeout", wintypes.DWORD),
            ]

        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x03 | 0x0C, 5, 0)
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except Exception:
        pass


def _collect_entries(info):
    """Collect (filepath, info_dict) pairs and failure count from yt-dlp result."""
    entries = []
    failed = 0
    if not info:
        return entries, 1
    if info.get("_type") in ("playlist", "multi_video"):
        for entry in info.get("entries") or []:
            if entry is None:
                failed += 1
                continue
            if entry.get("_type") in ("playlist", "multi_video"):
                ep, ef = _collect_entries(entry)
                entries.extend(ep)
                failed += ef
                continue
            reqs = entry.get("requested_downloads") or []
            fp = reqs[-1].get("filepath") if reqs else entry.get("filepath")
            if fp:
                entries.append((fp, entry))
            else:
                failed += 1
    else:
        reqs = info.get("requested_downloads") or []
        for d in reqs:
            if d.get("filepath"):
                entries.append((d["filepath"], info))
        if not entries and info.get("filepath"):
            entries.append((info["filepath"], info))
    return entries, failed


class Logger:
    """Captures yt-dlp errors to show to the user."""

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


# ---------------------------------------------------------------- app
class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        self._autotest = os.environ.get("YTD_AUTOTEST")
        self._autotest_done = False

        self.s = load_settings()
        lang = self.s["lang"] or detect_lang()
        self.s["lang"] = lang
        set_lang(lang)
        if not self._autotest:
            save_settings(self.s)

        self.ffmpeg, self.deno = find_ffmpeg(), find_deno()
        self.library = Library(APP_DIR)
        self.library.load()

        self.msgs = queue.Queue()
        self.audio_engine = AudioEngine(
            lambda: self.ffmpeg,
            on_ended=lambda: self.msgs.put(("audio_ended", None)),
        )
        self.audio_engine.set_volume(self.s.get("volume", 0.85))
        self.media_server = MediaServer(
            self.library,
            APP_DIR,
            resource("icon.png"),
            lambda: self.ffmpeg,
            on_player_playing=lambda: self.msgs.put(("ext_playing", None)),
        )

        self.busy = False
        self.cancel_flag = threading.Event()
        self.preview_token = 0
        self.preview_after = None
        self.last_file = None
        self.last_item_id = None
        self.last_folder = self.s["folder"]
        self.part_files = set()
        self.thumb_img = None
        self.url_prefix = ""
        self.upd_state = ("loading", YTDLP_VERSION)
        self.app_update = None  # (tag, html_url)
        self.show_btn_visible = False

        # Prefetch info cache for instant download start
        self._info_cache = {}
        self._prefetch_inflight = {}
        self._cache_lock = threading.Lock()
        self._seek_after = None

        # Library & inline player state (preserved across language switches)
        self.active_tab = "download"
        self.lib_filter = "all"
        self.lib_sort = "newest"
        self.lib_query = ""
        self.lib_limit = LIB_PAGE_SIZE
        self.lib_scanning = False
        self.lib_scan_msg = ""
        self.lib_scan_cancel = threading.Event()
        self._lib_search_after = None
        self._lib_thumbs = {}
        self._lib_cards = {}
        self._lib_play_btns = {}
        self.cur_audio_id = None
        self.audio_seeking = False
        self._ab_cover_img = None
        self._last_audio_tick = 0.0

        self.title(APP_NAME)
        self.geometry("680x730")
        self.minsize(640, 710)
        try:
            self.iconbitmap(str(resource("icon.ico")))
        except Exception:
            pass

        self._build()
        self._apply_mode(save=False)
        self._refresh_tools()
        self._switch_tab(self.active_tab)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<FocusIn>", self._on_focus)
        self.bind_all("<Control-KeyPress>", self._on_ctrl_key, add="+")
        self.bind_all("<KeyPress-space>", self._on_space_key, add="+")
        self.after(100, self._poll)
        threading.Thread(target=self._init_ytdlp_bg, daemon=True).start()

        if self._autotest:
            self._save = lambda *a: None
            self._finished_actions = lambda *a: None
            parts = self._autotest.split("|")
            url, folder = parts[0], parts[1]
            if len(parts) >= 5:
                self.mode_var.set(self.mode_id_to_lbl[parts[3]])
                self._apply_mode(save=False)
                self.fmt_var.set(parts[4])
                self._on_fmt(save=False)
            self.folder_var.set(folder)
            self.url_var.set(url)
            self.after(900, self.start)
        else:
            self.after(250, self._clipboard_autofill)
            self.after(1200, self._check_app_update)

    def _init_ytdlp_bg(self):
        try:
            _load_ytdlp()
            self.msgs.put(("ytdlp_loaded", YTDLP_VERSION))
        except Exception:
            self.msgs.put(("ytdlp_loaded", YTDLP_VERSION))

    # ------------------------------------------------------------ shortcuts
    def _on_ctrl_key(self, event):
        # Leave AltGr European characters untouched
        if (event.state & 0x20000) and event.char and ord(event.char) >= 32:
            return
        kc = event.keycode
        w = event.widget
        if isinstance(w, tk.Entry):
            if kc == 65:  # Ctrl+A
                w.select_range(0, "end")
                w.icursor("end")
                return "break"
            if kc == 67:  # Ctrl+C
                w.event_generate("<<Copy>>")
                return "break"
            if kc == 86:  # Ctrl+V
                w.event_generate("<<Paste>>")
                return "break"
            if kc == 88:  # Ctrl+X
                w.event_generate("<<Cut>>")
                return "break"
            if kc == 90:  # Ctrl+Z
                w.event_generate("<<Undo>>")
                return "break"
        else:
            if kc == 86 and self.active_tab == "download":  # Ctrl+V anywhere on Download tab
                self.paste()
                self.url_entry.focus()
                return "break"
        if kc == 49:  # Ctrl+1
            self._switch_tab("download")
            return "break"
        if kc == 50:  # Ctrl+2
            self._switch_tab("library")
            return "break"
        if kc == 70:  # Ctrl+F
            self._switch_tab("library")
            self.lib_search_entry.focus()
            return "break"

    def _on_space_key(self, event):
        if isinstance(event.widget, tk.Entry):
            return
        if self.cur_audio_id:
            self._toggle_inline_audio()
            return "break"

    # ------------------------------------------------------------ UI helpers
    def _font(self, size=13, weight="normal"):
        return ctk.CTkFont(FONT, size, weight)

    def _card(self, parent, row, pady=(0, 8), padx=18):
        f = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=14)
        f.grid(row=row, column=0, sticky="ew", padx=padx, pady=pady)
        return f

    def _q_maps(self, video):
        if video:
            ids = VIDEO_Q_IDS
            labels = [t("best") if i == "best" else VIDEO_Q_TEXT[i] for i in ids]
        else:
            ids = AUDIO_Q_IDS
            labels = [t("best") if i == "best" else f"{i} kbps" for i in ids]
        return dict(zip(ids, labels)), dict(zip(labels, ids)), labels

    def _lib_tab_label(self):
        n = self.library.count()
        return t("tab_library_n", n=n) if n > 0 else t("tab_library")

    def _update_tab_labels(self):
        dl_lbl = t("tab_download")
        lib_lbl = self._lib_tab_label()
        self.tab_lbl_dl = dl_lbl
        self.tab_lbl_lib = lib_lbl
        self.tab_id_to_lbl = {"download": dl_lbl, "library": lib_lbl}
        self.tab_lbl_to_id = {dl_lbl: "download", lib_lbl: "library"}
        self.tab_seg.configure(values=[dl_lbl, lib_lbl])
        self.tab_var.set(self.tab_id_to_lbl.get(self.active_tab, dl_lbl))

    def _init_icons(self):
        self._ico_play = ctk.CTkImage(draw_icon("play", 13), size=(13, 13))
        self._ico_pause = ctk.CTkImage(draw_icon("pause", 13), size=(13, 13))
        self._ico_prev = ctk.CTkImage(draw_icon("prev", 13), size=(13, 13))
        self._ico_next = ctk.CTkImage(draw_icon("next", 13), size=(13, 13))

    def _build(self):
        self._init_icons()
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.mode_id_to_lbl = {"video": t("mode_video"), "audio": t("mode_audio")}
        self.mode_lbl_to_id = {v: k for k, v in self.mode_id_to_lbl.items()}
        self.lang_lbl_to_code = {v: k for k, v in LANGS.items()}

        # --- row 0: header
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 8))
        head.grid_columnconfigure(1, weight=1)
        try:
            self._logo = ctk.CTkImage(Image.open(resource("icon.png")), size=(38, 38))
            ctk.CTkLabel(head, image=self._logo, text="").grid(row=0, column=0, padx=(0, 10))
        except Exception:
            pass
        tbox = ctk.CTkFrame(head, fg_color="transparent")
        tbox.grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(tbox, text=APP_NAME, font=self._font(20, "bold")).pack(anchor="w")
        ctk.CTkLabel(tbox, text=t("subtitle"), font=self._font(12), text_color=MUTED).pack(anchor="w")

        rbox = ctk.CTkFrame(head, fg_color="transparent")
        rbox.grid(row=0, column=2, sticky="e")
        self.lang_var = ctk.StringVar(value=LANGS[get_lang()])
        self.lang_menu = ctk.CTkOptionMenu(
            rbox, variable=self.lang_var, values=list(LANGS.values()),
            width=116, height=30, corner_radius=8,
            fg_color=CARD, button_color=CARD2, button_hover_color="#3a3a44",
            dropdown_fg_color=CARD2, dropdown_hover_color="#3a3a44",
            font=self._font(12), dropdown_font=self._font(12),
            dynamic_resizing=False, command=self._change_lang,
        )
        self.lang_menu.pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            rbox, text=t("support"), width=108, height=30, corner_radius=8,
            fg_color=KOFI_COLOR, hover_color=KOFI_HOVER, text_color="#ffffff",
            font=self._font(12, "bold"), command=lambda: webbrowser.open(KOFI_URL),
        ).pack(side="left")

        # --- row 1: tabs
        self.tab_lbl_dl = t("tab_download")
        self.tab_lbl_lib = self._lib_tab_label()
        self.tab_id_to_lbl = {"download": self.tab_lbl_dl, "library": self.tab_lbl_lib}
        self.tab_lbl_to_id = {self.tab_lbl_dl: "download", self.tab_lbl_lib: "library"}
        self.tab_var = ctk.StringVar(value=self.tab_id_to_lbl.get(self.active_tab, self.tab_lbl_dl))
        self.tab_seg = ctk.CTkSegmentedButton(
            self, values=[self.tab_lbl_dl, self.tab_lbl_lib], variable=self.tab_var, height=34,
            font=self._font(13, "bold"), selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
            unselected_color=CARD, unselected_hover_color=CARD2, fg_color=CARD,
            command=self._on_tab_click,
        )
        self.tab_seg.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 8))

        # --- row 2: content container
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=2, column=0, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self._build_download_view()
        self._build_library_view()

        # --- row 3: inline audio mini-player bar
        self._build_audio_bar()
        if self.cur_audio_id and self.library.get(self.cur_audio_id):
            self._update_audio_bar_info(self.library.get(self.cur_audio_id))
            self.audio_bar.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 6))

        # --- row 4: footer
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=4, column=0, sticky="ew", padx=18, pady=(4, 10))
        foot.grid_columnconfigure(0, weight=1)
        self.tools_lbl = ctk.CTkLabel(foot, text="", anchor="w", font=self._font(11), text_color=MUTED)
        self.tools_lbl.grid(row=0, column=0, sticky="w")
        self.install_btn = ctk.CTkButton(
            foot, text=t("install"), width=90, height=24, corner_radius=6,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, font=self._font(11),
            command=self.install_tools,
        )
        self.app_upd_btn = ctk.CTkButton(
            foot, text="", height=24, width=10, corner_radius=6,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#ffffff",
            font=self._font(11, "bold"),
            command=lambda: self.app_update and webbrowser.open(self.app_update[1]),
        )
        self.upd_btn = ctk.CTkButton(
            foot, text=t("upd_btn", v=YTDLP_VERSION), height=24, width=10,
            corner_radius=6, fg_color="transparent", hover_color=CARD2,
            text_color=MUTED, font=self._font(11),
            command=lambda: self.update_ytdlp(manual=True),
        )
        self.upd_btn.grid(row=0, column=3, sticky="e")

        self.hints_lbl = ctk.CTkLabel(
            foot, text="", anchor="w", justify="left", wraplength=620,
            font=self._font(11), text_color="#f4a261",
        )
        self._render_upd_btn()
        self._render_app_update()

    def _build_download_view(self):
        v = ctk.CTkFrame(self.content, fg_color="transparent")
        v.grid_columnconfigure(0, weight=1)
        self.dl_view = v

        # --- url input
        c = self._card(v, 0)
        c.grid_columnconfigure(0, weight=1)
        self.url_var = ctk.StringVar()
        self.url_entry = ctk.CTkEntry(
            c, textvariable=self.url_var, height=40, corner_radius=10,
            placeholder_text=t("url_placeholder"), font=self._font(13),
            fg_color=CARD2, border_width=0,
        )
        self.url_entry.grid(row=0, column=0, sticky="ew", padx=(12, 6), pady=10)
        self.url_entry.bind("<Return>", lambda e: self.start())
        ctk.CTkButton(
            c, text=t("paste"), width=92, height=40, corner_radius=10, fg_color=CARD2,
            hover_color="#3a3a44", font=self._font(13), command=self.paste,
        ).grid(row=0, column=1, padx=(0, 6))
        ctk.CTkButton(
            c, text="✕", width=40, height=40, corner_radius=10, fg_color=CARD2,
            hover_color="#3a3a44", command=self.clear_url,
        ).grid(row=0, column=2, padx=(0, 12))
        self.url_var.trace_add("write", lambda *a: self._schedule_preview())

        # --- preview
        self.prev = self._card(v, 1)
        self.prev.grid_columnconfigure(1, weight=1)
        self.thumb_lbl = ctk.CTkLabel(
            self.prev, text="", width=160, height=90, fg_color=CARD2, corner_radius=10,
        )
        self.thumb_lbl.grid(row=0, column=0, rowspan=2, padx=12, pady=10)
        self.p_title = ctk.CTkLabel(
            self.prev, text=t("preview_title"), anchor="w", justify="left",
            wraplength=420, font=self._font(14, "bold"),
        )
        self.p_title.grid(row=0, column=1, sticky="sw", padx=(0, 12), pady=(10, 0))
        self.p_meta = ctk.CTkLabel(
            self.prev, text=t("preview_meta"), anchor="w", justify="left",
            wraplength=420, font=self._font(12), text_color=MUTED,
        )
        self.p_meta.grid(row=1, column=1, sticky="nw", padx=(0, 12), pady=(2, 10))

        # --- options
        o = self._card(v, 2)
        o.grid_columnconfigure(1, weight=1)
        lbl = dict(font=self._font(13), text_color=MUTED, anchor="w")
        menu = dict(
            height=34, corner_radius=8, fg_color=CARD2, button_color=CARD2,
            button_hover_color="#3a3a44", dropdown_fg_color=CARD2, dropdown_hover_color="#3a3a44",
            font=self._font(13), dropdown_font=self._font(13), dynamic_resizing=False,
        )

        ctk.CTkLabel(o, text=t("what"), **lbl).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 5))
        self.mode_var = ctk.StringVar(value=self.mode_id_to_lbl[self.s["mode"]])
        ctk.CTkSegmentedButton(
            o, values=list(self.mode_id_to_lbl.values()), variable=self.mode_var, height=34,
            font=self._font(13, "bold"), selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
            unselected_color=CARD2, unselected_hover_color="#3a3a44", fg_color=CARD2,
            command=lambda val: self._apply_mode(),
        ).grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=(10, 5))

        ctk.CTkLabel(o, text=t("format"), **lbl).grid(row=1, column=0, sticky="w", padx=14, pady=5)
        self.fmt_var = ctk.StringVar()
        self.fmt_menu = ctk.CTkOptionMenu(o, variable=self.fmt_var, command=lambda val: self._on_fmt(), **menu)
        self.fmt_menu.grid(row=1, column=1, sticky="ew", padx=(0, 14), pady=5)

        ctk.CTkLabel(o, text=t("quality"), **lbl).grid(row=2, column=0, sticky="w", padx=14, pady=5)
        self.q_var = ctk.StringVar()
        self.q_menu = ctk.CTkOptionMenu(o, variable=self.q_var, command=lambda val: self._save(), **menu)
        self.q_menu.grid(row=2, column=1, sticky="ew", padx=(0, 14), pady=5)

        ctk.CTkLabel(o, text=t("folder"), **lbl).grid(row=3, column=0, sticky="w", padx=14, pady=5)
        fbox = ctk.CTkFrame(o, fg_color="transparent")
        fbox.grid(row=3, column=1, sticky="ew", padx=(0, 14), pady=5)
        fbox.grid_columnconfigure(0, weight=1)
        self.folder_var = ctk.StringVar(value=self.s["folder"])
        ctk.CTkEntry(
            fbox, textvariable=self.folder_var, height=34, corner_radius=8,
            fg_color=CARD2, border_width=0, font=self._font(12),
        ).grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(
            fbox, text=t("change"), width=82, height=34, corner_radius=8, fg_color=CARD2,
            hover_color="#3a3a44", font=self._font(12), command=self.pick_folder,
        ).grid(row=0, column=1, padx=(6, 0))
        ctk.CTkButton(
            fbox, text="📂", width=38, height=34, corner_radius=8, fg_color=CARD2,
            hover_color="#3a3a44", command=self.open_folder,
        ).grid(row=0, column=2, padx=(6, 0))

        chk = ctk.CTkFrame(o, fg_color="transparent")
        chk.grid(row=4, column=0, columnspan=2, sticky="ew", padx=14, pady=(6, 10))
        chk.grid_columnconfigure((0, 1), weight=1)
        cb = dict(
            font=self._font(12), fg_color=ACCENT, hover_color=ACCENT_HOVER, corner_radius=6,
            border_width=2, checkbox_width=20, checkbox_height=20, command=self._save,
        )
        self.thumb_var = ctk.BooleanVar(value=self.s["thumb"])
        self.subs_var = ctk.BooleanVar(value=self.s["subs"])
        self.pl_var = ctk.BooleanVar(value=self.s["playlist"])
        self.compat_var = ctk.BooleanVar(value=self.s["compat"])
        self.cb_thumb = ctk.CTkCheckBox(chk, text=t("thumb_tags"), variable=self.thumb_var, **cb)
        self.cb_thumb.grid(row=0, column=0, sticky="w", pady=4)
        self.cb_subs = ctk.CTkCheckBox(chk, text=t("subs"), variable=self.subs_var, **cb)
        self.cb_subs.grid(row=0, column=1, sticky="w", pady=4)
        ctk.CTkCheckBox(
            chk, text=t("playlist"), variable=self.pl_var,
            **{**cb, "command": self._on_playlist_toggle},
        ).grid(row=1, column=0, sticky="w", pady=4)
        self.cb_compat = ctk.CTkCheckBox(chk, text=t("compat"), variable=self.compat_var, **cb)
        self.cb_compat.grid(row=1, column=1, sticky="w", pady=4)

        # --- action + progress
        act = ctk.CTkFrame(v, fg_color="transparent")
        act.grid(row=3, column=0, sticky="ew", padx=18, pady=(2, 0))
        act.grid_columnconfigure(0, weight=1)
        self.dl_btn = ctk.CTkButton(
            act, text=t("download"), height=46, corner_radius=12, fg_color=ACCENT,
            hover_color=ACCENT_HOVER, font=self._font(16, "bold"), command=self.start,
        )
        self.dl_btn.grid(row=0, column=0, sticky="ew")
        self.cancel_btn = ctk.CTkButton(
            act, text=t("stop"), width=96, height=46, corner_radius=12,
            fg_color=CARD2, hover_color="#3a3a44", font=self._font(14), command=self.cancel,
        )

        self.bar = ctk.CTkProgressBar(v, height=8, corner_radius=4, progress_color=ACCENT, fg_color=CARD2)
        self.bar.grid(row=4, column=0, sticky="ew", padx=18, pady=(10, 4))
        self._bar(0)

        srow = ctk.CTkFrame(v, fg_color="transparent")
        srow.grid(row=5, column=0, sticky="ew", padx=20, pady=(4, 4))
        srow.grid_columnconfigure(0, weight=1)
        self.status = ctk.CTkLabel(
            srow, text=t("ready"), anchor="w", justify="left", wraplength=380,
            font=self._font(12), text_color=MUTED,
        )
        self.status.grid(row=0, column=0, sticky="w")
        self.play_last_btn = ctk.CTkButton(
            srow, text=t("play_now"), image=self._ico_play, compound="left",
            height=26, corner_radius=7, width=10,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#ffffff",
            font=self._font(11, "bold"),
            command=lambda: self.last_item_id and self._play_item(self.last_item_id),
        )
        self.show_file_btn = ctk.CTkButton(
            srow, text=t("show_file"), height=26, corner_radius=7, width=10,
            fg_color=CARD2, hover_color="#3a3a44", font=self._font(11),
            command=self._show_in_folder,
        )
        if self.show_btn_visible:
            if self.last_item_id and self.library.get(self.last_item_id):
                self.play_last_btn.grid(row=0, column=1, sticky="e", padx=(8, 0))
            self.show_file_btn.grid(row=0, column=2, sticky="e", padx=(6, 0))

    def _build_library_view(self):
        v = ctk.CTkFrame(self.content, fg_color="transparent")
        v.grid_columnconfigure(0, weight=1)
        v.grid_rowconfigure(2, weight=1)
        self.lib_view = v

        # --- row 0: search + filter + sort
        tb1 = ctk.CTkFrame(v, fg_color="transparent")
        tb1.grid(row=0, column=0, sticky="ew", padx=18, pady=(0, 6))
        tb1.grid_columnconfigure(0, weight=1)

        self.lib_search_entry = ctk.CTkEntry(
            tb1, height=34, corner_radius=9, placeholder_text=t("lib_search"),
            fg_color=CARD, border_width=0, font=self._font(12),
        )
        self.lib_search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        if self.lib_query:
            self.lib_search_entry.insert(0, self.lib_query)
        self.lib_search_entry.bind("<KeyRelease>", self._on_lib_search)

        self.lib_flt_id_to_lbl = {"all": t("lib_all"), "video": t("lib_video"), "audio": t("lib_audio")}
        self.lib_flt_lbl_to_id = {val: k for k, val in self.lib_flt_id_to_lbl.items()}
        self.lib_flt_var = ctk.StringVar(value=self.lib_flt_id_to_lbl.get(self.lib_filter, t("lib_all")))
        ctk.CTkSegmentedButton(
            tb1, values=list(self.lib_flt_id_to_lbl.values()), variable=self.lib_flt_var,
            height=34, width=216, dynamic_resizing=False, font=self._font(12, "bold"),
            selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
            unselected_color=CARD, unselected_hover_color=CARD2, fg_color=CARD,
            command=self._on_lib_filter,
        ).grid(row=0, column=1, padx=(0, 6))

        self.lib_sort_id_to_lbl = {
            "newest": t("sort_newest"),
            "oldest": t("sort_oldest"),
            "name": t("sort_name"),
            "size": t("sort_size"),
        }
        self.lib_sort_lbl_to_id = {val: k for k, val in self.lib_sort_id_to_lbl.items()}
        self.lib_sort_var = ctk.StringVar(value=self.lib_sort_id_to_lbl.get(self.lib_sort, t("sort_newest")))
        ctk.CTkOptionMenu(
            tb1, variable=self.lib_sort_var, values=list(self.lib_sort_id_to_lbl.values()),
            width=128, height=34, corner_radius=9,
            fg_color=CARD, button_color=CARD2, button_hover_color="#3a3a44",
            dropdown_fg_color=CARD2, dropdown_hover_color="#3a3a44",
            font=self._font(12), dropdown_font=self._font(12),
            dynamic_resizing=False, command=self._on_lib_sort,
        ).grid(row=0, column=2)

        # --- row 1: stats + add folder / refresh
        tb2 = ctk.CTkFrame(v, fg_color="transparent")
        tb2.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 6))
        tb2.grid_columnconfigure(0, weight=1)
        self.lib_stats_lbl = ctk.CTkLabel(
            tb2, text="", anchor="w", font=self._font(12), text_color=MUTED,
        )
        self.lib_stats_lbl.grid(row=0, column=0, sticky="w")
        self.lib_add_btn = ctk.CTkButton(
            tb2, text=t("lib_add_folder"), width=88, height=28, corner_radius=8,
            fg_color=CARD, hover_color=CARD2, font=self._font(12),
            command=self._lib_pick_and_scan,
        )
        self.lib_add_btn.grid(row=0, column=1, padx=(6, 0))
        self.lib_ref_btn = ctk.CTkButton(
            tb2, text=t("lib_refresh"), width=98, height=28, corner_radius=8,
            fg_color=CARD, hover_color=CARD2, font=self._font(12),
            command=self._lib_refresh_all,
        )
        self.lib_ref_btn.grid(row=0, column=2, padx=(6, 0))

        # --- row 2: scrollable cards
        self.lib_scroll = ctk.CTkScrollableFrame(
            v, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=CARD2, scrollbar_button_hover_color="#3a3a44",
        )
        self.lib_scroll.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 6))
        self.lib_scroll.grid_columnconfigure(0, weight=1)

    def _build_audio_bar(self):
        bar = ctk.CTkFrame(
            self, fg_color=CARD, corner_radius=12,
            border_width=1, border_color="#32323e",
        )
        bar.grid_columnconfigure(0, weight=1)
        self.audio_bar = bar

        top = ctk.CTkFrame(bar, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=10, pady=(7, 2))
        top.grid_columnconfigure(1, weight=1)

        self.ab_cover = ctk.CTkLabel(top, text="", width=40, height=40, fg_color=CARD2, corner_radius=8)
        self.ab_cover.grid(row=0, column=0, rowspan=2, padx=(0, 10))
        self.ab_title = ctk.CTkLabel(top, text="", anchor="w", font=self._font(12, "bold"))
        self.ab_title.grid(row=0, column=1, sticky="ew")
        self.ab_meta = ctk.CTkLabel(top, text="", anchor="w", font=self._font(11), text_color=MUTED)
        self.ab_meta.grid(row=1, column=1, sticky="ew")

        ctrls = ctk.CTkFrame(top, fg_color="transparent")
        ctrls.grid(row=0, column=2, rowspan=2, sticky="e", padx=(8, 0))
        ib = dict(width=30, height=28, corner_radius=7, fg_color=CARD2, hover_color="#3a3a44", font=self._font(12))
        ctk.CTkButton(ctrls, text="", image=self._ico_prev, command=lambda: self._step_audio(-1), **ib).pack(side="left", padx=2)
        self.ab_play_btn = ctk.CTkButton(
            ctrls, text="",
            image=self._ico_pause if (self.audio_engine.is_playing() and not self.audio_engine.is_paused()) else self._ico_play,
            width=36, height=28, corner_radius=7, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            command=self._toggle_inline_audio,
        )
        self.ab_play_btn.pack(side="left", padx=2)
        ctk.CTkButton(ctrls, text="", image=self._ico_next, command=lambda: self._step_audio(1), **ib).pack(side="left", padx=2)

        ctk.CTkLabel(ctrls, text="♪", font=self._font(12), text_color=MUTED).pack(side="left", padx=(8, 2))
        self.ab_vol = ctk.CTkSlider(
            ctrls, from_=0, to=1, width=76, height=14,
            progress_color=ACCENT, button_color=ACCENT, button_hover_color=ACCENT_HOVER,
            command=self._on_audio_vol,
        )
        self.ab_vol.set(self.s.get("volume", 0.85))
        self.ab_vol.pack(side="left", padx=(0, 6))

        ctk.CTkButton(ctrls, text="↗", command=self._expand_audio_to_player, **ib).pack(side="left", padx=2)
        ctk.CTkButton(ctrls, text="✕", command=self._stop_inline_audio, **ib).pack(side="left", padx=(2, 0))

        bot = ctk.CTkFrame(bar, fg_color="transparent")
        bot.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 7))
        bot.grid_columnconfigure(1, weight=1)
        self.ab_cur = ctk.CTkLabel(bot, text="0:00", width=40, font=self._font(10), text_color=MUTED)
        self.ab_cur.grid(row=0, column=0)
        self.ab_seek = ctk.CTkSlider(
            bot, from_=0, to=1000, height=14,
            progress_color=ACCENT, button_color=ACCENT, button_hover_color=ACCENT_HOVER,
            command=self._on_seek_drag,
        )
        self.ab_seek.set(0)
        self.ab_seek.grid(row=0, column=1, sticky="ew", padx=8)
        self.ab_seek.bind("<ButtonPress-1>", self._on_seek_press, add="+")
        self.ab_seek.bind("<ButtonRelease-1>", self._on_seek_release, add="+")
        self.ab_dur = ctk.CTkLabel(bot, text="0:00", width=40, font=self._font(10), text_color=MUTED)
        self.ab_dur.grid(row=0, column=2)

    # ------------------------------------------------------------ tab & library UI
    def _on_tab_click(self, label):
        tid = self.tab_lbl_to_id.get(label, "download")
        self._switch_tab(tid)

    def _switch_tab(self, tid):
        self.active_tab = tid if tid in ("download", "library") else "download"
        self.tab_var.set(self.tab_id_to_lbl[self.active_tab])
        if self.active_tab == "library":
            self.dl_view.grid_remove()
            self.lib_view.grid(row=0, column=0, sticky="nsew")
            self._render_library()
        else:
            self.lib_view.grid_remove()
            self.dl_view.grid(row=0, column=0, sticky="nsew")

    def _on_lib_search(self, _event=None):
        q = self.lib_search_entry.get().strip()
        if q == self.lib_query:
            return
        self.lib_query = q
        self.lib_limit = LIB_PAGE_SIZE
        if self._lib_search_after:
            try:
                self.after_cancel(self._lib_search_after)
            except Exception:
                pass
        self._lib_search_after = self.after(200, self._render_library)

    def _on_lib_filter(self, label):
        self.lib_filter = self.lib_flt_lbl_to_id.get(label, "all")
        self.lib_limit = LIB_PAGE_SIZE
        self._render_library()

    def _on_lib_sort(self, label):
        self.lib_sort = self.lib_sort_lbl_to_id.get(label, "newest")
        self._render_library()

    def _lib_load_more(self):
        self.lib_limit += LIB_PAGE_SIZE
        self._render_library()

    def _get_lib_thumb(self, item, size=(112, 63), radius=14):
        tp = self.library.thumb_path(item)
        mtime = tp.stat().st_mtime if tp else 0
        key = (item["id"], mtime, size[0], size[1])
        cached = self._lib_thumbs.get(key)
        if cached:
            return cached
        img = None
        if tp:
            try:
                raw = Image.open(tp).convert("RGB")
                tw, th = size[0] * 2, size[1] * 2
                r = max(tw / raw.width, th / raw.height)
                nw, nh = max(tw, int(raw.width * r + 0.5)), max(th, int(raw.height * r + 0.5))
                raw = raw.resize((nw, nh), Image.LANCZOS)
                l, top = (nw - tw) // 2, (nh - th) // 2
                img = rounded(raw.crop((l, top, l + tw, top + th)), radius)
            except Exception:
                img = None
        if img is None:
            img = make_placeholder_thumb(item.get("kind", "video"), item.get("ext", ""), (size[0] * 2, size[1] * 2), radius)
        ctk_img = ctk.CTkImage(img, size=size)
        self._lib_thumbs[key] = ctk_img
        return ctk_img

    def _render_library(self):
        self._lib_search_after = None
        self._update_tab_labels()
        for w in self.lib_scroll.winfo_children():
            w.destroy()
        self._lib_cards.clear()
        self._lib_play_btns.clear()

        items = self.library.list_items(self.lib_filter, self.lib_query, self.lib_sort)
        total_size = sum(it.get("size") or 0 for it in items)
        if self.lib_scanning and self.lib_scan_msg:
            self.lib_stats_lbl.configure(text=self.lib_scan_msg, text_color="#f4a261")
        else:
            self.lib_stats_lbl.configure(
                text=t("lib_stats", n=len(items), size=fmt_bytes(total_size) if total_size else f"0 {t('units').split(',')[0]}"),
                text_color=MUTED,
            )

        if not items:
            if self.library.count() == 0:
                ec = ctk.CTkFrame(self.lib_scroll, fg_color=CARD, corner_radius=14)
                ec.grid(row=0, column=0, sticky="ew", padx=6, pady=24)
                ctk.CTkLabel(ec, text=t("lib_empty_title"), font=self._font(16, "bold")).pack(pady=(28, 6))
                ctk.CTkLabel(
                    ec, text=t("lib_empty_sub"), font=self._font(12), text_color=MUTED,
                    wraplength=460, justify="center",
                ).pack(padx=24, pady=(0, 18))
                brow = ctk.CTkFrame(ec, fg_color="transparent")
                brow.pack(pady=(0, 28))
                ctk.CTkButton(
                    brow, text=t("lib_scan_dl"), height=36, corner_radius=10,
                    fg_color=ACCENT, hover_color=ACCENT_HOVER, font=self._font(13, "bold"),
                    command=lambda: self._lib_start_scan(self.folder_var.get().strip() or DEFAULTS["folder"]),
                ).pack(side="left", padx=6)
                ctk.CTkButton(
                    brow, text=t("lib_pick_folder"), height=36, corner_radius=10,
                    fg_color=CARD2, hover_color="#3a3a44", font=self._font(13),
                    command=self._lib_pick_and_scan,
                ).pack(side="left", padx=6)
            else:
                ctk.CTkLabel(
                    self.lib_scroll, text=t("lib_no_match"),
                    font=self._font(13), text_color=MUTED,
                ).grid(row=0, column=0, pady=40)
            return

        shown = items[:self.lib_limit]
        is_audio_playing = self.audio_engine.is_playing() and not self.audio_engine.is_paused()

        for row, it in enumerate(shown):
            iid = it["id"]
            exists = it.get("exists", True)
            is_active = iid == self.cur_audio_id

            card = ctk.CTkFrame(
                self.lib_scroll, fg_color=CARD if exists else "#1a1a20", corner_radius=12,
                border_width=2 if is_active else 0,
                border_color=ACCENT if is_active else CARD,
            )
            card.grid(row=row, column=0, sticky="ew", padx=6, pady=(0, 7))
            card.grid_columnconfigure(1, weight=1)
            self._lib_cards[iid] = card

            thumb_img = self._get_lib_thumb(it, size=(112, 63), radius=14)
            t_lbl = ctk.CTkLabel(card, image=thumb_img, text="", cursor="hand2" if exists else "arrow")
            t_lbl.grid(row=0, column=0, rowspan=2, padx=10, pady=9)

            title = it.get("title") or ""
            if len(title) > 58:
                title = title[:55] + "…"
            name_lbl = ctk.CTkLabel(
                card, text=title, anchor="w", justify="left",
                font=self._font(13, "bold"),
                text_color="#f1f1f5" if exists else MUTED,
                cursor="hand2" if exists else "arrow",
            )
            name_lbl.grid(row=0, column=1, sticky="sw", padx=(0, 8), pady=(11, 0))

            if exists:
                parts = [it.get("channel")]
                if it.get("duration"):
                    parts.append(fmt_time(it["duration"]))
                if it.get("ext"):
                    parts.append(it["ext"])
                if it.get("resolution"):
                    parts.append(it["resolution"])
                if it.get("size"):
                    parts.append(fmt_bytes(it["size"]))
                meta = " · ".join(p for p in parts if p)
                meta_color = MUTED
            else:
                meta = f"⚠ {t('lib_missing')} · {it.get('ext', '')}"
                meta_color = "#f4a261"

            meta_lbl = ctk.CTkLabel(
                card, text=meta, anchor="w", justify="left",
                font=self._font(11), text_color=meta_color,
                cursor="hand2" if exists else "arrow",
            )
            meta_lbl.grid(row=1, column=1, sticky="nw", padx=(0, 8), pady=(2, 11))

            if exists:
                for w in (t_lbl, name_lbl, meta_lbl):
                    w.bind("<Button-1>", lambda e, _id=iid: self._play_item(_id))

            btns = ctk.CTkFrame(card, fg_color="transparent")
            btns.grid(row=0, column=2, rowspan=2, padx=(4, 10), sticky="e")

            if exists:
                p_icon = self._ico_pause if (is_active and is_audio_playing) else self._ico_play
                p_btn = ctk.CTkButton(
                    btns, text="", image=p_icon, width=32, height=30, corner_radius=8,
                    fg_color=ACCENT if is_active else CARD2,
                    hover_color=ACCENT_HOVER if is_active else "#3a3a44",
                    command=lambda _id=iid: self._play_item(_id),
                )
                p_btn.pack(side="left", padx=2)
                self._lib_play_btns[iid] = p_btn

                ctk.CTkButton(
                    btns, text="📂", width=32, height=30, corner_radius=8,
                    fg_color=CARD2, hover_color="#3a3a44", font=self._font(12),
                    command=lambda _p=it["path"]: self._reveal_path(_p),
                ).pack(side="left", padx=2)
                ctk.CTkButton(
                    btns, text="✕", width=30, height=30, corner_radius=8,
                    fg_color=CARD2, hover_color="#4a2628", font=self._font(12),
                    command=lambda _it=it: self._confirm_delete(_it),
                ).pack(side="left", padx=2)
            else:
                if it.get("url"):
                    ctk.CTkButton(
                        btns, text="↻", width=32, height=30, corner_radius=8,
                        fg_color=ACCENT, hover_color=ACCENT_HOVER, font=self._font(13, "bold"),
                        command=lambda _u=it["url"]: self._redownload_url(_u),
                    ).pack(side="left", padx=2)
                ctk.CTkButton(
                    btns, text="✕", width=30, height=30, corner_radius=8,
                    fg_color=CARD2, hover_color="#4a2628", font=self._font(12),
                    command=lambda _id=iid: self._remove_item(_id, False),
                ).pack(side="left", padx=2)

        rem = len(items) - len(shown)
        if rem > 0:
            ctk.CTkButton(
                self.lib_scroll, text=t("lib_load_more", n=rem), height=34, corner_radius=10,
                fg_color=CARD, hover_color=CARD2, font=self._font(12, "bold"),
                command=self._lib_load_more,
            ).grid(row=len(shown), column=0, pady=(4, 10))

    def _update_active_card_styles(self):
        is_audio_playing = self.audio_engine.is_playing() and not self.audio_engine.is_paused()
        for iid, card in self._lib_cards.items():
            is_active = iid == self.cur_audio_id
            card.configure(
                border_width=2 if is_active else 0,
                border_color=ACCENT if is_active else CARD,
            )
            btn = self._lib_play_btns.get(iid)
            if btn:
                btn.configure(
                    image=self._ico_pause if (is_active and is_audio_playing) else self._ico_play,
                    fg_color=ACCENT if is_active else CARD2,
                    hover_color=ACCENT_HOVER if is_active else "#3a3a44",
                )

    def _reveal_path(self, path):
        if path and os.path.exists(path):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])

    def _redownload_url(self, url):
        self.url_var.set(url)
        self._switch_tab("download")

    def _remove_item(self, item_id, delete_file):
        if item_id == self.cur_audio_id:
            self._stop_inline_audio()
        self.library.remove(item_id, delete_file=delete_file)
        self.media_server.notify_refresh(self._current_queue())
        self._render_library()

    def _confirm_delete(self, item):
        dlg = ctk.CTkToplevel(self, fg_color=BG)
        dlg.title(t("del_title"))
        dlg.geometry("420x180")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()
        try:
            dlg.iconbitmap(str(resource("icon.ico")))
        except Exception:
            pass
        dlg.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - 420) // 2
        y = self.winfo_rooty() + (self.winfo_height() - 180) // 2
        dlg.geometry(f"420x180+{max(0, x)}+{max(0, y)}")

        name = item.get("title") or ""
        if len(name) > 52:
            name = name[:49] + "…"
        ctk.CTkLabel(
            dlg, text=t("del_title"), font=self._font(15, "bold"),
        ).pack(pady=(20, 6), padx=20)
        ctk.CTkLabel(
            dlg, text=t("del_msg", name=name), font=self._font(12),
            text_color=MUTED, wraplength=380, justify="center",
        ).pack(pady=(0, 20), padx=20)

        brow = ctk.CTkFrame(dlg, fg_color="transparent")
        brow.pack(pady=(0, 16))
        ctk.CTkButton(
            brow, text=t("del_from_list"), height=34, corner_radius=9,
            fg_color=CARD2, hover_color="#3a3a44", font=self._font(12, "bold"),
            command=lambda: (dlg.destroy(), self._remove_item(item["id"], False)),
        ).pack(side="left", padx=5)
        ctk.CTkButton(
            brow, text=t("del_from_disk"), height=34, corner_radius=9,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, font=self._font(12, "bold"),
            command=lambda: (dlg.destroy(), self._remove_item(item["id"], True)),
        ).pack(side="left", padx=5)
        ctk.CTkButton(
            brow, text=t("del_cancel"), width=80, height=34, corner_radius=9,
            fg_color="transparent", hover_color=CARD2, text_color=MUTED, font=self._font(12),
            command=dlg.destroy,
        ).pack(side="left", padx=5)

    def _lib_pick_and_scan(self):
        if self.lib_scanning:
            return
        d = filedialog.askdirectory(initialdir=self.folder_var.get() or str(Path.home()))
        if d:
            self._lib_start_scan(os.path.normpath(d))

    def _lib_start_scan(self, folder):
        if self.lib_scanning or not folder:
            return
        self.lib_scanning = True
        self.lib_scan_cancel.clear()
        self.lib_add_btn.configure(state="disabled")
        self.lib_ref_btn.configure(state="disabled")
        self.lib_scan_msg = t("lib_scanning", n=0)
        self.lib_stats_lbl.configure(text=self.lib_scan_msg, text_color="#f4a261")

        def work():
            def prog(added, _scanned):
                self.msgs.put(("lib_scan_prog", added))
            added = self.library.scan_folder(folder, self.ffmpeg, on_progress=prog, cancel_event=self.lib_scan_cancel)
            self.msgs.put(("lib_scan_done", added))

        threading.Thread(target=work, daemon=True).start()

    def _lib_refresh_all(self):
        if self.lib_scanning:
            return
        self.lib_scanning = True
        self.lib_scan_cancel.clear()
        self.lib_add_btn.configure(state="disabled")
        self.lib_ref_btn.configure(state="disabled")
        self.lib_scan_msg = t("lib_scanning", n=0)
        self.lib_stats_lbl.configure(text=self.lib_scan_msg, text_color="#f4a261")

        def work():
            def prog(added, _scanned):
                self.msgs.put(("lib_scan_prog", added))
            added, _missing = self.library.refresh_all(self.ffmpeg, on_progress=prog, cancel_event=self.lib_scan_cancel)
            self.msgs.put(("lib_scan_done", added))

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ playback
    def _current_queue(self):
        items = self.library.list_items(self.lib_filter, self.lib_query, self.lib_sort)
        return [it for it in items if it.get("exists")]

    def _update_audio_bar_info(self, item):
        if not item:
            return
        cover = self._get_lib_thumb(item, size=(40, 40), radius=10)
        self._ab_cover_img = cover
        self.ab_cover.configure(image=cover)
        title = item.get("title") or ""
        if len(title) > 46:
            title = title[:43] + "…"
        self.ab_title.configure(text=title)
        meta = " · ".join(p for p in (item.get("channel"), item.get("ext")) if p)
        self.ab_meta.configure(text=meta)
        dur = item.get("duration") or 0
        self.ab_dur.configure(text=fmt_time(dur))
        playing = self.audio_engine.is_playing() and not self.audio_engine.is_paused()
        self.ab_play_btn.configure(image=self._ico_pause if playing else self._ico_play)

    def _play_item(self, item_id):
        it = self.library.get(item_id)
        if not it or not os.path.exists(it["path"]):
            self._render_library()
            return
        queue_items = self._current_queue()
        if all(x["id"] != item_id for x in queue_items):
            queue_items = [x for x in self.library.list_items("all", "", self.lib_sort) if x.get("exists")]

        if it.get("kind") == "audio" and self.audio_engine.available():
            if self.cur_audio_id == item_id and self.audio_engine.is_playing():
                paused = self.audio_engine.toggle_pause()
                self.ab_play_btn.configure(image=self._ico_play if paused else self._ico_pause)
                self._update_active_card_styles()
                return
            self.media_server.pause_external()
            if self.audio_engine.play(it["path"], it.get("duration")):
                self.cur_audio_id = item_id
                self._update_audio_bar_info(it)
                self.ab_cur.configure(text="0:00")
                self.ab_seek.set(0)
                self.audio_bar.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 6))
                self._update_active_card_styles()
                return

        self.audio_engine.pause()
        if self.cur_audio_id:
            self.ab_play_btn.configure(image=self._ico_play)
        self._update_active_card_styles()
        self.media_server.open_item(item_id, queue_items)

    def _toggle_inline_audio(self):
        if not self.cur_audio_id:
            return
        if self.audio_engine.is_playing():
            paused = self.audio_engine.toggle_pause()
            if not paused:
                self.media_server.pause_external()
            self.ab_play_btn.configure(image=self._ico_play if paused else self._ico_pause)
            self._update_active_card_styles()
        else:
            it = self.library.get(self.cur_audio_id)
            if it and os.path.exists(it["path"]):
                self.media_server.pause_external()
                self.audio_engine.play(it["path"], it.get("duration"))
                self.ab_play_btn.configure(image=self._ico_pause)
                self._update_active_card_styles()

    def _stop_inline_audio(self):
        self.audio_engine.stop()
        self.cur_audio_id = None
        self.audio_bar.grid_remove()
        self._update_active_card_styles()

    def _step_audio(self, delta, stop_if_single=False):
        q = [it for it in self._current_queue() if it.get("kind") == "audio"]
        if not q:
            q = [it for it in self.library.list_items("audio", "", self.lib_sort) if it.get("exists")]
        if not q:
            return
        if stop_if_single and len(q) <= 1:
            self.ab_play_btn.configure(image=self._ico_play)
            self._update_active_card_styles()
            return
        ids = [it["id"] for it in q]
        idx = ids.index(self.cur_audio_id) if self.cur_audio_id in ids else -1
        nxt = ids[(idx + delta) % len(ids)]
        self._play_item(nxt)

    def _expand_audio_to_player(self):
        if not self.cur_audio_id:
            return
        self.audio_engine.pause()
        self.ab_play_btn.configure(image=self._ico_play)
        self._update_active_card_styles()
        q = self._current_queue()
        if all(x["id"] != self.cur_audio_id for x in q):
            q = [x for x in self.library.list_items("all", "", self.lib_sort) if x.get("exists")]
        self.media_server.open_item(self.cur_audio_id, q)

    def _on_audio_vol(self, val):
        v = max(0.0, min(1.0, float(val)))
        self.audio_engine.set_volume(v)
        self.s["volume"] = round(v, 3)
        if not self._autotest:
            save_settings(self.s)

    def _on_seek_drag(self, val):
        if not self.cur_audio_id:
            return
        dur = self.audio_engine.duration or 0
        if dur > 0:
            self.ab_cur.configure(text=fmt_time((float(val) / 1000.0) * dur))

    def _on_seek_press(self, _event=None):
        self.audio_seeking = True

    def _on_seek_release(self, _event=None):
        self.audio_seeking = False
        if not self.cur_audio_id:
            return
        dur = self.audio_engine.duration or 0
        if dur <= 0:
            return
        sec = (self.ab_seek.get() / 1000.0) * dur
        self.ab_cur.configure(text=fmt_time(sec))
        if self._seek_after:
            try:
                self.after_cancel(self._seek_after)
            except Exception:
                pass
        self._seek_after = self.after(40, lambda _s=sec: self._commit_seek(_s))

    def _commit_seek(self, sec):
        self._seek_after = None
        if self.cur_audio_id:
            self.audio_engine.seek(sec)

    # ------------------------------------------------------------ UI state
    def _mode_id(self):
        return self.mode_lbl_to_id.get(self.mode_var.get(), "video")

    def _apply_mode(self, save=True):
        video = self._mode_id() == "video"
        fmts = VIDEO_FORMATS if video else AUDIO_FORMATS
        self._q_id_to_lbl, self._q_lbl_to_id, qs = self._q_maps(video)
        self.fmt_menu.configure(values=fmts)
        self.q_menu.configure(values=qs)
        f = self.s["vformat" if video else "aformat"]
        q = self.s["vquality" if video else "aquality"]
        self.fmt_var.set(f if f in fmts else fmts[0])
        self.q_var.set(self._q_id_to_lbl.get(q, qs[0]))
        self._on_fmt(save=save)

    def _on_fmt(self, save=True):
        video = self._mode_id() == "video"
        f = self.fmt_var.get()
        lossless = f in ("FLAC", "WAV")
        self.q_menu.configure(state="disabled" if lossless else "normal")
        if lossless:
            self.q_var.set(t("best"))
        self.cb_subs.configure(state="normal" if video else "disabled")
        self.cb_compat.configure(state="normal" if video and f != "WEBM" else "disabled")
        self.cb_thumb.configure(state="disabled" if f in ("WEBM", "WAV") else "normal")
        if save:
            self._save()

    def _save(self):
        mode = self._mode_id()
        video = mode == "video"
        self.s.update(
            mode=mode,
            folder=self.folder_var.get(),
            thumb=self.thumb_var.get(),
            subs=self.subs_var.get(),
            playlist=self.pl_var.get(),
            compat=self.compat_var.get(),
            lang=get_lang(),
        )
        self.s["vformat" if video else "aformat"] = self.fmt_var.get()
        if self.q_menu.cget("state") != "disabled":
            qid = self._q_lbl_to_id.get(self.q_var.get(), "best")
            self.s["vquality" if video else "aquality"] = qid
        save_settings(self.s)

    def _change_lang(self, name):
        code = self.lang_lbl_to_code.get(name, "en")
        if code == get_lang():
            return
        if self.busy:
            self.lang_var.set(LANGS[get_lang()])
            self._status(t("lang_busy"), "#f4a261")
            return
        if not self._autotest:
            self._save()
        self.after(10, lambda: self._rebuild_lang(code))

    def _rebuild_lang(self, code):
        if self.busy:
            return
        for attr in ("preview_after", "_lib_search_after"):
            aid = getattr(self, attr, None)
            if aid:
                try:
                    self.after_cancel(aid)
                except Exception:
                    pass
                setattr(self, attr, None)
        url = self.url_var.get()
        self.preview_token += 1
        set_lang(code)
        self.s["lang"] = code
        if not self._autotest:
            save_settings(self.s)
        for w in self.winfo_children():
            w.destroy()
        self.thumb_img = None
        self._ab_cover_img = None
        self._lib_thumbs.clear()
        self._lib_cards.clear()
        self._lib_play_btns.clear()
        self._build()
        self._apply_mode(save=False)
        self._refresh_tools()
        self._switch_tab(self.active_tab)
        if url.strip():
            self.url_var.set(url)

    def _on_playlist_toggle(self):
        self._save()
        self._schedule_preview()

    def _refresh_tools(self):
        ok = lambda v: "✓" if v else "✕"  # noqa: E731
        self.tools_lbl.configure(text=f"FFmpeg {ok(self.ffmpeg)}   ·   Deno {ok(self.deno)}")
        hints = []
        if not self.ffmpeg:
            hints.append(t("hint_ffmpeg"))
        if not self.deno:
            hints.append(t("hint_deno"))
        if hints:
            self.hints_lbl.configure(text=" · ".join(hints))
            self.hints_lbl.grid(row=1, column=0, columnspan=4, sticky="w", pady=(3, 0))
            self.install_btn.grid(row=0, column=1, padx=(8, 4))
        else:
            self.hints_lbl.grid_forget()
            self.install_btn.grid_forget()

    def _render_upd_btn(self):
        state, val = self.upd_state
        if state == "loading":
            self.upd_btn.configure(text="yt-dlp …", state="disabled")
        elif state == "checking":
            self.upd_btn.configure(text=t("upd_checking"), state="disabled")
        elif state == "latest":
            self.upd_btn.configure(text=t("upd_latest", v=val or YTDLP_VERSION), state="normal")
        elif state == "updated":
            self.upd_btn.configure(text=t("upd_ready", v=val), state="normal")
        else:
            self.upd_btn.configure(text=t("upd_btn", v=YTDLP_VERSION), state="normal")

    def _render_app_update(self):
        if self.app_update:
            tag, _ = self.app_update
            self.app_upd_btn.configure(text=t("app_update", v=tag))
            self.app_upd_btn.grid(row=0, column=2, padx=(4, 6))
        else:
            self.app_upd_btn.grid_forget()

    def _set_busy(self, busy):
        self.busy = busy
        if busy:
            self.dl_btn.configure(state="disabled", text=t("downloading"))
            self.cancel_btn.grid(row=0, column=1, padx=(8, 0))
        else:
            self.dl_btn.configure(state="normal", text=t("download"))
            self.cancel_btn.grid_forget()

    def _bar(self, v):
        self.bar.configure(progress_color=ACCENT if v > 0.005 else CARD2)
        self.bar.set(v)

    def _status(self, text, color=MUTED):
        self.status.configure(text=text, text_color=color)
        if self._autotest and not self.busy and not self._autotest_done and text[:1] in ("✅", "⚠", "❌"):
            self._autotest_done = True
            out = self._autotest.split("|")[2]
            Path(out).write_text(f"{text}\n{self.last_file or ''}", "utf-8")
            self.after(400, self.destroy)

    # ------------------------------------------------------------ actions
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
        if re.search(r"(youtube\.com|youtu\.be)/", clip) and parse_urls(clip):
            self.url_var.set(clip)

    def _on_focus(self, event):
        if event.widget is self and not self._autotest:
            self._clipboard_autofill()

    def pick_folder(self):
        d = filedialog.askdirectory(initialdir=self.folder_var.get() or str(Path.home()))
        if d:
            self.folder_var.set(os.path.normpath(d))
            self._save()

    def open_folder(self):
        folder = self.folder_var.get()
        try:
            os.makedirs(folder, exist_ok=True)
            os.startfile(folder)
        except OSError as e:
            if not self._autotest:
                messagebox.showerror(APP_NAME, t("cant_create_folder", err=e))

    def _show_in_folder(self):
        if self.last_file and os.path.exists(self.last_file):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self.last_file)])
        elif self.last_folder and os.path.exists(self.last_folder):
            os.startfile(self.last_folder)

    def _on_close(self):
        if not self._autotest:
            self._save()
        if self.busy and not messagebox.askyesno(APP_NAME, t("close_confirm")):
            return
        self.cancel_flag.set()
        self.lib_scan_cancel.set()
        try:
            self.audio_engine.close()
        except Exception:
            pass
        try:
            self.media_server.shutdown()
        except Exception:
            pass
        try:
            self.library.save()
        except Exception:
            pass
        self.destroy()

    # ------------------------------------------------------------ preview
    def _schedule_preview(self):
        if self.preview_after:
            try:
                self.after_cancel(self.preview_after)
            except Exception:
                pass
        self.preview_after = self.after(120, self._start_preview)

    def _base_opts(self):
        o = {"quiet": True, "no_warnings": True, "noprogress": True, "logger": Logger()}
        if self.deno:
            o["js_runtimes"] = {"deno": {"path": self.deno}}
        return o

    def _start_preview(self):
        self.preview_after = None
        urls = parse_urls(self.url_var.get())
        self.preview_token += 1
        token = self.preview_token
        if not urls:
            self.thumb_lbl.configure(image=None)
            self.thumb_img = None
            self.p_title.configure(text=t("preview_title"))
            self.p_meta.configure(text=t("preview_meta"))
            return
        if len(urls) > 1:
            self.thumb_lbl.configure(image=None)
            self.thumb_img = None
            self.p_title.configure(text=t("n_links", n=len(urls)))
            self.p_meta.configure(text=t("one_by_one"))
            return
        url = urls[0]
        self.p_title.configure(text=t("searching"))
        self.p_meta.configure(text=url[:70])
        threading.Thread(target=self._preview_worker, args=(url, token, self.pl_var.get()), daemon=True).start()

    def _preview_worker(self, url, token, playlist):
        fast_img = None
        fast_shown = False
        vid = extract_yt_id(url) if (not playlist and re.search(r"(youtube\.com|youtu\.be)/", url)) else None
        # 1) Fast path: YouTube oEmbed + thumbnail (~0.3s)
        if vid:
            oembed_data = {}
            def _fetch_oembed():
                try:
                    oe_url = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url, safe="")
                    oembed_data["d"] = json.loads(http_get(oe_url, 5))
                except Exception:
                    pass
            def _fetch_thumb():
                nonlocal fast_img
                try:
                    img = Image.open(io.BytesIO(http_get(f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg", 5)))
                    img.load()
                    fast_img = img
                except Exception:
                    pass
            t1 = threading.Thread(target=_fetch_oembed, daemon=True)
            t2 = threading.Thread(target=_fetch_thumb, daemon=True)
            t1.start(); t2.start()
            t1.join(5.0); t2.join(5.0)
            d = oembed_data.get("d")
            if d:
                fast_shown = True
                self.msgs.put(("preview", (token, d.get("title") or "Untitled", d.get("author_name") or "", fast_img)))

        # 2) Full extraction + prefetch cache for instant download start
        inflight = None
        try:
            ydl_mod = _ensure_ytdlp()
            if not playlist:
                with self._cache_lock:
                    old = self._prefetch_inflight.get(url)
                    if old is None:
                        inflight = threading.Event()
                        self._prefetch_inflight[url] = inflight
            opts = self._base_opts()
            opts.update(skip_download=True, extract_flat="in_playlist", noplaylist=not playlist)
            with ydl_mod.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False, process=False)
                cookies = list(ydl.cookiejar)

            if info and not playlist and info.get("_type") in (None, "video"):
                with self._cache_lock:
                    self._info_cache[url] = {"info": info, "cookies": cookies, "ts": time.time()}
                    if len(self._info_cache) > INFO_CACHE_MAX:
                        oldest_k = min(self._info_cache, key=lambda k: self._info_cache[k]["ts"])
                        self._info_cache.pop(oldest_k, None)

            if info.get("_type") in ("playlist", "multi_video"):
                entries = info.get("entries") or []
                try:
                    entries = list(entries)
                except Exception:
                    entries = []
                n = info.get("playlist_count") or len(entries)
                title = info.get("title") or "Playlist"
                meta = t("playlist_meta", n=n) + (f" · {info['uploader']}" if info.get("uploader") else "")
                p_vid = entries[0].get("id") if entries else None
                thumbs = info.get("thumbnails") or (entries[0].get("thumbnails") if entries else None) or []
            else:
                title = info.get("title") or "Untitled"
                parts = [info.get("uploader") or info.get("channel")]
                if info.get("duration"):
                    parts.append(fmt_time(info["duration"]))
                heights = [f.get("height") for f in info.get("formats") or [] if f.get("height")]
                if heights:
                    h = max(heights)
                    res = {2160: "4K", 4320: "8K", 1440: "2K"}.get(h, f"{h}p")
                    parts.append(t("up_to", res=res))
                if info.get("live_status") == "is_live":
                    parts.append(t("live"))
                meta = " · ".join(p for p in parts if p)
                p_vid = info.get("id")
                thumbs = info.get("thumbnails") or []

            img = fast_img
            if img is None:
                urls = []
                if p_vid and "youtube" in (info.get("extractor_key") or info.get("ie_key") or "Youtube").lower():
                    urls.append(f"https://i.ytimg.com/vi/{p_vid}/mqdefault.jpg")
                urls += [th["url"] for th in reversed(thumbs) if th.get("url")][:2]
                for u in urls:
                    try:
                        img = Image.open(io.BytesIO(http_get(u, 10)))
                        img.load()
                        break
                    except Exception:
                        continue
            self.msgs.put(("preview", (token, title, meta, img)))
        except Exception as e:
            if not fast_shown:
                msg = re.sub(r"^ERROR:\s*", "", str(e))
                self.msgs.put(("preview_err", (token, msg)))
        finally:
            if inflight is not None:
                with self._cache_lock:
                    if self._prefetch_inflight.get(url) is inflight:
                        self._prefetch_inflight.pop(url, None)
                inflight.set()

    def _show_preview(self, token, title, meta, img):
        if token != self.preview_token:
            return
        self.p_title.configure(text=title if len(title) < 110 else title[:107] + "…")
        self.p_meta.configure(text=meta)
        if img is not None:
            tw, th = 320, 180
            r = max(tw / img.width, th / img.height)
            img = img.convert("RGB").resize((int(img.width * r) + 1, int(img.height * r) + 1), Image.LANCZOS)
            l, top = (img.width - tw) // 2, (img.height - th) // 2
            img = rounded(img.crop((l, top, l + tw, top + th)), 20)
            self.thumb_img = ctk.CTkImage(img, size=(160, 90))
            self.thumb_lbl.configure(image=self.thumb_img)
        else:
            self.thumb_lbl.configure(image=None)

    # ------------------------------------------------------------ download
    def _build_args(self, s, folder, outtmpl):
        a = [
            "--ignore-config", "--no-mtime", "--windows-filenames",
            "--concurrent-fragments", "4",
            "-P", folder, "-o", outtmpl,
            "--yes-playlist" if s["playlist"] else "--no-playlist",
        ]
        if self.ffmpeg:
            a += ["--ffmpeg-location", self.ffmpeg]
        if self.deno:
            a += ["--js-runtimes", f"deno:{self.deno}"]
        fmt = s["format"]
        if s["mode"] == "video":
            q = s["quality"]
            h = None if q == "best" else int(q)
            if not self.ffmpeg:
                ext = fmt.lower()
                if h:
                    a += ["-f", f"b[ext={ext}][height<={h}]/b[ext={ext}]/b[height<={h}]/b"]
                else:
                    a += ["-f", f"b[ext={ext}]/b"]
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
                    lang = get_lang()
                    sub_langs = "en" if lang == "en" else f"{lang},en"
                    a += ["--write-auto-subs", "--sub-langs", sub_langs, "--embed-subs"]
                if s["thumb"] and fmt != "WEBM":
                    a += ["--embed-thumbnail", "--embed-metadata"]
        else:
            aq = "0" if s["quality"] == "best" else f"{s['quality']}K"
            a += ["-f", "ba/b"]
            a += ["-x", "--audio-format", fmt.lower(), "--audio-quality", aq]
            if s["thumb"] and fmt != "WAV":
                a += ["--embed-thumbnail", "--embed-metadata"]
            elif s["thumb"]:
                a += ["--embed-metadata"]
        return a

    def start(self):
        if self.busy:
            return
        urls = parse_urls(self.url_var.get())
        if not urls:
            self._status(t("bad_url"), "#f4a261")
            self.url_entry.focus()
            return

        mode = self._mode_id()
        if mode == "audio" and not self.ffmpeg:
            msg = t("need_ffmpeg_audio")
            self._status("❌ " + msg, "#ff6b6b")
            if not self._autotest:
                messagebox.showwarning(APP_NAME, msg)
            return

        folder = self.folder_var.get().strip() or DEFAULTS["folder"]
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            msg = t("cant_create_folder", err=e)
            self._status("❌ " + msg.replace("\n", " "), "#ff6b6b")
            if not self._autotest:
                messagebox.showerror(APP_NAME, msg)
            return

        probe = os.path.join(folder, ".ytd_write_test")
        try:
            with open(probe, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(probe)
        except OSError:
            msg = t("folder_not_writable")
            self._status("❌ " + msg, "#ff6b6b")
            if not self._autotest:
                messagebox.showerror(APP_NAME, msg)
            return

        if not self._autotest:
            self._save()

        qid = self._q_lbl_to_id.get(self.q_var.get(), "best")
        if self.q_menu.cget("state") == "disabled":
            qid = "best"
        s = dict(
            mode=mode,
            format=self.fmt_var.get(),
            quality=qid,
            thumb=self.thumb_var.get(),
            subs=self.subs_var.get(),
            playlist=self.pl_var.get(),
            compat=self.compat_var.get(),
        )
        self.cancel_flag.clear()
        self.last_file = None
        self.last_item_id = None
        self.last_folder = folder
        self.part_files.clear()
        self.show_btn_visible = False
        self.play_last_btn.grid_forget()
        self.show_file_btn.grid_forget()
        self._set_busy(True)
        self._bar(0)
        if mode == "video" and not self.ffmpeg:
            self._status(t("no_ffmpeg_video"), "#f4a261")
        else:
            self._status(t("getting_info"))
        threading.Thread(target=self._download_worker, args=(urls, folder, s), daemon=True).start()

    def cancel(self):
        self.cancel_flag.set()
        self._status(t("stopping"))

    def _download_worker(self, urls, folder, s):
        ydl_mod = _ensure_ytdlp()
        ok_paths = []
        seen = set()
        failed = 0
        errors = []
        last_item_id = None
        added_any = False
        multi = len(urls) > 1
        try:
            for idx, url in enumerate(urls, 1):
                if self.cancel_flag.is_set():
                    raise DownloadCancelled()
                self.url_prefix = f"[{idx}/{len(urls)}]  " if multi else ""
                logger = Logger()
                target_folder = folder
                outtmpl = "%(title).150B [%(id)s].%(ext)s"
                try:
                    is_playlist = False
                    if s["playlist"]:
                        o = self._base_opts()
                        o.update(extract_flat="in_playlist", noplaylist=False, skip_download=True)
                        with ydl_mod.YoutubeDL(o) as ydl:
                            pinfo = ydl.extract_info(url, download=False, process=False)
                        if pinfo and pinfo.get("_type") in ("playlist", "multi_video"):
                            is_playlist = True
                            name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", pinfo.get("title") or "Playlist").strip(" .")
                            target_folder = os.path.join(folder, name[:120] or "Playlist")
                            outtmpl = "%(playlist_index)03d - %(title).150B.%(ext)s"
                    if self.cancel_flag.is_set():
                        raise DownloadCancelled()

                    cached = None
                    if not is_playlist:
                        with self._cache_lock:
                            inflight = self._prefetch_inflight.get(url)
                        if inflight is not None:
                            while not inflight.wait(timeout=0.1):
                                if self.cancel_flag.is_set():
                                    raise DownloadCancelled()
                        with self._cache_lock:
                            entry = self._info_cache.get(url)
                            if entry and time.time() - entry["ts"] < INFO_CACHE_TTL:
                                cached = entry

                    opts = ydl_mod.parse_options(self._build_args(s, target_folder, outtmpl)).ydl_opts
                    opts.update(
                        quiet=True, no_warnings=True, noprogress=True, logger=logger,
                        ignoreerrors=is_playlist,
                        progress_hooks=[self._hook],
                        postprocessor_hooks=[self._pp_hook],
                    )
                    with ydl_mod.YoutubeDL(opts) as ydl:
                        info = None
                        if cached is not None:
                            try:
                                for ck in cached["cookies"]:
                                    ydl.cookiejar.set_cookie(ck)
                                info = ydl.process_ie_result(copy.deepcopy(cached["info"]), download=True)
                            except DownloadCancelled:
                                raise
                            except Exception:
                                if self.cancel_flag.is_set():
                                    raise DownloadCancelled()
                                with self._cache_lock:
                                    self._info_cache.pop(url, None)
                                info = ydl.extract_info(url, download=True)
                        else:
                            info = ydl.extract_info(url, download=True)
                    if self.cancel_flag.is_set():
                        raise DownloadCancelled()

                    entries, e_failed = _collect_entries(info)
                    failed += e_failed
                    existing_here = 0
                    for p, entry_info in entries:
                        if p and os.path.exists(p):
                            existing_here += 1
                            if p not in seen:
                                seen.add(p)
                                ok_paths.append(p)
                            item = self.library.add_from_download(p, entry_info, s["mode"], self.ffmpeg)
                            if item:
                                last_item_id = item["id"]
                                added_any = True
                        else:
                            failed += 1
                    if not entries and e_failed == 0:
                        failed += 1
                        errors.append(logger.errors[-1] if logger.errors else t("no_files"))
                    if existing_here == 0 and logger.errors:
                        errors.append(logger.errors[-1])
                    elif e_failed > 0 and logger.errors:
                        errors.extend(logger.errors)
                except DownloadCancelled:
                    raise
                except SystemExit:
                    failed += 1
                    errors.append(t("bad_params"))
                except Exception as e:
                    if self.cancel_flag.is_set():
                        raise DownloadCancelled()
                    failed += 1
                    errors.append(logger.errors[-1] if logger.errors else re.sub(r"^ERROR:\s*", "", str(e)))

            if self.cancel_flag.is_set():
                raise DownloadCancelled()

            if added_any:
                self.msgs.put(("lib_updated", None))

            ok = len(ok_paths)
            total = ok + failed
            if ok == 0:
                self.msgs.put(("error", errors[-1] if errors else t("no_files")))
            else:
                self.last_file = ok_paths[-1]
                self.last_item_id = last_item_id
                self.last_folder = os.path.dirname(self.last_file) or folder
                actual_ext = Path(self.last_file).suffix.lstrip(".").upper()
                self.msgs.put(("done", (ok, total, failed, errors, actual_ext, s["mode"], s["format"])))
        except DownloadCancelled:
            self._cleanup_parts()
            self.msgs.put(("cancelled", None))

    def _cleanup_parts(self):
        time.sleep(0.3)
        for p in list(self.part_files):
            if not p.lower().endswith(".part"):
                continue
            candidates = (p, p + ".ytdl", p[:-5] + ".ytdl")
            for f in candidates:
                try:
                    os.remove(f)
                except OSError:
                    pass

    def _hook(self, d):
        if self.cancel_flag.is_set():
            raise DownloadCancelled()
        info = d.get("info_dict") or {}
        pl_prefix = ""
        if info.get("playlist_index") and (info.get("n_entries") or info.get("playlist_count")):
            pl_prefix = f"[{info['playlist_index']}/{info.get('n_entries') or info.get('playlist_count')}]  "
        prefix = self.url_prefix + pl_prefix
        if d["status"] == "downloading":
            tmp = d.get("tmpfilename")
            if tmp and tmp.lower().endswith(".part"):
                self.part_files.add(tmp)
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            frac = done / total if total else 0
            kind_key = (
                "kind_audio" if info.get("vcodec") == "none"
                else ("kind_video" if info.get("acodec") == "none" else "kind_file")
            )
            speed = d.get("speed")
            speed_txt = f"{fmt_bytes(speed)}{t('per_sec')}" if speed else "…"
            txt = t(
                "dl_progress",
                prefix=prefix,
                kind=t(kind_key),
                pct=f"{frac * 100:.1f}",
                done=fmt_bytes(done),
                total=fmt_bytes(total),
                speed=speed_txt,
                eta=fmt_time(d.get("eta")),
            )
            self.msgs.put(("progress", (frac, txt)))
        elif d["status"] == "finished":
            self.msgs.put(("progress", (1, t("processing", prefix=prefix))))

    def _pp_hook(self, d):
        if d["status"] == "started":
            pp = d.get("postprocessor")
            key = f"pp_{pp}"
            if key in i18n.STRINGS["en"]:
                self.msgs.put(("progress", (1, f"{self.url_prefix}{t(key)}…")))

    # ------------------------------------------------------------ tools / updates
    def install_tools(self):
        if not shutil.which("winget"):
            messagebox.showinfo(APP_NAME, t("no_winget"))
            return
        self.install_btn.configure(state="disabled", text=t("installing"))

        def work():
            ids = ([] if self.ffmpeg else ["Gyan.FFmpeg"]) + ([] if self.deno else ["DenoLand.Deno"])
            for pkg in ids:
                subprocess.run(
                    ["winget", "install", "-e", "--id", pkg, "--silent",
                     "--accept-source-agreements", "--accept-package-agreements"],
                    creationflags=NO_WINDOW, capture_output=True,
                )
            self.msgs.put(("tools", None))

        threading.Thread(target=work, daemon=True).start()

    def _auto_update_check(self):
        if time.time() - self.s.get("last_update_check", 0) > 24 * 3600:
            self.update_ytdlp(manual=False)

    def update_ytdlp(self, manual):
        self.upd_state = ("checking", None)
        self._render_upd_btn()

        def work():
            try:
                _ensure_ytdlp()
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

    def _check_app_update(self):
        def work():
            try:
                data = json.loads(http_get(f"https://api.github.com/repos/{REPO}/releases/latest", 10))
                tag = data.get("tag_name", "")
                html_url = data.get("html_url", "")
                if tag and html_url and ver_tuple(tag) > ver_tuple(APP_VERSION):
                    self.msgs.put(("app_update", (tag, html_url)))
            except Exception:
                pass

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ message loop
    def _poll(self):
        try:
            while True:
                kind, data = self.msgs.get_nowait()
                if kind == "ytdlp_loaded":
                    self.upd_state = ("idle", data)
                    self._render_upd_btn()
                    if not self._autotest:
                        self.after(300, self._auto_update_check)
                elif kind == "progress":
                    if self.busy:
                        self._bar(data[0])
                        self._status(data[1])
                elif kind == "preview":
                    self._show_preview(*data)
                elif kind == "preview_err":
                    token, msg = data
                    if token == self.preview_token:
                        self.thumb_lbl.configure(image=None)
                        self.p_title.configure(text=t("preview_err"))
                        self.p_meta.configure(text=msg[:90])
                elif kind == "lib_updated":
                    self._update_tab_labels()
                    if self.active_tab == "library":
                        self._render_library()
                    self.media_server.notify_refresh(self._current_queue())
                elif kind == "lib_scan_prog":
                    self.lib_scan_msg = t("lib_scanning", n=data)
                    self.lib_stats_lbl.configure(text=self.lib_scan_msg, text_color="#f4a261")
                elif kind == "lib_scan_done":
                    self.lib_scanning = False
                    self.lib_scan_msg = ""
                    self.lib_add_btn.configure(state="normal")
                    self.lib_ref_btn.configure(state="normal")
                    self._render_library()
                    if data > 0:
                        self.lib_stats_lbl.configure(text=t("lib_scan_done", n=data), text_color="#5cd67a")
                    self.media_server.notify_refresh(self._current_queue())
                elif kind == "audio_ended":
                    self._step_audio(1, stop_if_single=True)
                elif kind == "ext_playing":
                    if self.audio_engine.is_playing():
                        self.audio_engine.pause()
                        self.ab_play_btn.configure(image=self._ico_play)
                        self._update_active_card_styles()
                elif kind == "done":
                    ok, total, failed, errors, actual_ext, mode, chosen_fmt = data
                    self._set_busy(False)
                    self._bar(1)
                    self.s["downloads"] = self.s.get("downloads", 0) + ok
                    if not self._autotest:
                        save_settings(self.s)
                    self.show_btn_visible = True
                    if self.last_item_id and self.library.get(self.last_item_id):
                        self.play_last_btn.grid(row=0, column=1, sticky="e", padx=(8, 0))
                    self.show_file_btn.grid(row=0, column=2, sticky="e", padx=(6, 0))
                    fmt_note = ""
                    if mode == "video" and actual_ext and actual_ext != chosen_fmt.upper():
                        fmt_note = t("format_differs", ext=actual_ext)
                    if failed > 0:
                        self._status(f"⚠ {t('partial', ok=ok, total=total)}{fmt_note}", "#f4a261")
                        self._finished_actions()
                        if not self._autotest and errors:
                            err_txt = "\n".join(f"• {e[:200]}" for e in errors[:5])
                            messagebox.showwarning(APP_NAME, t("partial_msg", ok=ok, total=total, errors=err_txt))
                    else:
                        name = os.path.basename(self.last_file) if ok == 1 and self.last_file else t("done_n_files", n=ok)
                        self._status(f"✅ {name}{fmt_note}", "#5cd67a")
                        self._finished_actions()
                elif kind == "error":
                    self._set_busy(False)
                    self._bar(0)
                    msg = friendly_error(data)
                    first = msg.split("\n", 1)[0][:90]
                    self._status(f"❌ {first or t('error_status')}", "#ff6b6b")
                    if not self._autotest:
                        messagebox.showerror(APP_NAME, msg)
                elif kind == "cancelled":
                    self._set_busy(False)
                    self._bar(0)
                    self._status(t("cancelled"))
                elif kind == "tools":
                    self.ffmpeg, self.deno = find_ffmpeg(), find_deno()
                    self.install_btn.configure(state="normal", text=t("install"))
                    self._refresh_tools()
                elif kind == "app_update":
                    self.app_update = data
                    self._render_app_update()
                elif kind == "upd":
                    state, val, manual = data
                    if not self._autotest:
                        save_settings(self.s)
                    if state == "latest":
                        self.upd_state = ("latest", YTDLP_VERSION)
                        self._render_upd_btn()
                        if manual and not self._autotest:
                            messagebox.showinfo(APP_NAME, t("upd_latest_msg", v=YTDLP_VERSION))
                    elif state == "updated":
                        self.upd_state = ("updated", val)
                        self._render_upd_btn()
                        if manual and not self._autotest:
                            messagebox.showinfo(APP_NAME, t("upd_ready_msg", v=val))
                    else:
                        self.upd_state = ("error", None)
                        self._render_upd_btn()
                        if manual and not self._autotest:
                            messagebox.showwarning(APP_NAME, t("upd_fail", err=val))
        except queue.Empty:
            pass

        # Update inline audio seek bar ~every 250ms
        now = time.monotonic()
        if self.cur_audio_id and now - self._last_audio_tick >= 0.25:
            self._last_audio_tick = now
            pos = self.audio_engine.get_position()
            dur = self.audio_engine.duration or 0
            if not self.audio_seeking:
                self.ab_cur.configure(text=fmt_time(pos))
                if dur > 0:
                    self.ab_dur.configure(text=fmt_time(dur))
                    self.ab_seek.set(min(1000, (pos / dur) * 1000.0))

        self.after(100, self._poll)

    def _finished_actions(self):
        if os.name == "nt":
            try:
                winsound.MessageBeep(winsound.MB_OK)
            except Exception:
                pass
            if self.focus_displayof() is None:
                try:
                    _flash_window(int(self.wm_frame(), 16))
                except Exception:
                    pass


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
