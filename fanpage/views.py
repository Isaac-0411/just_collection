"""The public site: the HTML shell and cover-image serving."""

from flask import Blueprint, Response, current_app, jsonify, send_from_directory

from .extensions import db
from .models import Image

bp = Blueprint("views", __name__)


@bp.get("/")
def index():
    return send_from_directory(current_app.config["PUBLIC_DIR"], "index.html")


@bp.get("/uploads/<image_id>")
def serve_image(image_id):
    image = db.session.get(Image, image_id)
    if not image:
        return jsonify(error="Not found."), 404

    response = Response(image.data, mimetype=image.content_type)
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    # Neutralise scripts inside uploaded SVGs when opened directly.
    response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
