import os, time, threading, mimetypes, subprocess
from datetime import datetime, timezone
from hashlib import md5
from wsgiref.handlers import format_date_time

from flask import Flask, render_template, jsonify, request, Response, abort, send_file
from flask_socketio import SocketIO
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from PIL import Image

BASE_DIR = os.path.dirname(__file__)
MEDIA_DIR = os.path.join(BASE_DIR, "media")
THUMB_DIR = os.path.join(BASE_DIR, "media_cache")  # cache de thumbs

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
VIDEO_EXT = {".mp4", ".webm", ".ogg"}

# MIME extra (Windows costuma precisar)
mimetypes.add_type("video/mp4", ".mp4")
mimetypes.add_type("video/webm", ".webm")
mimetypes.add_type("video/ogg", ".ogv")
mimetypes.add_type("image/webp", ".webp")

app = Flask(__name__, static_folder="static", static_url_path="/static", template_folder="templates")
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 3600  # CSS/JS

socketio = SocketIO(app, cors_allowed_origins="*", ping_interval=10, ping_timeout=30)

os.makedirs(MEDIA_DIR, exist_ok=True)
os.makedirs(THUMB_DIR, exist_ok=True)

# ---------- util ----------
def _stat_info(fullpath):
    st = os.stat(fullpath)
    size = st.st_size
    mtime = int(st.st_mtime)
    last_mod = format_date_time(mtime)
    etag = f'W/"{size:x}-{mtime:x}"'
    return size, mtime, last_mod, etag

def _guess_mime(filename):
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".jpg": return "image/jpeg"
    if ext in (".png", ".gif", ".webp"): return f"image/{ext[1:]}"
    if ext == ".mp4": return "video/mp4"
    if ext == ".webm": return "video/webm"
    if ext in (".ogg", ".ogv"): return "video/ogg"
    return "application/octet-stream"

# Preferir MP4 no lugar de GIF se já existir <nome>.mp4 gerado pelo script de normalização
def _map_gif_to_mp4_if_exists(path):
    base, ext = os.path.splitext(path)
    if ext.lower() == ".gif":
        mp4 = base + ".mp4"
        if os.path.isfile(mp4):
            return mp4
    return path

def list_media():
    items = []
    for fname in sorted(os.listdir(MEDIA_DIR)):
        full = os.path.join(MEDIA_DIR, fname)
        if not os.path.isfile(full):
            continue
        full = _map_gif_to_mp4_if_exists(full)  # preferir a versão MP4 do GIF
        fname = os.path.basename(full)
        ext = os.path.splitext(fname)[1].lower()
        if ext not in IMAGE_EXT and ext not in VIDEO_EXT:
            continue
        _, mtime, _, _ = _stat_info(full)
        items.append({
            "name": fname,
            "url": f"/media/{fname}",
            "ver": mtime,                                    # versão estável (muda só quando o arquivo muda)
            "type": "video" if ext in VIDEO_EXT else "image" # GIF vira "video" se houver .mp4
        })
    return items

# ---------- páginas ----------
@app.route("/")
def index():
    v = int(time.time())  # cache-busting leve p/ CSS/JS durante dev
    return render_template("index.html", v=v)

@app.route("/api/files")
def api_files():
    return jsonify(items=list_media())

# ---------- thumbnails (imagens já redimensionadas + cache em disco) ----------
# uso: /thumb/1280x720/<arquivo>?v=<mtime>
@app.route("/thumb/<size>/<path:filename>")
def thumb(size, filename):
    src = os.path.join(MEDIA_DIR, filename)
    if not os.path.isfile(src):
        return abort(404)
    w_str, h_str = size.lower().split("x")
    w = max(1, int(w_str))
    h = max(1, int(h_str))
    # chave inclui mtime p/ invalidar cache se o original mudar
    key = md5(f"{filename}-{w}x{h}-{os.path.getmtime(src)}".encode()).hexdigest()
    dst = os.path.join(THUMB_DIR, f"{key}.jpg")
    if not os.path.exists(dst):
        with Image.open(src) as im:
            im = im.convert("RGB")
            im.thumbnail((w, h))  # mantém proporção
            im.save(dst, "JPEG", quality=82, optimize=True)
    resp = send_file(dst, mimetype="image/jpeg")
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return resp

# ---------- /media com Range (206) + cache forte ----------
def _range_stream(path, start, end, chunk=1024*1024):
    with open(path, "rb") as f:
        f.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            data = f.read(min(chunk, remaining))
            if not data: break
            yield data
            remaining -= len(data)

@app.route("/media/<path:filename>")
def media(filename):
    full = os.path.join(MEDIA_DIR, filename)
    # preferir .mp4 caso o cliente aponte /media/arquivo.gif, mas existe arquivo.mp4
    full = _map_gif_to_mp4_if_exists(full)
    if not os.path.isfile(full):
        return abort(404)

    size, mtime, last_mod, etag = _stat_info(full)
    mime = _guess_mime(full)

    # Condicional (304)
    inm = request.headers.get("If-None-Match")
    ims = request.headers.get("If-Modified-Since")
    if inm and inm == etag:
        resp = Response(status=304)
        resp.headers["ETag"] = etag
        resp.headers["Last-Modified"] = last_mod
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        resp.headers["Accept-Ranges"] = "bytes"
        return resp
    if ims:
        try:
            ims_dt = datetime.strptime(ims, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc)
            if int(ims_dt.timestamp()) >= mtime:
                resp = Response(status=304)
                resp.headers["ETag"] = etag
                resp.headers["Last-Modified"] = last_mod
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                resp.headers["Accept-Ranges"] = "bytes"
                return resp
        except Exception:
            pass

    # Range
    range_header = request.headers.get("Range")
    if range_header:
        try:
            _, ranges = range_header.split("=")
            start_str, end_str = ranges.split("-")
            start = int(start_str) if start_str else 0
            end = int(end_str) if end_str else size - 1
        except Exception:
            return abort(416)

        start = max(0, start)
        end = min(end, size - 1)
        if start > end:
            return abort(416)

        resp = Response(_range_stream(full, start, end), status=206, mimetype=mime)
        resp.headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        resp.headers["Content-Length"] = str(end - start + 1)
    else:
        resp = Response(_range_stream(full, 0, size - 1), status=200, mimetype=mime)
        resp.headers["Content-Length"] = str(size)

    # Cache forte p/ URL versionada (?v=mtime)
    resp.headers["ETag"] = etag
    resp.headers["Last-Modified"] = last_mod
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    resp.headers["Accept-Ranges"] = "bytes"
    return resp

# ---------- watcher da pasta ----------
class MediaWatcher(FileSystemEventHandler):
    def on_any_event(self, event):
        if not event.is_directory:
            socketio.emit("playlist", list_media())

def start_watcher():
    observer = Observer()
    observer.schedule(MediaWatcher(), MEDIA_DIR, recursive=False)
    observer.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()

@socketio.on("disconnect")
def on_disconnect(reason):  # debug
    print("Client disconnected:", reason)

if __name__ == "__main__":
    threading.Thread(target=start_watcher, daemon=True).start()
    # Produção: gunicorn --worker-class eventlet -w 1 app:app
    socketio.run(app, host="0.0.0.0", port=5000)
