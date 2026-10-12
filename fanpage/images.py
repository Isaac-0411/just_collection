"""Cover-image intake: from an uploaded file or a remote URL, stored in the DB."""

from urllib.parse import urlparse
from urllib.request import Request, urlopen

from flask import current_app, request

from .extensions import db
from .models import Image

ALLOWED_IMAGE_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/gif",
    "image/avif",
    "image/svg+xml",
}


def _max_bytes() -> int:
    return current_app.config["MAX_IMAGE_BYTES"]


def _from_upload() -> tuple[str, bytes] | None:
    file = request.files.get("image")
    if not file or not file.filename:
        return None
    content_type = (file.mimetype or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise ValueError("Unsupported image type.")
    data = file.read(_max_bytes() + 1)
    if len(data) > _max_bytes():
        raise ValueError("Image is too large.")
    return content_type, data


def _from_url(url: str) -> tuple[str, bytes]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Invalid image URL.")
    try:
        req = Request(url, headers={"User-Agent": "fanpage/1.0"})
        with urlopen(req, timeout=10) as resp:
            content_type = (resp.headers.get_content_type() or "").lower()
            if not content_type.startswith("image/"):
                raise ValueError("URL is not an image.")
            data = resp.read(_max_bytes() + 1)
    except ValueError:
        raise
    except Exception:
        raise ValueError("Could not download image.")
    if len(data) > _max_bytes():
        raise ValueError("Image is too large.")
    return content_type, data


def store(content_type: str, data: bytes) -> Image:
    image = Image(content_type=content_type, data=data)
    db.session.add(image)
    db.session.flush()  # assign an id without committing the whole request
    return image


def resolve_from_request() -> Image | None:
    """Returns a new (unsaved-commit) Image from the current request, if any."""
    upload = _from_upload()
    if upload:
        return store(*upload)
    url = (request.form.get("imageUrl") or "").strip()
    if url:
        return store(*_from_url(url))
    return None
