"""Tasks blueprint — full CRUD with Redis-backed read caching.

Caching strategy:
- A user's task list is cached under `tasks:user:<id>` for CACHE_TTL_SECONDS.
- Any write operation (create/update/delete) invalidates that user's cache.
This is a simple but effective pattern for read-heavy workloads.
"""

import json
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity
from marshmallow import Schema, fields, ValidationError, validate

from ..extensions import db, redis_client
from ..models import Task

tasks_bp = Blueprint("tasks", __name__)

VALID_STATUSES = ["pending", "in_progress", "completed"]
VALID_PRIORITIES = ["low", "medium", "high"]


class TaskCreateSchema(Schema):
    title = fields.Str(required=True, validate=validate.Length(min=1, max=200))
    description = fields.Str(load_default="")
    status = fields.Str(
        load_default="pending", validate=validate.OneOf(VALID_STATUSES)
    )
    priority = fields.Str(
        load_default="medium", validate=validate.OneOf(VALID_PRIORITIES)
    )


class TaskUpdateSchema(Schema):
    title = fields.Str(validate=validate.Length(min=1, max=200))
    description = fields.Str()
    status = fields.Str(validate=validate.OneOf(VALID_STATUSES))
    priority = fields.Str(validate=validate.OneOf(VALID_PRIORITIES))


def _cache_key(user_id) -> str:
    return f"tasks:user:{user_id}"


def _invalidate_cache(user_id) -> None:
    try:
        redis_client.delete(_cache_key(user_id))
    except Exception as exc:
        current_app.logger.warning("cache invalidation failed: %s", exc)


@tasks_bp.route("", methods=["GET"])
@jwt_required()
def list_tasks():
    user_id = get_jwt_identity()
    key = _cache_key(user_id)

    # Try cache first
    try:
        cached = redis_client.get(key)
        if cached:
            return jsonify(tasks=json.loads(cached), cached=True), 200
    except Exception as exc:
        current_app.logger.warning("cache read failed: %s", exc)

    # Cache miss — query the database
    tasks = Task.query.filter_by(user_id=user_id).order_by(Task.created_at.desc()).all()
    payload = [t.to_dict() for t in tasks]

    try:
        redis_client.setex(
            key, current_app.config["CACHE_TTL_SECONDS"], json.dumps(payload)
        )
    except Exception as exc:
        current_app.logger.warning("cache write failed: %s", exc)

    return jsonify(tasks=payload, cached=False), 200


@tasks_bp.route("/<int:task_id>", methods=["GET"])
@jwt_required()
def get_task(task_id):
    user_id = get_jwt_identity()
    task = Task.query.filter_by(id=task_id, user_id=user_id).first()
    if not task:
        return jsonify(error="task not found"), 404
    return jsonify(task=task.to_dict()), 200


@tasks_bp.route("", methods=["POST"])
@jwt_required()
def create_task():
    user_id = get_jwt_identity()
    try:
        data = TaskCreateSchema().load(request.get_json() or {})
    except ValidationError as err:
        return jsonify(errors=err.messages), 400

    task = Task(user_id=int(user_id), **data)
    db.session.add(task)
    db.session.commit()

    _invalidate_cache(user_id)
    return jsonify(task=task.to_dict()), 201


@tasks_bp.route("/<int:task_id>", methods=["PATCH"])
@jwt_required()
def update_task(task_id):
    user_id = get_jwt_identity()
    task = Task.query.filter_by(id=task_id, user_id=user_id).first()
    if not task:
        return jsonify(error="task not found"), 404

    try:
        data = TaskUpdateSchema().load(request.get_json() or {})
    except ValidationError as err:
        return jsonify(errors=err.messages), 400

    for field, value in data.items():
        setattr(task, field, value)
    db.session.commit()

    _invalidate_cache(user_id)
    return jsonify(task=task.to_dict()), 200


@tasks_bp.route("/<int:task_id>", methods=["DELETE"])
@jwt_required()
def delete_task(task_id):
    user_id = get_jwt_identity()
    task = Task.query.filter_by(id=task_id, user_id=user_id).first()
    if not task:
        return jsonify(error="task not found"), 404

    db.session.delete(task)
    db.session.commit()

    _invalidate_cache(user_id)
    return "", 204


@tasks_bp.route("/stats", methods=["GET"])
@jwt_required()
def task_stats():
    """Aggregate counts grouped by status — useful for dashboards."""
    user_id = get_jwt_identity()
    rows = (
        db.session.query(Task.status, db.func.count(Task.id))
        .filter_by(user_id=user_id)
        .group_by(Task.status)
        .all()
    )
    stats = {status: 0 for status in VALID_STATUSES}
    for status, count in rows:
        stats[status] = count
    stats["total"] = sum(stats.values())
    return jsonify(stats=stats), 200
