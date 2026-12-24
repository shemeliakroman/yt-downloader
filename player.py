"""Built-in inline AudioEngine (ffmpeg + winmm) and MediaServer (HTML5 player)."""
import ctypes
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import threading
import time
from urllib.parse import parse_qs, urlparse
import webbrowser
from pathlib import Path

from i18n import t

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
WAVE_MAPPER = 0xFFFFFFFF
WAVE_FORMAT_PCM = 1
TIME_BYTES = 0x0004
WHDR_DONE = 0x00000001
SAMPLE_RATE = 44100
CHANNELS = 2
BYTES_PER_SAMPLE = 2
BYTES_PER_SEC = SAMPLE_RATE * CHANNELS * BYTES_PER_SAMPLE  # 176400
BUF_SIZE = 32768
NUM_SLOTS = 8
PLAYER_TITLE = "YT Downloader Player"

MIME_MAP = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".webm": "video/webm",
    ".mkv": "video/x-matroska",
    ".mov": "video/quicktime",
    ".avi": "video/x-msvideo",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/mp4",
    ".opus": "audio/ogg",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".wav": "audio/wav",
}


# ---------------------------------------------------------------- AudioEngine
if os.name == "nt":
    class WAVEFORMATEX(ctypes.Structure):
        _fields_ = [
            ("wFormatTag", wintypes.WORD),
            ("nChannels", wintypes.WORD),
            ("nSamplesPerSec", wintypes.DWORD),
            ("nAvgBytesPerSec", wintypes.DWORD),
            ("nBlockAlign", wintypes.WORD),
            ("wBitsPerSample", wintypes.WORD),
            ("cbSize", wintypes.WORD),
        ]

    class WAVEHDR(ctypes.Structure):
        _fields_ = [
            ("lpData", ctypes.c_void_p),
            ("dwBufferLength", wintypes.DWORD),
            ("dwBytesRecorded", wintypes.DWORD),
            ("dwUser", ctypes.c_size_t),
            ("dwFlags", wintypes.DWORD),
            ("dwLoops", wintypes.DWORD),
            ("lpNext", ctypes.c_void_p),
            ("reserved", ctypes.c_size_t),
        ]

    class MMTIME(ctypes.Structure):
        _fields_ = [
            ("wType", wintypes.UINT),
            ("cb", wintypes.DWORD),
            ("pad", ctypes.c_byte * 8),
        ]

    _winmm = ctypes.windll.winmm
    _winmm.waveOutOpen.argtypes = [
        ctypes.POINTER(wintypes.HANDLE), wintypes.UINT, ctypes.c_void_p,
        ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD,
    ]
    _winmm.waveOutOpen.restype = wintypes.UINT
    _winmm.waveOutPrepareHeader.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.UINT]
    _winmm.waveOutPrepareHeader.restype = wintypes.UINT
    _winmm.waveOutWrite.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.UINT]
    _winmm.waveOutWrite.restype = wintypes.UINT
    _winmm.waveOutUnprepareHeader.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.UINT]
    _winmm.waveOutUnprepareHeader.restype = wintypes.UINT
    _winmm.waveOutPause.argtypes = [wintypes.HANDLE]
    _winmm.waveOutPause.restype = wintypes.UINT
    _winmm.waveOutRestart.argtypes = [wintypes.HANDLE]
    _winmm.waveOutRestart.restype = wintypes.UINT
    _winmm.waveOutReset.argtypes = [wintypes.HANDLE]
    _winmm.waveOutReset.restype = wintypes.UINT
    _winmm.waveOutClose.argtypes = [wintypes.HANDLE]
    _winmm.waveOutClose.restype = wintypes.UINT
    _winmm.waveOutGetPosition.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.UINT]
    _winmm.waveOutGetPosition.restype = wintypes.UINT
    _winmm.waveOutSetVolume.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _winmm.waveOutSetVolume.restype = wintypes.UINT
else:
    _winmm = None


