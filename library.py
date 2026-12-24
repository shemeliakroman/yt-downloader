"""Local media library manager for YT Downloader."""
import ctypes
from ctypes import wintypes
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from PIL import Image

VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v"}
AUDIO_EXTS = {".mp3", ".m4a", ".opus", ".flac", ".wav", ".ogg", ".aac"}
MEDIA_EXTS = VIDEO_EXTS | AUDIO_EXTS
SKIP_EXTS = {".part", ".ytdl", ".tmp"}
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
THUMB_SIZE = (224, 126)

_ID_SUFFIX_RE = re.compile(r"\s*\[[A-Za-z0-9_-]{8,15}\]$")
_YT_ID_RE = re.compile(r"\[([A-Za-z0-9_-]{11})\]$")


def make_id(path):
    norm = os.path.normcase(os.path.abspath(path)).encode("utf-8")
    return hashlib.sha1(norm).hexdigest()[:12]


def find_ffprobe(ffmpeg):
    if ffmpeg:
        cand = Path(ffmpeg).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
        if cand.exists():
            return str(cand)
    return shutil.which("ffprobe")


def format_resolution(height):
    try:
        h = int(height or 0)
    except Exception:
        return ""
    if h <= 0:
        return ""
    if h >= 4320:
        return "8K"
    if h >= 2160:
        return "4K"
    if h >= 1440:
        return "2K"
    return f"{h}p"


def clean_title(path):
    stem = Path(path).stem
    cleaned = _ID_SUFFIX_RE.sub("", stem).strip()
    return cleaned or stem


def extract_yt_id(path_or_url):
    text = str(path_or_url or "")
    m = re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})", text)
    if m:
        return m.group(1)
    stem = Path(text).stem
    m = _YT_ID_RE.search(stem)
    return m.group(1) if m else None


