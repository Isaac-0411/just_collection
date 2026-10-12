"""YouTube helpers: turn a pasted link into a video id and probe embeddability."""

import json
import re
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

YT_ID = re.compile(r"^[a-zA-Z0-9_-]{11}$")
IFRAME_SRC = re.compile(r"<iframe[^>]+src=[\"']([^\"']+)[\"']", re.IGNORECASE)


def parse_embed_snippet(value) -> tuple[str, str] | None:
    """Extracts ``(src, video_id)`` from a YouTube <iframe> embed snippet.

    Only YouTube's own embed hosts are accepted so the stored src can never be
    made to point somewhere else. Returns None for anything else.
    """
    if not value:
        return None
    match = IFRAME_SRC.search(value)
    if not match:
        return None
    src = match.group(1).strip()
    try:
        url = urlparse(src)
    except ValueError:
        return None
    host = url.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host not in {"youtube.com", "youtube-nocookie.com"}:
        return None
    parts = [p for p in url.path.split("/") if p]
    if not parts or parts[0] != "embed" or len(parts) < 2:
        return None
    video_id = parts[1]
    if not YT_ID.match(video_id):
        return None
    return src, video_id


def video_id_from_embed_url(src: str) -> str | None:
    parsed = parse_embed_snippet(f"<iframe src={src!r}></iframe>")
    return parsed[1] if parsed else None


def parse_youtube_id(value) -> str | None:
    """Accepts a YouTube URL (any form) or a bare 11-character video id."""
    if not value:
        return None
    value = str(value).strip()
    if YT_ID.match(value):
        return value
    if "://" not in value:
        value = "https://" + value
    try:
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


def fetch_metadata(video_id: str, timeout: int = 5) -> tuple[bool | None, str | None]:
    """Ask YouTube about a video.

    Returns ``(embeddable, title)``:
      * ``(True, "...")``  — playable in an embed; title included.
      * ``(False, None)``  — the owner disabled embedding (or video is gone).
      * ``(None, None)``   — could not reach YouTube; caller should assume it works.
    """
    url = (
        "https://www.youtube.com/oembed"
        f"?url=https://www.youtube.com/watch?v={video_id}&format=json"
    )
    try:
        req = Request(url, headers={"User-Agent": "fanpage/1.0"})
        with urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
        return True, payload.get("title")
    except HTTPError as err:
        if err.code in (401, 403, 404):
            return False, None
        return None, None
    except Exception:
        return None, None