class AudioEngine:
    """Inline PCM audio player using ffmpeg pipe + Windows winmm waveOut."""

    def __init__(self, ffmpeg_getter, on_ended=None):
        self._ffmpeg_getter = ffmpeg_getter
        self._on_ended = on_ended
        self._ctl_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._gen = 0
        self._handle = None
        self._proc = None
        self._worker = None
        self.path = None
        self.duration = None
        self.volume = 0.85
        self._base_pos = 0.0
        self._last_pos = 0.0
        self._playing = False
        self._paused = False

    def available(self):
        return os.name == "nt" and _winmm is not None and bool(self._ffmpeg_getter())

    def is_playing(self):
        with self._state_lock:
            return self._playing

    def is_paused(self):
        with self._state_lock:
            return self._paused

    def _apply_volume_locked(self):
        if _winmm and self._handle:
            v16 = max(0, min(0xFFFF, int(round(self.volume * 0xFFFF))))
            _winmm.waveOutSetVolume(self._handle, (v16 << 16) | v16)

    def set_volume(self, vol):
        v = max(0.0, min(1.0, float(vol)))
        with self._state_lock:
            self.volume = v
            self._apply_volume_locked()

    def _stop_current_unlocked(self):
        self._gen += 1
        with self._state_lock:
            proc = self._proc
            h = self._handle
            worker = self._worker
            self._playing = False
            self._paused = False
        if proc:
            try:
                proc.kill()
            except Exception:
                pass
        if _winmm and h:
            try:
                _winmm.waveOutReset(h)
            except Exception:
                pass
        if worker and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=2.0)

    def stop(self):
        with self._ctl_lock:
            self._stop_current_unlocked()
            with self._state_lock:
                self._base_pos = 0.0
                self._last_pos = 0.0

    def close(self):
        self.stop()

    def play(self, path, duration=None, start_sec=0.0, start_paused=False):
        ffmpeg = self._ffmpeg_getter()
        if not ffmpeg or not _winmm or not path or not os.path.exists(path):
            return False
        start_sec = max(0.0, float(start_sec or 0.0))
        if duration and duration > 0:
            start_sec = min(start_sec, max(0.0, float(duration) - 0.1))

        with self._ctl_lock:
            self._stop_current_unlocked()
            gen = self._gen
            self.path = path
            self.duration = float(duration) if duration else None
            with self._state_lock:
                self._base_pos = start_sec
                self._last_pos = start_sec
                self._playing = True
                self._paused = bool(start_paused)
            th = threading.Thread(
                target=self._run_worker,
                args=(gen, ffmpeg, path, start_sec, bool(start_paused)),
                daemon=True,
            )
            self._worker = th
            th.start()
        return True

    def _run_worker(self, gen, ffmpeg, path, start_sec, start_paused):
        proc = None
        h = wintypes.HANDLE()
        opened = False
        slots = []
        ended_naturally = False
        try:
            cmd = [ffmpeg, "-v", "error"]
            if start_sec > 0.01:
                cmd += ["-ss", f"{start_sec:.3f}"]
            cmd += ["-i", path, "-vn", "-f", "s16le", "-ac", str(CHANNELS), "-ar", str(SAMPLE_RATE), "pipe:1"]
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=BUF_SIZE * 2,
                creationflags=NO_WINDOW,
            )
            with self._state_lock:
                if gen != self._gen:
                    proc.kill()
                    return
                self._proc = proc

            wf = WAVEFORMATEX(
                WAVE_FORMAT_PCM,
                CHANNELS,
                SAMPLE_RATE,
                BYTES_PER_SEC,
                CHANNELS * BYTES_PER_SAMPLE,
                BYTES_PER_SAMPLE * 8,
                0,
            )
            rc = _winmm.waveOutOpen(ctypes.byref(h), WAVE_MAPPER, ctypes.byref(wf), 0, 0, 0)
            if rc != 0:
                return
            opened = True
            with self._state_lock:
                if gen != self._gen:
                    return
                self._handle = h
                self._apply_volume_locked()
                if start_paused:
                    _winmm.waveOutPause(h)

            for _ in range(NUM_SLOTS):
                buf = ctypes.create_string_buffer(BUF_SIZE)
                hdr = WAVEHDR(ctypes.cast(buf, ctypes.c_void_p), 0, 0, 0, 0, 0, None, 0)
                slots.append([buf, hdr, False])  # [buffer, WAVEHDR, in_use]

            idx = 0
            eof = False
            while gen == self._gen and not eof:
                slot = slots[idx]
                buf, hdr, in_use = slot
                if in_use:
                    while gen == self._gen and not (hdr.dwFlags & WHDR_DONE):
                        time.sleep(0.01)
                    if gen != self._gen:
                        break
                    _winmm.waveOutUnprepareHeader(h, ctypes.byref(hdr), ctypes.sizeof(hdr))
                    slot[2] = False

                chunk = proc.stdout.read(BUF_SIZE)
                if not chunk:
                    eof = True
                    break
                if gen != self._gen:
                    break
                n = len(chunk)
                ctypes.memmove(buf, chunk, n)
                hdr.lpData = ctypes.cast(buf, ctypes.c_void_p)
                hdr.dwBufferLength = n
                hdr.dwFlags = 0
                hdr.dwLoops = 0
                if _winmm.waveOutPrepareHeader(h, ctypes.byref(hdr), ctypes.sizeof(hdr)) != 0:
                    break
                if _winmm.waveOutWrite(h, ctypes.byref(hdr), ctypes.sizeof(hdr)) != 0:
                    _winmm.waveOutUnprepareHeader(h, ctypes.byref(hdr), ctypes.sizeof(hdr))
                    break
                slot[2] = True
                idx = (idx + 1) % NUM_SLOTS

            if eof and gen == self._gen:
                while gen == self._gen:
                    pending = any(s[2] and not (s[1].dwFlags & WHDR_DONE) for s in slots)
                    if not pending:
                        break
                    time.sleep(0.02)
                if gen == self._gen:
                    ended_naturally = True
        except Exception:
            pass
        finally:
            if opened:
                try:
                    _winmm.waveOutReset(h)
                except Exception:
                    pass
                for _, hdr, in_use in slots:
                    if in_use:
                        try:
                            _winmm.waveOutUnprepareHeader(h, ctypes.byref(hdr), ctypes.sizeof(hdr))
                        except Exception:
                            pass
                try:
                    _winmm.waveOutClose(h)
                except Exception:
                    pass
            if proc:
                try:
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait(timeout=1.5)
                except Exception:
                    pass
                try:
                    if proc.stdout:
                        proc.stdout.close()
                except Exception:
                    pass
            with self._state_lock:
                if self._handle is h:
                    self._handle = None
                if self._proc is proc:
                    self._proc = None
                if gen == self._gen:
                    self._playing = False
                    self._paused = False
                    if ended_naturally and self.duration:
                        self._last_pos = self.duration
            if ended_naturally and gen == self._gen and self._on_ended:
                try:
                    self._on_ended()
                except Exception:
                    pass

    def pause(self):
        with self._state_lock:
            if _winmm and self._handle and self._playing and not self._paused:
                _winmm.waveOutPause(self._handle)
                self._paused = True

    def resume(self):
        with self._state_lock:
            if _winmm and self._handle and self._playing and self._paused:
                _winmm.waveOutRestart(self._handle)
                self._paused = False

    def toggle_pause(self):
        with self._state_lock:
            if not _winmm or not self._handle or not self._playing:
                return self._paused
            if self._paused:
                _winmm.waveOutRestart(self._handle)
                self._paused = False
            else:
                _winmm.waveOutPause(self._handle)
                self._paused = True
            return self._paused

    def seek(self, sec):
        if not self.path:
            return
        with self._state_lock:
            was_paused = self._paused
        target = max(0.0, float(sec))
        if self.duration:
            target = min(target, max(0.0, self.duration - 0.1))
        self.play(self.path, duration=self.duration, start_sec=target, start_paused=was_paused)

    def get_position(self):
        with self._state_lock:
            if not _winmm or not self._handle or not self._playing:
                return self._last_pos
            mm = MMTIME(TIME_BYTES, 0)
            rc = _winmm.waveOutGetPosition(self._handle, ctypes.byref(mm), ctypes.sizeof(mm))
            if rc == 0 and mm.wType == TIME_BYTES:
                pos = self._base_pos + mm.cb / BYTES_PER_SEC
                if self.duration and pos > self.duration:
                    pos = self.duration
                self._last_pos = pos
            return self._last_pos


