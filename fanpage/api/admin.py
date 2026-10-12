"""Admin endpoints."""

from flask import Blueprint, jsonify

from ..security import require_admin

bp = Blueprint("admin", __name__)


@bp.post("/verify")
@require_admin
def verify():
    return jsonify(ok=True)