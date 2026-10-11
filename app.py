"""Fanpage backend — collects YouTube videos into artist/band folders.

Storage is a SQL database (SQLite by default, Postgres in production) so the
data survives redeploys on hosts with an ephemeral filesystem. Cover images are
stored as bytes in the database too, and served from /uploads/<id>.

The admin password is treated like an API key / secret: it lives in the
environment and is never sent to the browser.
"""

import functools
import hmac
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import sqlalchemy as sa
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, request, send_from_directory
from sqlalchemy import (
    Column,
    ForeignKey,
    LargeBinary,
    MetaData,
    Table,
    Text,
    create_engine,
    delete,
    event,
    insert,
    select,
    update,
)
from werkzeug.exceptions import RequestEntityTooLarge

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
DATA_DIR = BASE_DIR / "data"

PORT = int(os.environ.get("PORT", "3000"))
HOST = os.environ.get("HOST", "127.0.0.1")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "default")
MAX_IMAGE_BYTES = 8 * 1024 * 1024

app = Flask(__name__, static_folder=str(PUBLIC_DIR), static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = MAX_IMAGE_BYTES

# ------------------------------- database --------------------------------- #


def _database_url() -> str:
    raw = (os.environ.get("DATABASE_URL") or "").strip()
    if not raw:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return "sqlite:///" + str(DATA_DIR / "fanpage.db")
    # Managed hosts (Render, Heroku, Neon…) hand out postgres:// URLs; point
    # them at the psycopg 3 driver that SQLAlchemy expects.
    if raw.startswith("postgres://"):
        raw = "postgresql+psycopg://" + raw[len("postgres://"):]
    elif raw.startswith("postgresql://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql://"):]
    return raw


DATABASE_URL = _database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    future=True,
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
)


if IS_SQLITE:

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


metadata = MetaData()

folders = Table(
    "folders",
    metadata,
    Column("id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("description", Text, default=""),
    Column("color", Text),
    Column("image_id", Text),
    Column("created_at", Text),
)

images = Table(
    "images",
    metadata,
    Column("id", Text, primary_key=True),
    Column("content_type", Text, nullable=False),
    Column("data", LargeBinary, nullable=False),
)

videos = Table(
    "videos",
    metadata,
    Column("id", Text, primary_key=True),
    Column("folder_id", Text, ForeignKey("folders.id", ondelete="CASCADE"), nullable=False),
    Column("title", Text, default=""),
    Column("youtube_id", Text, nullable=False),
    Column("added_at", Text),
)

metadata.create_all(engine)

# -------------------------------- helpers --------------------------------- #


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def safe_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(str(a).encode(), str(b).encode())


def require_admin(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        provided = request.headers.get("x-admin-key", "")
        if not ADMIN_PASSWORD or not safe_equal(provided, ADMIN_PASSWORD):
            return jsonify(error="Invalid admin password."), 401
        return fn(*args, **kwargs)

    return wrapper


YT_ID = re.compile(r"^[a-zA-Z0-9_-]{11}$")


def parse_youtube_id(value) -> str | None:
    """Accepts a YouTube URL or a bare 11-char video id."""
    if not value:
        return None
    value = str(value).strip()
    if YT_ID.match(value):
        return value
    if "://" not in value:
        value = "https://" + value
    try:
        from urllib.parse import parse_qs, urlparse

        url = urlparse(value)
    except ValueError:
        return None

    host = url.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host == "youtu.be":
        parts = url.path.split("/")
        vid = parts[1] if len(parts) > 1 else ""
        return vid if YT_ID.match(vid) else None
    if host in {"youtube.com", "m.youtube.com", "music.youtube.com"}:
        qs = parse_qs(url.query)
        if qs.get("v") and YT_ID.match(qs["v"][0]):
            return qs["v"][0]
        parts = [p for p in url.path.split("/") if p]
        if parts and parts[0] in {"embed", "shorts", "live", "v"} and len(parts) > 1:
            return parts[1] if YT_ID.match(parts[1]) else None
    return None


def public_video(row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"] or "",
        "youtubeId": row["youtube_id"],
        "addedAt": row["added_at"],
    }


def public_folder(row, video_rows) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"] or "",
        "image": f"/uploads/{row['image_id']}" if row["image_id"] else None,
        "color": row["color"],
        "createdAt": row["created_at"],
        "videos": [public_video(v) for v in video_rows],
    }


def fetch_folder(conn, folder_id):
    return conn.execute(select(folders).where(folders.c.id == folder_id)).mappings().first()


def fetch_videos(conn, folder_id):
    return (
        conn.execute(
            select(videos).where(videos.c.folder_id == folder_id).order_by(videos.c.added_at)
        )
        .mappings()
        .all()
    )


# ----------------------------- image handling ----------------------------- #

ALLOWED_IMAGE_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/gif",
    "image/avif",
    "image/svg+xml",
}