# ---------------------------------------------------------------- MediaServer
def _find_chromium_app_browser():
    cands = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("msedge"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        shutil.which("chrome"),
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        shutil.which("brave"),
    ]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


def _focus_player_window():
    if os.name != "nt":
        return
    try:
        user32 = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(h, _):
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(h, buf, 256)
            if PLAYER_TITLE in buf.value and user32.IsWindowVisible(h):
                found.append(h)
            return True

        user32.EnumWindows(cb, 0)
        if found:
            user32.ShowWindow(found[0], 9)
            user32.SetForegroundWindow(found[0])
    except Exception:
        pass


def _parse_range(range_header, total):
    if not range_header or not range_header.startswith("bytes="):
        return None
    spec = range_header[6:].split(",", 1)[0].strip()
    m = re.match(r"^(\d*)-(\d*)$", spec)
    if not m:
        return "invalid"
    start_s, end_s = m.groups()
    if not start_s and not end_s:
        return "invalid"
    if not start_s:
        suffix = int(end_s)
        if suffix <= 0 or total == 0:
            return "invalid"
        start = max(0, total - suffix)
        end = total - 1
    else:
        start = int(start_s)
        end = int(end_s) if end_s else total - 1
        if start >= total or start < 0:
            return "invalid"
        end = min(end, total - 1)
        if end < start:
            return "invalid"
    return start, end


def _build_player_html(token, initial_id):
    strings = {
        "playlist": t("player_playlist"),
        "autonext": t("player_autonext"),
        "speed": t("player_speed"),
        "subs": t("player_subs"),
        "ext": t("player_ext"),
        "folder": t("player_folder"),
        "err": t("player_err"),
        "search": t("player_search"),
        "prev": t("player_prev"),
        "next": t("player_next"),
        "video": t("lib_video"),
        "audio": t("lib_audio"),
    }
    cfg = json.dumps({"token": token, "initialId": initial_id, "s": strings}, ensure_ascii=False)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{PLAYER_TITLE}</title>
