"""WSGI entry point.

Gunicorn loads this file in production: `gunicorn wsgi:app`.
For local development we also auto-create tables on startup so the API
works on a fresh database without needing to run migrations first.
"""

import os
from app import create_app
from app.extensions import db

app = create_app(os.getenv("FLASK_ENV", "production"))

with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=app.config.get("DEBUG", False))
