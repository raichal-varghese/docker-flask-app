"""Application factory.

Using a factory pattern means we can build separate Flask app instances for
production, testing, and CLI usage without touching module-level globals.
"""

import os
import logging
from flask import Flask, jsonify

from .config import config_by_name
from .extensions import db, migrate, jwt, redis_client


def create_app(config_name: str | None = None) -> Flask:
    config_name = config_name or os.getenv("FLASK_ENV", "development")
    app = Flask(__name__)
    app.config.from_object(config_by_name[config_name])

    _configure_logging(app)
    _init_extensions(app)
    _register_blueprints(app)
    _register_error_handlers(app)
    _register_health_routes(app)

    return app


def _configure_logging(app: Flask) -> None:
    level = logging.DEBUG if app.config.get("DEBUG") else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def _init_extensions(app: Flask) -> None:
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)

    # Reconfigure the redis client with values from config
    redis_client.connection_pool.disconnect()
    redis_client.__init__(
        host=app.config["REDIS_HOST"],
        port=app.config["REDIS_PORT"],
        decode_responses=True,
    )


def _register_blueprints(app: Flask) -> None:
    from .routes.auth import auth_bp
    from .routes.tasks import tasks_bp

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(tasks_bp, url_prefix="/api/tasks")


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(400)
    def bad_request(err):
        return jsonify(error="bad request", message=str(err)), 400

    @app.errorhandler(404)
    def not_found(err):
        return jsonify(error="not found"), 404

    @app.errorhandler(500)
    def server_error(err):
        app.logger.exception("internal server error")
        return jsonify(error="internal server error"), 500


def _register_health_routes(app: Flask) -> None:
    @app.route("/health")
    def health():
        """Liveness probe — confirms the process is running."""
        return jsonify(status="ok"), 200

    @app.route("/health/ready")
    def ready():
        """Readiness probe — confirms DB and Redis are reachable."""
        checks = {"database": False, "redis": False}
        try:
            db.session.execute(db.text("SELECT 1"))
            checks["database"] = True
        except Exception as exc:
            app.logger.warning("DB readiness check failed: %s", exc)
        try:
            redis_client.ping()
            checks["redis"] = True
        except Exception as exc:
            app.logger.warning("Redis readiness check failed: %s", exc)

        status_code = 200 if all(checks.values()) else 503
        return jsonify(checks=checks), status_code
