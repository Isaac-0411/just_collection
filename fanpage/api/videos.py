"""Video endpoints. Users paste a plain YouTube link; we parse it and probe
whether the video allows embedding so the page can fall back gracefully."""

from flask import Blueprint, jsonify, request
from sqlalchemy import func

from ..extensions import db
from ..models import Folder, Video
from ..security import require_admin
from ..youtube import fetch_metadata, parse_embed_snippet, parse_youtube_id

bp = Blueprint("videos", __name__)


def _folder_or_404(folder_id):
    folder = db.session.get(Folder, folder_id)
    if not folder:
        return None
    return folder


def _next_position(folder_id: str) -> int:
    current_max = (
        db.session.query(func.max(Video.position))
        .filter(Video.folder_id == folder_id)
        .scalar()
    )
    return (current_max or 0) + 1


@bp.post("")
@require_admin
def add_video(folder_id):
    folder = _folder_or_404(folder_id)
    if not folder:
        return jsonify(error="Folder not found."), 404

    body = request.get_json(silent=True) or {}
    iframe = (body.get("iframe") or "").strip()
    embed = parse_embed_snippet(iframe) if iframe else None

    if embed:
        # The user pasted YouTube's own iframe — honour it exactly.
        youtube_id, embed_url = embed[1], embed[0]
        embeddable = True
        _, fetched_title = fetch_metadata(youtube_id)
    else:
        if iframe:
            return jsonify(error="That does not look like a YouTube embed."), 400
        youtube_id = parse_youtube_id(body.get("url"))
        if not youtube_id:
            return jsonify(error="That does not look like a YouTube link."), 400
        embed_url = None
        embeddable, fetched_title = fetch_metadata(youtube_id)

    title = (body.get("title") or "").strip() or fetched_title or ""
    video = Video(
        folder_id=folder.id,
        title=title,
        youtube_id=youtube_id,
        embed_url=embed_url,
        embeddable=embeddable,
        position=_next_position(folder.id),
    )
    db.session.add(video)
    db.session.commit()
    return jsonify(video=video.to_public()), 201


@bp.patch("/order")
@require_admin
def reorder_videos(folder_id):
    """Saves a new left-to-right/top-to-bottom order for a folder's videos."""
    folder = _folder_or_404(folder_id)
    if not folder:
        return jsonify(error="Folder not found."), 404

    body = request.get_json(silent=True) or {}
    video_ids = body.get("videoIds")
    if not isinstance(video_ids, list) or not all(
        isinstance(video_id, str) for video_id in video_ids
    ):
        return jsonify(error="videoIds must be a list of video ids."), 400

    videos = Video.query.filter_by(folder_id=folder.id).all()
    by_id = {video.id: video for video in videos}
    if len(video_ids) != len(by_id) or set(video_ids) != set(by_id):
        return jsonify(
            error="The new order must list every video in this album exactly once."
        ), 400

    for position, video_id in enumerate(video_ids):
        by_id[video_id].position = position
    db.session.commit()

    ordered = sorted(videos, key=lambda video: video.position)
    return jsonify(videos=[video.to_public() for video in ordered])


@bp.patch("/<video_id>")
@require_admin
def update_video(folder_id, video_id):
    body = request.get_json(silent=True) or {}
    video = db.session.get(Video, video_id)
    if not video or video.folder_id != folder_id:
        return jsonify(error="Video not found."), 404

    if isinstance(body.get("title"), str):
        video.title = body["title"].strip()

    iframe = (body.get("iframe") or "").strip()
    if iframe:
        embed = parse_embed_snippet(iframe)
        if not embed:
            return jsonify(error="That does not look like a YouTube embed."), 400
        video.youtube_id, video.embed_url = embed[1], embed[0]
        video.embeddable = True
    else:
        url = (body.get("url") or "").strip()
        if url:
            youtube_id = parse_youtube_id(url)
            if not youtube_id:
                return jsonify(error="Invalid YouTube link."), 400
            if video.youtube_id != youtube_id or video.embed_url:
                video.embed_url = None
                video.youtube_id = youtube_id
                embeddable, fetched = fetch_metadata(youtube_id)
                video.embeddable = True if embeddable is None else embeddable
                if not video.title:
                    video.title = fetched or ""

    if not video.title:
        _, fetched = fetch_metadata(video.youtube_id)
        if fetched:
            video.title = fetched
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