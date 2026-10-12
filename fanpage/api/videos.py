"""Video endpoints. Users paste a plain YouTube link; we parse it and probe
whether the video allows embedding so the page can fall back gracefully."""

from flask import Blueprint, jsonify, request

from ..extensions import db
from ..models import Folder, Video
from ..security import require_admin
from ..youtube import fetch_metadata, parse_youtube_id

bp = Blueprint("videos", __name__)


def _folder_or_404(folder_id):
    folder = db.session.get(Folder, folder_id)
    if not folder:
        return None
    return folder


@bp.post("")
@require_admin
def add_video(folder_id):
    folder = _folder_or_404(folder_id)
    if not folder:
        return jsonify(error="Folder not found."), 404

    body = request.get_json(silent=True) or {}
    youtube_id = parse_youtube_id(body.get("url"))
    if not youtube_id:
        return jsonify(error="That does not look like a YouTube link."), 400

    embeddable, fetched_title = fetch_metadata(youtube_id)
    title = (body.get("title") or "").strip()

    video = Video(
        folder_id=folder.id,
        title=title or fetched_title or "",
        youtube_id=youtube_id,
        embeddable=True if embeddable is None else embeddable,
    )
    db.session.add(video)
    db.session.commit()
    return jsonify(video=video.to_public()), 201


@bp.patch("/<video_id>")
@require_admin
def update_video(folder_id, video_id):
    body = request.get_json(silent=True) or {}
    video = db.session.get(Video, video_id)
    if not video or video.folder_id != folder_id:
        return jsonify(error="Video not found."), 404

    if isinstance(body.get("title"), str):
        video.title = body["title"].strip()
    if body.get("url") and str(body["url"]).strip():
        youtube_id = parse_youtube_id(body["url"])
        if not youtube_id:
            return jsonify(error="Invalid YouTube link."), 400
        video.youtube_id = youtube_id

    # Always re-probe so a video that became (un)available updates on save.
    embeddable, fetched_title = fetch_metadata(video.youtube_id)
    video.embeddable = True if embeddable is None else embeddable
    if not video.title:
        video.title = fetched_title or ""
    db.session.commit()
    return jsonify(video=video.to_public())


@bp.delete("/<video_id>")
@require_admin
def delete_video(folder_id, video_id):
    video = db.session.get(Video, video_id)
    if not video or video.folder_id != folder_id:
        return jsonify(error="Video not found."), 404
    db.session.delete(video)
    db.session.commit()
    return jsonify(ok=True)