def store_image(conn, content_type: str, data: bytes) -> str:
    image_id = str(uuid.uuid4())
    conn.execute(insert(images).values(id=image_id, content_type=content_type, data=data))
    return image_id


def _bytes_from_upload() -> tuple[str, bytes] | None:
    file = request.files.get("image")
    if not file or not file.filename:
        return None
    ctype = (file.mimetype or "").lower()
    if ctype not in ALLOWED_IMAGE_TYPES:
        raise ValueError("Unsupported image type.")
    data = file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image is too large.")
    return ctype, data


def _bytes_from_url(url: str) -> tuple[str, bytes]:
    from urllib.parse import urlparse
    from urllib.request import Request, urlopen

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Invalid image URL.")
    try:
        req = Request(url, headers={"User-Agent": "fanpage/1.0"})
        with urlopen(req, timeout=10) as resp:
            ctype = (resp.headers.get_content_type() or "").lower()
            if not ctype.startswith("image/"):
                raise ValueError("URL is not an image.")
            data = resp.read(MAX_IMAGE_BYTES + 1)
    except ValueError:
        raise
    except Exception:
        raise ValueError("Could not download image.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image is too large.")
    return ctype, data


def resolve_image(conn) -> str | None:
    """Stores and returns a new image id from an uploaded file or image URL."""
    upload = _bytes_from_upload()
    if upload:
        return store_image(conn, *upload)
    url = (request.form.get("imageUrl") or "").strip()
    if url:
        return store_image(conn, *_bytes_from_url(url))
    return None


# --------------------------------- routes --------------------------------- #


@app.get("/")
def index():
    return send_from_directory(PUBLIC_DIR, "index.html")


@app.get("/uploads/<image_id>")
def serve_image(image_id):
    with engine.connect() as conn:
        row = conn.execute(
            select(images.c.content_type, images.c.data).where(images.c.id == image_id)
        ).first()
    if not row:
        return jsonify(error="Not found."), 404
    resp = Response(row.data, mimetype=row.content_type)
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    # Neutralise scripts inside uploaded SVGs when viewed directly.
    resp.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.post("/api/admin/verify")
@require_admin
def admin_verify():
    return jsonify(ok=True)


@app.get("/api/folders")
def list_folders():
    with engine.connect() as conn:
        frows = conn.execute(select(folders).order_by(folders.c.created_at)).mappings().all()
        vrows = conn.execute(select(videos)).mappings().all()
    grouped: dict[str, list] = {}
    for v in vrows:
        grouped.setdefault(v["folder_id"], []).append(v)
    return jsonify(folders=[public_folder(f, grouped.get(f["id"], [])) for f in frows])


@app.post("/api/folders")
@require_admin
def create_folder():
    name = (request.form.get("name") or "").strip()
    if not name:
        return jsonify(error="Folder name is required."), 400
    try:
        with engine.begin() as conn:
            image_id = resolve_image(conn)
            folder_id = str(uuid.uuid4())
            conn.execute(
                insert(folders).values(
                    id=folder_id,
                    name=name,
                    description=(request.form.get("description") or "").strip(),
                    color=request.form.get("color") or None,
                    image_id=image_id,
                    created_at=now_iso(),
                )
            )
            row = fetch_folder(conn, folder_id)
    except ValueError as err:
        return jsonify(error=str(err)), 400
    return jsonify(folder=public_folder(row, [])), 201


