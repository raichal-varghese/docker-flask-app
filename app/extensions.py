"""Flask extensions are instantiated here to avoid circular imports.

Each extension is bound to the Flask app inside the application factory
(see app/__init__.py).
"""

from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
import redis

db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()
redis_client = redis.Redis()  # reconfigured during app creation