def probe_media(path, ffprobe):
    if not ffprobe or not os.path.exists(path):
        return {}
    try:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
            capture_output=True,
            timeout=12,
            creationflags=NO_WINDOW,
        )
        if r.returncode != 0 or not r.stdout:
            return {}
        data = json.loads(r.stdout.decode("utf-8", errors="replace"))
    except Exception:
        return {}

    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    tags = {str(k).lower(): str(v) for k, v in (fmt.get("tags") or {}).items()}

    duration = None
    try:
        d = float(fmt.get("duration") or 0)
        if d > 0:
            duration = int(round(d))
    except Exception:
        pass

    has_video = False
    resolution = ""
    for st in streams:
        ctype = st.get("codec_type")
        disp = st.get("disposition") or {}
        if ctype == "video" and not disp.get("attached_pic"):
            has_video = True
            h = st.get("height")
            if h and not resolution:
                resolution = format_resolution(h)
            if duration is None:
                try:
                    sd = float(st.get("duration") or 0)
                    if sd > 0:
                        duration = int(round(sd))
                except Exception:
                    pass

    if not has_video:
        br = fmt.get("bit_rate")
        if not br:
            for st in streams:
                if st.get("codec_type") == "audio" and st.get("bit_rate"):
                    br = st.get("bit_rate")
                    break
        try:
            kbps = int(float(br) // 1000) if br else 0
            if kbps > 0:
                resolution = f"{kbps} kbps"
        except Exception:
            pass

    title = tags.get("title", "").strip()
    artist = (tags.get("artist") or tags.get("album_artist") or "").strip()
    url = ""
    for key in ("purl", "comment"):
        val = tags.get(key, "").strip()
        if val.startswith("http://") or val.startswith("https://"):
            m = re.search(r"https?://\S+", val)
            if m:
                url = m.group(0)
                break

    return {
        "duration": duration,
        "resolution": resolution,
        "title": title,
        "artist": artist,
        "url": url or None,
        "has_video": has_video,
    }


def _save_cropped_thumb(raw_bytes, out_jpg):
    if not raw_bytes:
        return False
    img = Image.open(io.BytesIO(raw_bytes))
    img.load()
    img = img.convert("RGB")
    tw, th = THUMB_SIZE
    r = max(tw / img.width, th / img.height)
    nw, nh = max(tw, int(img.width * r + 0.5)), max(th, int(img.height * r + 0.5))
    img = img.resize((nw, nh), Image.LANCZOS)
    left = (nw - tw) // 2
    top = (nh - th) // 2
    cropped = img.crop((left, top, left + tw, top + th))
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    cropped.save(out_jpg, "JPEG", quality=82, optimize=True)
    return True


def _run_ffmpeg_frame(ffmpeg, args):
    try:
        r = subprocess.run(
            [ffmpeg, "-y", "-v", "error"] + args,
            capture_output=True,
            timeout=12,
            creationflags=NO_WINDOW,
        )
        if r.returncode == 0 and r.stdout:
            return r.stdout
    except Exception:
        pass
    return b""


def generate_thumb(path, kind, out_jpg, ffmpeg, duration=None):
    out_jpg = Path(out_jpg)
    if not ffmpeg or not os.path.exists(path):
        return None
    raw = b""
    if kind == "audio":
        raw = _run_ffmpeg_frame(
            ffmpeg,
            ["-i", path, "-an", "-map", "0:v:0", "-frames:v", "1",
             "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
        )
    else:
        seek = min(5, int((duration or 10) * 0.15))
        if seek > 0:
            raw = _run_ffmpeg_frame(
                ffmpeg,
                ["-ss", str(seek), "-i", path, "-map", "0:v:0", "-frames:v", "1",
                 "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
            )
        if not raw:
            raw = _run_ffmpeg_frame(
                ffmpeg,
                ["-i", path, "-map", "0:v:0", "-frames:v", "1",
                 "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
            )
    if raw:
        try:
            if _save_cropped_thumb(raw, out_jpg):
                return out_jpg.name
        except Exception:
            pass
    return None


def _download_yt_thumb(url_or_path, out_jpg):
    vid = extract_yt_id(url_or_path)
    if not vid:
        return None
    try:
        req = urllib.request.Request(
            f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",
            headers={"User-Agent": "YT Downloader/2.2"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            blob = resp.read()
        if _save_cropped_thumb(blob, Path(out_jpg)):
            return Path(out_jpg).name
    except Exception:
        pass
    return None


def send_to_recycle_bin(path):
    if not path or not os.path.exists(path):
        return True
    norm = os.path.normpath(os.path.abspath(path))
    if os.name == "nt":
        try:
            class SHFILEOPSTRUCTW(ctypes.Structure):
                _fields_ = [
                    ("hwnd", wintypes.HWND),
                    ("wFunc", wintypes.UINT),
                    ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR),
                    ("fFlags", wintypes.WORD),
                    ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p),
                    ("lpszProgressTitle", wintypes.LPCWSTR),
                ]

            FO_DELETE = 3
            FOF_SILENT = 0x0004
            FOF_NOCONFIRMATION = 0x0010
            FOF_ALLOWUNDO = 0x0040
            FOF_NOERRORUI = 0x0400

            buf = ctypes.create_unicode_buffer(norm + "\0\0")
            op = SHFILEOPSTRUCTW()
            op.hwnd = None
            op.wFunc = FO_DELETE
            op.pFrom = ctypes.cast(buf, wintypes.LPCWSTR)
            op.pTo = None
            op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_NOERRORUI | FOF_SILENT
            op.fAnyOperationsAborted = False
            op.hNameMappings = None
            op.lpszProgressTitle = None

            rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
            if rc == 0 and not op.fAnyOperationsAborted:
                return True
        except Exception:
            pass
    try:
        os.remove(norm)
        return True
    except OSError:
        return False


def _norm_folder(folder):
    return os.path.normpath(os.path.abspath(folder))


class Library:
    def __init__(self, app_dir):
        self.app_dir = Path(app_dir)
        self.db_path = self.app_dir / "library.json"
        self.thumbs_dir = self.app_dir / "thumbs"
        self.thumbs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.folders = []
        self.items = []
        self._by_id = {}

    def load(self):
        with self._lock:
            self.folders = []
            self.items = []
            self._by_id = {}
            if not self.db_path.exists():
                return
            try:
                data = json.loads(self.db_path.read_text("utf-8"))
                if not isinstance(data, dict):
                    return
                seen_f = set()
                for f in data.get("folders") or []:
                    if isinstance(f, str) and f.strip():
                        nf = _norm_folder(f)
                        key = os.path.normcase(nf)
                        if key not in seen_f:
                            seen_f.add(key)
                            self.folders.append(nf)
                for it in data.get("items") or []:
                    if isinstance(it, dict) and it.get("id") and it.get("path"):
                        self.items.append(it)
                        self._by_id[it["id"]] = it
            except Exception:
                pass

    def save(self):
        with self._lock:
            self._save_locked()

    def _save_locked(self):
        try:
            self.app_dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "version": 1,
                "folders": list(self.folders),
                "items": list(self.items),
            }
            tmp = self.db_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
            os.replace(tmp, self.db_path)
        except Exception:
            pass

    def _add_folder_locked(self, folder):
        if not folder:
            return
        nf = _norm_folder(folder)
        key = os.path.normcase(nf)
        if all(os.path.normcase(f) != key for f in self.folders):
            self.folders.append(nf)

    def add_folder(self, folder):
        with self._lock:
            self._add_folder_locked(folder)
            self._save_locked()

    def _upsert_locked(self, item):
        iid = item["id"]
        if iid in self._by_id:
            self._by_id[iid].update(item)
            return self._by_id[iid]
        self.items.append(item)
        self._by_id[iid] = item
        return item

    def add_from_download(self, filepath, info_dict, mode, ffmpeg):
        if not filepath or not os.path.exists(filepath):
            return None
        path = os.path.normpath(os.path.abspath(filepath))
        iid = make_id(path)
        ext = Path(path).suffix.lstrip(".").upper()
        ext_low = Path(path).suffix.lower()
        kind = "audio" if (mode == "audio" or ext_low in AUDIO_EXTS) else "video"
        info = info_dict or {}

        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0

        title = (info.get("title") or "").strip() or clean_title(path)
        channel = (info.get("uploader") or info.get("channel") or info.get("artist") or "").strip()
        duration = None
        try:
            if info.get("duration"):
                duration = int(round(float(info["duration"])))
        except Exception:
            pass

        resolution = ""
        if kind == "video":
            resolution = format_resolution(info.get("height"))
        else:
            abr = info.get("abr") or info.get("tbr")
            try:
                if abr and float(abr) > 0:
                    resolution = f"{int(round(float(abr)))} kbps"
            except Exception:
                pass

        url = info.get("webpage_url") or info.get("original_url") or None
        if isinstance(url, str) and not url.startswith(("http://", "https://")):
            url = None

        if duration is None or not resolution:
            probed = probe_media(path, find_ffprobe(ffmpeg))
            if duration is None:
                duration = probed.get("duration")
            if not resolution:
                resolution = probed.get("resolution") or ""
            if not channel and probed.get("artist"):
                channel = probed["artist"]
            if not url and probed.get("url"):
                url = probed["url"]

        item = {
            "id": iid,
            "path": path,
            "kind": kind,
            "title": title,
            "channel": channel,
            "duration": duration,
            "ext": ext,
            "resolution": resolution,
            "size": size,
            "url": url,
            "thumb": None,
            "added_at": time.time(),
        }

        with self._lock:
            existing = self._by_id.get(iid)
            if existing and existing.get("thumb"):
                item["thumb"] = existing["thumb"]
            stored = self._upsert_locked(item)
            self._save_locked()

        out_jpg = self.thumbs_dir / f"{iid}.jpg"
        thumb_name = None
        if not out_jpg.exists():
            thumb_name = generate_thumb(path, kind, out_jpg, ffmpeg, duration=duration)
            if not thumb_name:
                thumb_name = _download_yt_thumb(url or path, out_jpg)
        else:
            thumb_name = out_jpg.name

        if thumb_name:
            with self._lock:
                stored["thumb"] = thumb_name
                self._save_locked()
        return dict(stored)

    def _iter_media_files(self, folder, max_depth=2):
        root = _norm_folder(folder)
        if not os.path.isdir(root):
            return
        base_depth = root.rstrip(os.sep).count(os.sep)
        for dirpath, dirnames, filenames in os.walk(root):
            cur_depth = dirpath.rstrip(os.sep).count(os.sep) - base_depth
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            if cur_depth >= max_depth:
                dirnames[:] = []
            for fn in filenames:
                low = fn.lower()
                ext = os.path.splitext(low)[1]
                if ext in SKIP_EXTS or ext not in MEDIA_EXTS:
                    continue
                if low.endswith(".part") or ".part." in low:
                    continue
                yield os.path.join(dirpath, fn)

    def scan_folder(self, folder, ffmpeg, on_progress=None, cancel_event=None):
        if not folder or not os.path.isdir(folder):
            return 0
        self.add_folder(folder)
        ffprobe = find_ffprobe(ffmpeg)
        added = 0
        scanned = 0

        for path in self._iter_media_files(folder, max_depth=2):
            if cancel_event and cancel_event.is_set():
                break
            scanned += 1
            norm_path = os.path.normpath(os.path.abspath(path))
            iid = make_id(norm_path)

            with self._lock:
                existing = self._by_id.get(iid)
                needs_meta = existing is None
                needs_thumb = (
                    existing is None
                    or not existing.get("thumb")
                    or not (self.thumbs_dir / existing["thumb"]).exists()
                )

            if not needs_meta and not needs_thumb:
                try:
                    sz = os.path.getsize(norm_path)
                    with self._lock:
                        if existing["size"] != sz:
                            existing["size"] = sz
                except OSError:
                    pass
                continue

            ext_low = Path(norm_path).suffix.lower()
            ext = ext_low.lstrip(".").upper()
            kind = "video" if ext_low in VIDEO_EXTS else "audio"

            if needs_meta:
                try:
                    st = os.stat(norm_path)
                    size = st.st_size
                    mtime = st.st_mtime
                except OSError:
                    continue

                probed = probe_media(norm_path, ffprobe)
                title = probed.get("title") or clean_title(norm_path)
                channel = probed.get("artist") or ""
                duration = probed.get("duration")
                resolution = probed.get("resolution") or ""
                url = probed.get("url")
                if not url:
                    vid = extract_yt_id(norm_path)
                    if vid and _YT_ID_RE.search(Path(norm_path).stem):
                        url = f"https://www.youtube.com/watch?v={vid}"

                out_jpg = self.thumbs_dir / f"{iid}.jpg"
                thumb_name = out_jpg.name if out_jpg.exists() else generate_thumb(
                    norm_path, kind, out_jpg, ffmpeg, duration=duration
                )
                item = {
                    "id": iid,
                    "path": norm_path,
                    "kind": kind,
                    "title": title,
                    "channel": channel,
                    "duration": duration,
                    "ext": ext,
                    "resolution": resolution,
                    "size": size,
                    "url": url,
                    "thumb": thumb_name,
                    "added_at": mtime,
                }
                with self._lock:
                    self._upsert_locked(item)
                added += 1
            else:
                out_jpg = self.thumbs_dir / f"{iid}.jpg"
                thumb_name = generate_thumb(
                    norm_path, existing["kind"], out_jpg, ffmpeg, duration=existing.get("duration")
                )
                if thumb_name:
                    with self._lock:
                        existing["thumb"] = thumb_name

            if on_progress:
                on_progress(added, scanned)
            if added > 0 and added % 15 == 0:
                self.save()

        self.save()
        return added

    def refresh_all(self, ffmpeg, on_progress=None, cancel_event=None):
        missing = 0
        with self._lock:
            folders = list(self.folders)
            for it in self.items:
                p = it["path"]
                if os.path.exists(p):
                    try:
                        it["size"] = os.path.getsize(p)
                    except OSError:
                        pass
                else:
                    missing += 1
        self.save()

        added = 0
        for folder in folders:
            if cancel_event and cancel_event.is_set():
                break
            added += self.scan_folder(folder, ffmpeg, on_progress=on_progress, cancel_event=cancel_event)
        return added, missing

    def remove(self, item_id, delete_file=False):
        with self._lock:
            it = self._by_id.pop(item_id, None)
            if not it:
                return False
            self.items = [x for x in self.items if x.get("id") != item_id]
            thumb = it.get("thumb")
            path = it.get("path")
            self._save_locked()

        if thumb:
            try:
                tpath = self.thumbs_dir / thumb
                if tpath.exists():
                    tpath.unlink()
            except OSError:
                pass
        if delete_file and path and os.path.exists(path):
            send_to_recycle_bin(path)
        return True

    def get(self, item_id):
        with self._lock:
            it = self._by_id.get(item_id)
            return dict(it) if it else None

    def list_items(self, kind="all", query="", sort="newest"):
        q = (query or "").strip().lower()
        with self._lock:
            snapshot = [dict(it) for it in self.items]

        out = []
        for it in snapshot:
            if kind in ("video", "audio") and it.get("kind") != kind:
                continue
            if q:
                hay = f"{it.get('title', '')} {it.get('channel', '')} {it.get('ext', '')} {os.path.basename(it.get('path', ''))}".lower()
                if q not in hay:
                    continue
            it["exists"] = os.path.exists(it["path"])
            out.append(it)

        if sort == "oldest":
            out.sort(key=lambda x: x.get("added_at") or 0)
        elif sort == "name":
            out.sort(key=lambda x: (x.get("title") or "").lower())
        elif sort == "size":
            out.sort(key=lambda x: x.get("size") or 0, reverse=True)
        else:
            out.sort(key=lambda x: x.get("added_at") or 0, reverse=True)
        return out

    def count(self):
        with self._lock:
            return len(self.items)

    def thumb_path(self, item):
        if not item:
            return None
        name = item.get("thumb")
        if not name:
            return None
        p = self.thumbs_dir / name
        return p if p.exists() else None
