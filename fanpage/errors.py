"""JSON error handlers so the API always answers with JSON, never HTML."""

from flask import jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge


def register_error_handlers(app):
    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_err):
        return jsonify(error="Image is too large."), 400

    @app.errorhandler(404)
    def not_found(err):
        if request.path.startswith("/api"):
            return jsonify(error="Not found."), 404
        return err

    @app.errorhandler(Exception)
    def on_error(err):
        if isinstance(err, ValueError):
            return jsonify(error=str(err)), 400
        app.logger.exception(err)
        return jsonify(error="Something went wrong."), 500
