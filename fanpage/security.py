"""Admin authentication. The password is a secret shared like an API key."""

import functools
import hmac

from flask import current_app, jsonify, request


def safe_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(str(a).encode(), str(b).encode())


def require_admin(fn):
    """Rejects the request unless the x-admin-key header matches the secret."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        provided = request.headers.get("x-admin-key", "")
        password = current_app.config["ADMIN_PASSWORD"]
        if not password or not safe_equal(provided, password):
            return jsonify(error="Invalid admin password."), 401
        return fn(*args, **kwargs)

    return wrapper
