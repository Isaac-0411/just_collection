"""Health probe for the application and its database connection."""

import sqlalchemy as sa
from flask import Blueprint, current_app, jsonify
from sqlalchemy.exc import SQLAlchemyError

from .extensions import db

bp = Blueprint("health", __name__)


@bp.get("/health")
def health():
    try:
        db.session.execute(sa.text("SELECT 1"))
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Health check database probe failed.")
        response = jsonify(status="error")
        response.status_code = 503
    else:
        response = jsonify(status="ok")

    response.headers["Cache-Control"] = "no-store"
    return response
