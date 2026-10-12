"""Folder (album) endpoints."""

from flask import Blueprint, jsonify, request

from ..extensions import db
from ..images import resolve_from_request
from ..models import Folder, Image
from ..security import require_admin

bp = Blueprint("folders", __name__)


@bp.get("")
def list_folders():
    folders = Folder.query.order_by(Folder.created_at).all()
    return jsonify(folders=[folder.to_public() for folder in folders])


@bp.post("")
@require_admin
def create_folder():
    name = (request.form.get("name") or "").strip()
    if not name:
        return jsonify(error="Folder name is required."), 400

    try:
        image = resolve_from_request()
    except ValueError as err:
        return jsonify(error=str(err)), 400

    folder = Folder(
        name=name,
        description=(request.form.get("description") or "").strip(),
        color=request.form.get("color") or None,
        image_id=image.id if image else None,
    )
    db.session.add(folder)
    db.session.commit()
    return jsonify(folder=folder.to_public()), 201


@bp.patch("/<folder_id>")
@require_admin
def update_folder(folder_id):
    folder = db.session.get(Folder, folder_id)
    if not folder:
        return jsonify(error="Folder not found."), 404

    if (request.form.get("name") or "").strip():
        folder.name = request.form["name"].strip()
    if "description" in request.form:
        folder.description = (request.form.get("description") or "").strip()
    if "color" in request.form:
        folder.color = request.form.get("color") or None

    try:
        new_image = resolve_from_request()
    except ValueError as err:
        return jsonify(error=str(err)), 400
    if new_image:
        old_image_id, folder.image_id = folder.image_id, new_image.id
        if old_image_id:
            old = db.session.get(Image, old_image_id)
            if old:
                db.session.delete(old)

    db.session.commit()
    return jsonify(folder=folder.to_public())


@bp.delete("/<folder_id>")
@require_admin
def delete_folder(folder_id):
    folder = db.session.get(Folder, folder_id)
    if not folder:
        return jsonify(error="Folder not found."), 404

    image_id = folder.image_id
    db.session.delete(folder)  # videos cascade
    if image_id:
        image = db.session.get(Image, image_id)
        if image:
            db.session.delete(image)
    db.session.commit()
    return jsonify(ok=True)