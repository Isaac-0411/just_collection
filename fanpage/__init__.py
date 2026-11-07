"""Application factory. Import ``create_app`` and call it to build the Flask app.

Layering, in request order:
  config  →  extensions  →  models  →  blueprints  →  error handlers
"""

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import Config
from .extensions import db, init_limiter


def create_app(config_class=Config) -> Flask:
    app = Flask(
        __name__,
        static_folder=str(config_class.PUBLIC_DIR),
        static_url_path="",
    )
    app.config.from_object(config_class)

    proxy_hops = app.config["TRUSTED_PROXY_HOPS"]
    if proxy_hops < 0:
        raise ValueError("TRUSTED_PROXY_HOPS must be non-negative.")
    if proxy_hops:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxy_hops, x_proto=0)

    db.init_app(app)
    limiter = init_limiter(app)

    # Importing registers the models so create_all knows about them.
    from . import models  # noqa: F401
    from .api.admin import bp as admin_bp
    from .api.folders import bp as folders_bp
    from .api.videos import bp as videos_bp
    from .errors import register_error_handlers
    from .health import bp as health_bp
    from .views import bp as views_bp

    limiter.limit(app.config["RATELIMIT_ADMIN_VERIFY"], methods=["POST"])(admin_bp)

    app.register_blueprint(views_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(admin_bp, url_prefix="/api/admin")
    app.register_blueprint(folders_bp, url_prefix="/api/folders")
    app.register_blueprint(videos_bp, url_prefix="/api/folders/<folder_id>/videos")

    register_error_handlers(app)

    with app.app_context():
        db.create_all()
        models.run_migrations()

    return app
