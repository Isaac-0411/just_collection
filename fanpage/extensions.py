"""Flask extensions (initialised in the app factory)."""

from flask import request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def exempt_public_requests():
    """Keep monitoring, the HTML shell, and public assets outside API quotas."""
    return request.blueprint not in {"admin", "folders", "videos"}


def init_limiter(app):
    # Limiter keeps configuration and storage on itself, so each app needs its own.
    limiter = Limiter(key_func=get_remote_address)
    limiter.request_filter(exempt_public_requests)
    limiter.init_app(app)
    return limiter