@app.patch("/api/folders/<folder_id>")
@require_admin
def update_folder(folder_id):
    try:
        with engine.begin() as conn:
            row = fetch_folder(conn, folder_id)
            if not row:
                return jsonify(error="Folder not found."), 404

            changes = {}
            if (request.form.get("name") or "").strip():
                changes["name"] = request.form["name"].strip()
            if "description" in request.form:
                changes["description"] = (request.form.get("description") or "").strip()
            if "color" in request.form:
                changes["color"] = request.form.get("color") or None

            new_image = resolve_image(conn)
            if new_image:
                changes["image_id"] = new_image

            if changes:
                conn.execute(update(folders).where(folders.c.id == folder_id).values(**changes))

            if new_image and row["image_id"] and row["image_id"] != new_image:
                conn.execute(delete(images).where(images.c.id == row["image_id"]))

            row = fetch_folder(conn, folder_id)
            vrows = fetch_videos(conn, folder_id)
    except ValueError as err:
        return jsonify(error=str(err)), 400
    return jsonify(folder=public_folder(row, vrows))


@app.delete("/api/folders/<folder_id>")
@require_admin
def delete_folder(folder_id):
    with engine.begin() as conn:
        row = fetch_folder(conn, folder_id)
        if not row:
            return jsonify(error="Folder not found."), 404
        conn.execute(delete(videos).where(videos.c.folder_id == folder_id))
        if row["image_id"]:
            conn.execute(delete(images).where(images.c.id == row["image_id"]))
        conn.execute(delete(folders).where(folders.c.id == folder_id))
    return jsonify(ok=True)


@app.post("/api/folders/<folder_id>/videos")
@require_admin
def add_video(folder_id):
    body = request.get_json(silent=True) or {}
    youtube_id = parse_youtube_id(body.get("url"))
    if not youtube_id:
        return jsonify(error="That does not look like a YouTube link."), 400
    with engine.begin() as conn:
        if not fetch_folder(conn, folder_id):
            return jsonify(error="Folder not found."), 404
        video = {
            "id": str(uuid.uuid4()),
            "folder_id": folder_id,
            "title": (body.get("title") or "").strip(),
            "youtube_id": youtube_id,
            "added_at": now_iso(),
        }
        conn.execute(insert(videos).values(**video))
    return jsonify(video=public_video(video)), 201


@app.patch("/api/folders/<folder_id>/videos/<video_id>")
@require_admin
def update_video(folder_id, video_id):
    body = request.get_json(silent=True) or {}
    with engine.begin() as conn:
        row = conn.execute(
            select(videos).where(videos.c.id == video_id, videos.c.folder_id == folder_id)
        ).mappings().first()
        if not row:
            return jsonify(error="Video not found."), 404
        changes = {}
        if isinstance(body.get("title"), str):
            changes["title"] = body["title"].strip()
        if body.get("url") and str(body["url"]).strip():
            youtube_id = parse_youtube_id(body["url"])
            if not youtube_id:
                return jsonify(error="Invalid YouTube link."), 400
            changes["youtube_id"] = youtube_id
        if changes:
            conn.execute(update(videos).where(videos.c.id == video_id).values(**changes))
        row = conn.execute(select(videos).where(videos.c.id == video_id)).mappings().first()
    return jsonify(video=public_video(row))


@app.delete("/api/folders/<folder_id>/videos/<video_id>")
@require_admin
def delete_video(folder_id, video_id):
    with engine.begin() as conn:
        result = conn.execute(
            delete(videos).where(videos.c.id == video_id, videos.c.folder_id == folder_id)
        )
        if result.rowcount == 0:
            return jsonify(error="Video not found."), 404
    return jsonify(ok=True)


# ------------------------------- error handlers --------------------------- #


@app.errorhandler(RequestEntityTooLarge)
def too_large(_err):
    return jsonify(error="Image is too large."), 400


@app.errorhandler(404)
def not_found(err):
    if request.path.startswith("/api"):
        return jsonify(error="Not found."), 404
    return err


@app.errorhandler(Exception)
def on_error(err):
    if isinstance(err, ValueError):
        return jsonify(error=str(err)), 400
    app.logger.exception(err)
    return jsonify(error="Something went wrong."), 500


if __name__ == "__main__":
    print(f"fanpage running at http://{HOST}:{PORT}  (db: {DATABASE_URL.split('://')[0]})")
    if not os.environ.get("ADMIN_PASSWORD"):
        print("Admin password is using the default ('default'). Set ADMIN_PASSWORD in .env to change it.")
    app.run(host=HOST, port=PORT, debug=False, threaded=True)