<link rel="icon" href="/icon.png?token={token}">
<style>
:root {{
  --bg:#141418; --card:#1e1e24; --card2:#2a2a32; --accent:#e5383b;
  --accent-hover:#b81d24; --text:#f1f1f5; --muted:#8b8b99; --border:#2e2e38;
}}
* {{ box-sizing:border-box; margin:0; padding:0; }}
html, body {{ height:100%; background:var(--bg); color:var(--text); font-family:"Segoe UI",system-ui,sans-serif; overflow:hidden; }}
#app {{ display:flex; height:100vh; width:100vw; }}
#main {{ flex:1; min-width:0; display:flex; flex-direction:column; position:relative; background:#0d0d10; }}
#topbar {{
  display:flex; align-items:center; justify-content:space-between; gap:12px;
  padding:10px 16px; background:rgba(20,20,24,0.92); border-bottom:1px solid var(--border);
  z-index:5;
}}
#nowTitle {{ font-size:14px; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
#nowMeta {{ font-size:12px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.top-actions {{ display:flex; gap:8px; flex-shrink:0; }}
.btn {{
  background:var(--card2); color:var(--text); border:0; border-radius:8px;
  padding:6px 10px; font-size:12px; cursor:pointer; display:inline-flex; align-items:center; gap:6px;
  transition:background .15s;
}}
.btn:hover {{ background:#3a3a44; }}
.btn.active {{ background:var(--accent); color:#fff; }}
.btn.icon {{ padding:6px 9px; font-size:14px; }}
#stage {{ flex:1; min-height:0; position:relative; display:flex; align-items:center; justify-content:center; overflow:hidden; background:#000; }}
video {{ width:100%; height:100%; object-fit:contain; outline:none; background:#000; }}
video.hidden {{ display:none; }}
#audioStage {{
  position:absolute; inset:0; display:none; align-items:center; justify-content:center;
  flex-direction:column; gap:18px; padding:28px; text-align:center; overflow:hidden;
  background:radial-gradient(circle at 50% 40%, #2a1820 0%, #141418 70%);
}}
#audioStage.show {{ display:flex; }}
#audioBg {{
  position:absolute; inset:-40px; background-size:cover; background-position:center;
  filter:blur(42px) brightness(0.32); transform:scale(1.1); z-index:0;
}}
#audioCard {{ position:relative; z-index:1; display:flex; flex-direction:column; align-items:center; gap:14px; max-width:520px; }}
#audioCover {{
  width:250px; height:250px; border-radius:18px; object-fit:cover;
  background:var(--card2); box-shadow:0 18px 50px rgba(0,0,0,0.6);
  display:flex; align-items:center; justify-content:center; font-size:74px; color:var(--muted);
}}
#audioCover img {{ width:100%; height:100%; object-fit:cover; border-radius:18px; }}
#audioTitle {{ font-size:22px; font-weight:700; line-height:1.25; }}
#audioMeta {{ font-size:14px; color:#b9b9c7; }}
#errBox {{
  position:absolute; inset:0; display:none; align-items:center; justify-content:center;
  flex-direction:column; gap:14px; padding:24px; background:rgba(16,16,20,0.92); z-index:6; text-align:center;
}}
#errBox.show {{ display:flex; }}
#errBox p {{ max-width:440px; color:#d8d8e4; font-size:14px; line-height:1.45; }}
#controls {{
  background:var(--card); border-top:1px solid var(--border); padding:8px 14px 10px;
  display:flex; flex-direction:column; gap:8px; z-index:5;
}}
#seekRow {{ display:flex; align-items:center; gap:10px; }}
.time {{ font-size:11px; color:var(--muted); min-width:42px; text-align:center; font-variant-numeric:tabular-nums; }}
input[type=range] {{
  -webkit-appearance:none; appearance:none; background:var(--card2); height:5px; border-radius:4px; cursor:pointer;
}}
input[type=range]::-webkit-slider-thumb {{
  -webkit-appearance:none; width:13px; height:13px; border-radius:50%; background:var(--accent); border:0;
}}
#seek {{ flex:1; }}
#vol {{ width:86px; }}
#ctrlRow {{ display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; }}
.group {{ display:flex; align-items:center; gap:6px; }}
select.btn {{ padding:5px 8px; outline:none; }}
#sidebar {{
  width:310px; flex-shrink:0; background:var(--card); border-left:1px solid var(--border);
  display:flex; flex-direction:column; transition:width .18s;
}}
#sidebar.hidden {{ display:none; }}
#sideHead {{ padding:12px; border-bottom:1px solid var(--border); display:flex; flex-direction:column; gap:8px; }}
#sideTitle {{ font-size:13px; font-weight:700; display:flex; justify-content:space-between; color:var(--text); }}
#sideSearch {{
  width:100%; background:var(--card2); border:0; border-radius:8px; padding:7px 10px;
  color:var(--text); font-size:12px; outline:none;
}}
#list {{ flex:1; overflow-y:auto; padding:8px; display:flex; flex-direction:column; gap:6px; }}
.pl-item {{
  display:flex; gap:9px; padding:7px; border-radius:10px; cursor:pointer; align-items:center;
  border:1px solid transparent; transition:background .12s;
}}
.pl-item:hover {{ background:var(--card2); }}
.pl-item.active {{ background:#2c1d22; border-color:var(--accent); }}
.pl-thumb {{
  width:72px; height:40px; border-radius:6px; background:var(--card2); flex-shrink:0;
  overflow:hidden; display:flex; align-items:center; justify-content:center; color:var(--muted); font-size:16px;
}}
.pl-thumb img {{ width:100%; height:100%; object-fit:cover; }}
.pl-info {{ min-width:0; flex:1; }}
.pl-name {{ font-size:12px; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.pl-sub {{ font-size:11px; color:var(--muted); margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
::-webkit-scrollbar {{ width:8px; }}
::-webkit-scrollbar-track {{ background:transparent; }}
::-webkit-scrollbar-thumb {{ background:#383844; border-radius:4px; }}
</style>
</head>
<body>
<div id="app">
  <div id="main">
    <div id="topbar">
      <div style="min-width:0">
        <div id="nowTitle">{PLAYER_TITLE}</div>
        <div id="nowMeta"></div>
      </div>
      <div class="top-actions">
        <button class="btn" id="btnFolder"></button>
        <button class="btn" id="btnExt"></button>
        <button class="btn active" id="btnSide"></button>
      </div>
    </div>
    <div id="stage">
      <video id="v" playsinline crossorigin="anonymous"></video>
      <div id="audioStage">
        <div id="audioBg"></div>
        <div id="audioCard">
          <div id="audioCover">♪</div>
          <div id="audioTitle"></div>
          <div id="audioMeta"></div>
        </div>
      </div>
      <div id="errBox">
        <p id="errText"></p>
        <button class="btn active" id="errExt"></button>
      </div>
    </div>
    <div id="controls">
      <div id="seekRow">
        <span class="time" id="tCur">0:00</span>
        <input id="seek" type="range" min="0" max="1000" value="0">
        <span class="time" id="tDur">0:00</span>
      </div>
      <div id="ctrlRow">
        <div class="group">
          <button class="btn icon" id="btnPrev">⏮</button>
          <button class="btn active icon" id="btnPlay" style="min-width:38px">▶</button>
          <button class="btn icon" id="btnNext">⏭</button>
          <button class="btn icon" id="btnMute">🔊</button>
          <input id="vol" type="range" min="0" max="1" step="0.02" value="0.9">
        </div>
        <div class="group">
          <select class="btn" id="selSpeed">
            <option value="0.5">0.5x</option>
            <option value="0.75">0.75x</option>
            <option value="1" selected>1x</option>
            <option value="1.25">1.25x</option>
            <option value="1.5">1.5x</option>
            <option value="2">2x</option>
          </select>
          <button class="btn" id="btnSubs" style="display:none">CC</button>
          <button class="btn" id="btnAuto"></button>
          <button class="btn icon" id="btnPip" title="PiP">⧉</button>
          <button class="btn icon" id="btnFs" title="Fullscreen">⛶</button>
        </div>
      </div>
    </div>
  </div>
  <aside id="sidebar">
    <div id="sideHead">
      <div id="sideTitle"><span id="sideLabel"></span><span id="sideCount" style="color:var(--muted)">0</span></div>
      <input id="sideSearch" type="text">
    </div>
    <div id="list"></div>
  </aside>
</div>
<script>
const CFG = {cfg};
const T = encodeURIComponent(CFG.token);
const S = CFG.s;
const v = document.getElementById('v');
const seek = document.getElementById('seek');
const vol = document.getElementById('vol');
const tCur = document.getElementById('tCur');
const tDur = document.getElementById('tDur');
const btnPlay = document.getElementById('btnPlay');
const btnMute = document.getElementById('btnMute');
const btnSubs = document.getElementById('btnSubs');
const btnAuto = document.getElementById('btnAuto');
const btnSide = document.getElementById('btnSide');
const btnPip = document.getElementById('btnPip');
const sidebar = document.getElementById('sidebar');
const listEl = document.getElementById('list');
const sideSearch = document.getElementById('sideSearch');
const audioStage = document.getElementById('audioStage');
const audioBg = document.getElementById('audioBg');
const audioCover = document.getElementById('audioCover');
const errBox = document.getElementById('errBox');
const errText = document.getElementById('errText');

document.getElementById('btnFolder').textContent = '📂 ' + S.folder;
document.getElementById('btnExt').textContent = '↗ ' + S.ext;
document.getElementById('btnSide').textContent = '☰ ' + S.playlist;
document.getElementById('btnAuto').textContent = S.autonext;
document.getElementById('errText').textContent = S.err;
document.getElementById('errExt').textContent = '↗ ' + S.ext;
document.getElementById('sideLabel').textContent = S.playlist;
document.getElementById('sideSearch').placeholder = S.search;
document.getElementById('btnPrev').title = S.prev;
document.getElementById('btnNext').title = S.next;
document.getElementById('selSpeed').title = S.speed;
document.getElementById('btnSubs').title = S.subs;

let items = [];
let curId = null;
let remuxTried = false;
let autoNext = true;
let subsOn = false;
let seeking = false;
let lastKnownDur = 0;

btnAuto.classList.toggle('active', autoNext);

function esc(s) {{
  return String(s || '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
}}
function fmtTime(sec) {{
  if (!isFinite(sec) || sec < 0) return '0:00';
  sec = Math.floor(sec);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  return h ? `${{h}}:${{String(m).padStart(2,'0')}}:${{String(s).padStart(2,'0')}}` : `${{m}}:${{String(s).padStart(2,'0')}}`;
}}
function fmtSize(n) {{
  if (!n) return '';
  const u = ['B','KB','MB','GB'];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) {{ n /= 1024; i++; }}
  return (i < 2 ? n.toFixed(0) : n.toFixed(1)) + ' ' + u[i];
}}
function curItem() {{ return items.find(x => x.id === curId) || null; }}
function curIndex() {{ return items.findIndex(x => x.id === curId); }}

async function loadItems() {{
  try {{
    const r = await fetch(`/api/items?token=${{T}}`);
    if (r.ok) items = await r.json();
  }} catch {{}}
  renderList();
}}

function renderList() {{
  const q = sideSearch.value.trim().toLowerCase();
  const filtered = q ? items.filter(x => `${{x.title}} ${{x.channel}} ${{x.ext}}`.toLowerCase().includes(q)) : items;
  document.getElementById('sideCount').textContent = filtered.length;
  listEl.innerHTML = filtered.map(it => {{
    const active = it.id === curId ? ' active' : '';
    const icon = it.kind === 'audio' ? '♪' : '▶';
    const thumb = it.has_thumb ? `<img src="/thumb/${{it.id}}?token=${{T}}" alt="">` : icon;
    const parts = [it.ext, it.duration ? fmtTime(it.duration) : '', it.resolution || ''].filter(Boolean);
    return `<div class="pl-item${{active}}" data-id="${{esc(it.id)}}">
      <div class="pl-thumb">${{thumb}}</div>
      <div class="pl-info">
        <div class="pl-name">${{esc(it.title)}}</div>
        <div class="pl-sub">${{esc(parts.join(' · '))}}</div>
      </div>
    </div>`;
  }}).join('');
  listEl.querySelectorAll('.pl-item').forEach(el => {{
    el.addEventListener('click', () => playId(el.dataset.id));
  }});
}}

function updateMediaSession(it) {{
  if (!('mediaSession' in navigator) || !it) return;
  try {{
    navigator.mediaSession.metadata = new MediaMetadata({{
      title: it.title || '',
      artist: it.channel || '',
      artwork: it.has_thumb ? [{{ src: `/thumb/${{it.id}}?token=${{T}}`, sizes: '224x126', type: 'image/jpeg' }}] : []
    }});
    navigator.mediaSession.setActionHandler('play', () => v.play());
    navigator.mediaSession.setActionHandler('pause', () => v.pause());
    navigator.mediaSession.setActionHandler('previoustrack', () => step(-1));
    navigator.mediaSession.setActionHandler('nexttrack', () => step(1));
  }} catch {{}}
}}

function clearTracks() {{
  v.querySelectorAll('track').forEach(tr => tr.remove());
  btnSubs.style.display = 'none';
  btnSubs.classList.remove('active');
  subsOn = false;
}}

async function checkSubs(id) {{
  try {{
    const r = await fetch(`/subs/${{id}}?token=${{T}}`);
    if (r.ok && curId === id) {{
      const tr = document.createElement('track');
      tr.kind = 'subtitles';
      tr.label = S.subs;
      tr.src = `/subs/${{id}}?token=${{T}}`;
      tr.default = false;
      v.appendChild(tr);
      btnSubs.style.display = '';
    }}
  }} catch {{}}
}}

function playId(id, useRemux = false) {{
  const it = items.find(x => x.id === id);
  if (!it) return;
  curId = id;
  remuxTried = useRemux;
  lastKnownDur = it.duration || 0;
  errBox.classList.remove('show');
  clearTracks();

  const metaParts = [it.channel, it.ext, it.resolution, fmtSize(it.size)].filter(Boolean);
  document.getElementById('nowTitle').textContent = it.title || '{PLAYER_TITLE}';
  document.getElementById('nowMeta').textContent = metaParts.join(' · ');
  tDur.textContent = fmtTime(lastKnownDur);
  tCur.textContent = '0:00';
  seek.value = 0;

  if (it.kind === 'audio') {{
    v.classList.add('hidden');
    audioStage.classList.add('show');
    btnPip.style.display = 'none';
    document.getElementById('audioTitle').textContent = it.title || '';
    document.getElementById('audioMeta').textContent = metaParts.join(' · ');
    if (it.has_thumb) {{
      const src = `/thumb/${{it.id}}?token=${{T}}`;
      audioCover.innerHTML = `<img src="${{src}}" alt="">`;
      audioBg.style.backgroundImage = `url('${{src}}')`;
    }} else {{
      audioCover.textContent = '♪';
      audioBg.style.backgroundImage = 'none';
    }}
  }} else {{
    v.classList.remove('hidden');
    audioStage.classList.remove('show');
    btnPip.style.display = '';
    checkSubs(id);
  }}

  const src = useRemux ? `/stream/${{id}}?token=${{T}}&remux=1` : `/media/${{id}}?token=${{T}}`;
  v.src = src;
  v.playbackRate = parseFloat(document.getElementById('selSpeed').value) || 1;
  v.play().catch(() => {{}});
  fetch(`/api/playing?token=${{T}}`, {{ method: 'POST' }}).catch(() => {{}});
  updateMediaSession(it);
  renderList();
  const active = listEl.querySelector('.pl-item.active');
  if (active) active.scrollIntoView({{ block: 'nearest' }});
}}

function step(delta) {{
  if (!items.length) return;
  const i = curIndex();
  const next = i < 0 ? 0 : (i + delta + items.length) % items.length;
  playId(items[next].id);
}}

v.addEventListener('play', () => {{ btnPlay.textContent = '⏸'; fetch(`/api/playing?token=${{T}}`, {{ method: 'POST' }}).catch(() => {{}}); }});
v.addEventListener('pause', () => {{ btnPlay.textContent = '▶'; }});
v.addEventListener('ended', () => {{ if (autoNext && items.length > 1) step(1); }});
v.addEventListener('timeupdate', () => {{
  const dur = isFinite(v.duration) && v.duration > 0 ? v.duration : lastKnownDur;
  tCur.textContent = fmtTime(v.currentTime);
  if (dur > 0) {{
    tDur.textContent = fmtTime(dur);
    if (!seeking) seek.value = Math.min(1000, Math.round((v.currentTime / dur) * 1000));
  }}
}});
v.addEventListener('error', () => {{
  if (!curId) return;
  const it = curItem();
  if (it && it.kind === 'video' && !remuxTried) {{
    playId(curId, true);
  }} else {{
    errBox.classList.add('show');
  }}
}});

btnPlay.addEventListener('click', () => v.paused ? v.play() : v.pause());
document.getElementById('btnPrev').addEventListener('click', () => step(-1));
document.getElementById('btnNext').addEventListener('click', () => step(1));
btnMute.addEventListener('click', () => {{
  v.muted = !v.muted;
  btnMute.textContent = v.muted || v.volume === 0 ? '🔇' : '🔊';
}});
vol.addEventListener('input', () => {{
  v.volume = parseFloat(vol.value);
  v.muted = v.volume === 0;
  btnMute.textContent = v.muted ? '🔇' : '🔊';
}});
seek.addEventListener('input', () => {{ seeking = true; }});
seek.addEventListener('change', () => {{
  const dur = isFinite(v.duration) && v.duration > 0 ? v.duration : lastKnownDur;
  if (dur > 0) v.currentTime = (seek.value / 1000) * dur;
  seeking = false;
}});
document.getElementById('selSpeed').addEventListener('change', e => {{ v.playbackRate = parseFloat(e.target.value) || 1; }});
btnSubs.addEventListener('click', () => {{
  subsOn = !subsOn;
  for (let i = 0; i < v.textTracks.length; i++) v.textTracks[i].mode = subsOn ? 'showing' : 'hidden';
  btnSubs.classList.toggle('active', subsOn);
}});
btnAuto.addEventListener('click', () => {{ autoNext = !autoNext; btnAuto.classList.toggle('active', autoNext); }});
btnSide.addEventListener('click', () => {{
  sidebar.classList.toggle('hidden');
  btnSide.classList.toggle('active', !sidebar.classList.contains('hidden'));
}});
btnPip.addEventListener('click', () => {{
  if (document.pictureInPictureElement) document.exitPictureInPicture().catch(() => {{}});
  else if (v.requestPictureInPicture) v.requestPictureInPicture().catch(() => {{}});
}});
function toggleFs() {{
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {{}});
  else document.getElementById('main').requestFullscreen().catch(() => {{}});
}}
document.getElementById('btnFs').addEventListener('click', toggleFs);
v.addEventListener('dblclick', toggleFs);
document.getElementById('btnFolder').addEventListener('click', () => curId && fetch(`/api/show_folder/${{curId}}?token=${{T}}`, {{ method: 'POST' }}));
document.getElementById('btnExt').addEventListener('click', () => curId && fetch(`/api/open_external/${{curId}}?token=${{T}}`, {{ method: 'POST' }}));
document.getElementById('errExt').addEventListener('click', () => curId && fetch(`/api/open_external/${{curId}}?token=${{T}}`, {{ method: 'POST' }}));
sideSearch.addEventListener('input', renderList);

document.addEventListener('keydown', e => {{
  if (document.activeElement === sideSearch) return;
  const k = e.key.toLowerCase();
  if (k === ' ' || k === 'k') {{ e.preventDefault(); v.paused ? v.play() : v.pause(); }}
  else if (k === 'arrowleft') {{ e.preventDefault(); v.currentTime = Math.max(0, v.currentTime - 5); }}
  else if (k === 'arrowright') {{ e.preventDefault(); v.currentTime = v.currentTime + 5; }}
  else if (k === 'j') {{ v.currentTime = Math.max(0, v.currentTime - 10); }}
  else if (k === 'l') {{ v.currentTime = v.currentTime + 10; }}
  else if (k === 'arrowup') {{ e.preventDefault(); v.volume = Math.min(1, v.volume + 0.05); vol.value = v.volume; }}
  else if (k === 'arrowdown') {{ e.preventDefault(); v.volume = Math.max(0, v.volume - 0.05); vol.value = v.volume; }}
  else if (k === 'm') {{ btnMute.click(); }}
  else if (k === 'f') {{ toggleFs(); }}
  else if (k === 'n') {{ step(1); }}
  else if (k === 'p') {{ step(-1); }}
}});

function connectEvents() {{
  const es = new EventSource(`/api/events?token=${{T}}`);
  es.onmessage = async e => {{
    try {{
      const msg = JSON.parse(e.data);
      if (msg.cmd === 'play') {{ await loadItems(); playId(msg.id); }}
      else if (msg.cmd === 'pause') {{ v.pause(); }}
      else if (msg.cmd === 'refresh') {{ await loadItems(); }}
      else if (msg.cmd === 'close') {{ window.close(); }}
    }} catch {{}}
  }};
}}

(async () => {{
  await loadItems();
  connectEvents();
  if (CFG.initialId) playId(CFG.initialId);
  else if (items.length) playId(items[0].id);
}})();
</script>
</body>
</html>
"""


class MediaServer:
    """Localhost HTTP streaming server + Chromium app-mode player window."""

    def __init__(self, library, app_dir, icon_path, ffmpeg_getter, on_player_playing=None):
        self.library = library
        self.profile_dir = Path(app_dir) / "player_profile"
        self.icon_path = Path(icon_path)
        self._ffmpeg_getter = ffmpeg_getter
        self._on_player_playing = on_player_playing
        self.token = secrets.token_urlsafe(16)
        self._lock = threading.Lock()
        self._server = None
        self._thread = None
        self.port = None
        self.queue_items = []
        self._sse_clients = []
        self._subs_cache = {}
        self._browser_proc = None

    def _sanitize_item(self, it):
        return {
            "id": it["id"],
            "kind": it["kind"],
            "title": it.get("title") or "",
            "channel": it.get("channel") or "",
            "duration": it.get("duration"),
            "ext": it.get("ext") or "",
            "resolution": it.get("resolution") or "",
            "size": it.get("size") or 0,
            "has_thumb": bool(self.library.thumb_path(it)),
        }

    def start(self):
        with self._lock:
            if self._server:
                return self.port
            srv = self

            class Handler(BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"

                def log_message(self, fmt, *args):
                    pass

                def _send_bytes(self, code, data, ctype, extra_headers=None):
                    self.send_response(code)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-store")
                    if extra_headers:
                        for k, v in extra_headers.items():
                            self.send_header(k, v)
                    self.end_headers()
                    if self.command != "HEAD":
                        self.wfile.write(data)

                def _auth(self, qs):
                    tok = (qs.get("token") or [""])[0]
                    return secrets.compare_digest(tok, srv.token)

                def do_HEAD(self):
                    self.do_GET()

                def do_GET(self):
                    try:
                        parsed = urlparse(self.path)
                        qs = parse_qs(parsed.query)
                        if not self._auth(qs):
                            self._send_bytes(403, b"Forbidden", "text/plain")
                            return
                        path = parsed.path
                        if path == "/player":
                            iid = (qs.get("id") or [""])[0]
                            html = _build_player_html(srv.token, iid).encode("utf-8")
                            self._send_bytes(200, html, "text/html; charset=utf-8")
                        elif path == "/icon.png":
                            if srv.icon_path.exists():
                                self._send_bytes(200, srv.icon_path.read_bytes(), "image/png")
                            else:
                                self._send_bytes(404, b"", "text/plain")
                        elif path == "/api/items":
                            with srv._lock:
                                data = [srv._sanitize_item(it) for it in srv.queue_items]
                            self._send_bytes(
                                200,
                                json.dumps(data, ensure_ascii=False).encode("utf-8"),
                                "application/json; charset=utf-8",
                            )
                        elif path == "/api/events":
                            self._handle_sse()
                        elif path.startswith("/thumb/"):
                            iid = path[len("/thumb/"):]
                            it = srv.library.get(iid)
                            tp = srv.library.thumb_path(it)
                            if tp and tp.exists():
                                self._send_bytes(200, tp.read_bytes(), "image/jpeg")
                            else:
                                self._send_bytes(404, b"", "text/plain")
                        elif path.startswith("/media/"):
                            self._handle_media(path[len("/media/"):])
                        elif path.startswith("/stream/"):
                            self._handle_remux(path[len("/stream/"):])
                        elif path.startswith("/subs/"):
                            self._handle_subs(path[len("/subs/"):])
                        else:
                            self._send_bytes(404, b"Not found", "text/plain")
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass
                    except Exception:
                        try:
                            self._send_bytes(500, b"Error", "text/plain")
                        except Exception:
                            pass

                def do_POST(self):
                    try:
                        parsed = urlparse(self.path)
                        qs = parse_qs(parsed.query)
                        if not self._auth(qs):
                            self._send_bytes(403, b"Forbidden", "text/plain")
                            return
                        path = parsed.path
                        if path == "/api/playing":
                            if srv._on_player_playing:
                                srv._on_player_playing()
                            self._send_bytes(200, b"ok", "text/plain")
                        elif path.startswith("/api/open_external/"):
                            it = srv.library.get(path[len("/api/open_external/"):])
                            if it and os.path.exists(it["path"]):
                                os.startfile(it["path"])
                                self._send_bytes(200, b"ok", "text/plain")
                            else:
                                self._send_bytes(404, b"", "text/plain")
                        elif path.startswith("/api/show_folder/"):
                            it = srv.library.get(path[len("/api/show_folder/"):])
                            if it and os.path.exists(it["path"]):
                                subprocess.Popen(["explorer", "/select,", os.path.normpath(it["path"])])
                                self._send_bytes(200, b"ok", "text/plain")
                            else:
                                self._send_bytes(404, b"", "text/plain")
                        else:
                            self._send_bytes(404, b"", "text/plain")
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass

                def _handle_media(self, iid):
                    it = srv.library.get(iid)
                    if not it or not os.path.exists(it["path"]):
                        self._send_bytes(404, b"Not found", "text/plain")
                        return
                    fpath = it["path"]
                    total = os.path.getsize(fpath)
                    ctype = MIME_MAP.get(Path(fpath).suffix.lower(), "application/octet-stream")
                    rng = _parse_range(self.headers.get("Range"), total)
                    if rng == "invalid":
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{total}")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    if rng is None:
                        start, end, status = 0, max(0, total - 1), 200
                        length = total
                    else:
                        start, end = rng
                        status = 206
                        length = end - start + 1

                    self.send_response(status)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Length", str(length))
                    if status == 206:
                        self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                    self.end_headers()
                    if self.command == "HEAD" or length == 0:
                        return
                    with open(fpath, "rb") as f:
                        f.seek(start)
                        left = length
                        while left > 0:
                            chunk = f.read(min(65536, left))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            left -= len(chunk)

                def _handle_remux(self, iid):
                    it = srv.library.get(iid)
                    ffmpeg = srv._ffmpeg_getter()
                    if not it or not os.path.exists(it["path"]) or not ffmpeg:
                        self._send_bytes(404, b"Not found", "text/plain")
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "video/mp4")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    if self.command == "HEAD":
                        return
                    proc = subprocess.Popen(
                        [
                            ffmpeg, "-v", "error", "-i", it["path"],
                            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                            "-movflags", "frag_keyframe+empty_moov+default_base_moof",
                            "-f", "mp4", "pipe:1",
                        ],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                        creationflags=NO_WINDOW,
                    )
                    try:
                        while True:
                            chunk = proc.stdout.read(65536)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass
                    finally:
                        try:
                            if proc.poll() is None:
                                proc.kill()
                            proc.wait(timeout=1.5)
                        except Exception:
                            pass
                        try:
                            if proc.stdout:
                                proc.stdout.close()
                        except Exception:
                            pass

                def _handle_subs(self, iid):
                    with srv._lock:
                        if iid in srv._subs_cache:
                            cached = srv._subs_cache[iid]
                            if cached:
                                self._send_bytes(200, cached, "text/vtt; charset=utf-8")
                            else:
                                self._send_bytes(404, b"", "text/plain")
                            return
                    it = srv.library.get(iid)
                    ffmpeg = srv._ffmpeg_getter()
                    if not it or not os.path.exists(it["path"]) or not ffmpeg:
                        self._send_bytes(404, b"", "text/plain")
                        return
                    data = b""
                    try:
                        r = subprocess.run(
                            [ffmpeg, "-v", "error", "-i", it["path"], "-map", "0:s:0", "-f", "webvtt", "pipe:1"],
                            capture_output=True,
                            timeout=10,
                            creationflags=NO_WINDOW,
                        )
                        if r.returncode == 0 and r.stdout.strip().startswith(b"WEBVTT"):
                            data = r.stdout
                    except Exception:
                        pass
                    with srv._lock:
                        srv._subs_cache[iid] = data
                    if data:
                        self._send_bytes(200, data, "text/vtt; charset=utf-8")
                    else:
                        self._send_bytes(404, b"", "text/plain")

                def _handle_sse(self):
                    q = queue.Queue()
                    with srv._lock:
                        srv._sse_clients.append(q)
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
                    self.end_headers()
                    try:
                        self.wfile.write(b": connected\n\n")
                        self.wfile.flush()
                        while True:
                            try:
                                msg = q.get(timeout=15)
                            except queue.Empty:
                                self.wfile.write(b": keepalive\n\n")
                                self.wfile.flush()
                                continue
                            if msg is None:
                                break
                            payload = f"data: {json.dumps(msg, ensure_ascii=False)}\n\n".encode("utf-8")
                            self.wfile.write(payload)
                            self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass
                    finally:
                        with srv._lock:
                            if q in srv._sse_clients:
                                srv._sse_clients.remove(q)

            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            httpd.daemon_threads = True
            self._server = httpd
            self.port = httpd.server_address[1]
            self._thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            self._thread.start()
            return self.port

    def _broadcast(self, msg):
        with self._lock:
            clients = list(self._sse_clients)
        for q in clients:
            try:
                q.put_nowait(msg)
            except Exception:
                pass
        return bool(clients)

    def open_item(self, item_id, queue_items):
        with self._lock:
            self.queue_items = list(queue_items or [])
        port = self.start()
        if self._broadcast({"cmd": "play", "id": item_id}):
            _focus_player_window()
            return
        url = f"http://127.0.0.1:{port}/player?token={self.token}&id={item_id}"
        browser = _find_chromium_app_browser()
        if browser:
            try:
                self.profile_dir.mkdir(parents=True, exist_ok=True)
                self._browser_proc = subprocess.Popen(
                    [
                        browser,
                        f"--app={url}",
                        "--window-size=1120,680",
                        f"--user-data-dir={self.profile_dir}",
                        "--no-first-run",
                        "--no-default-browser-check",
                        "--force-dark-mode",
                    ],
                    creationflags=NO_WINDOW,
                )
                return
            except Exception:
                pass
        webbrowser.open(url)

    def pause_external(self):
        self._broadcast({"cmd": "pause"})

    def notify_refresh(self, queue_items):
        with self._lock:
            self.queue_items = list(queue_items or [])
        self._broadcast({"cmd": "refresh"})

    def shutdown(self):
        self._broadcast({"cmd": "close"})
        with self._lock:
            clients = list(self._sse_clients)
            self._sse_clients.clear()
            srv = self._server
            self._server = None
        for q in clients:
            try:
                q.put_nowait(None)
            except Exception:
                pass
        if srv:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
