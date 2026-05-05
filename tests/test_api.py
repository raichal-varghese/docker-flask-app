"""Smoke tests for the API.

Run with: pytest -q
These use the in-memory SQLite config so they don't need Postgres or Redis.
"""

import pytest
from app import create_app
from app.extensions import db


@pytest.fixture
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_register_and_login(client):
    res = client.post(
        "/api/auth/register",
        json={"username": "alice", "email": "a@b.com", "password": "supersecret"},
    )
    assert res.status_code == 201

    res = client.post(
        "/api/auth/login",
        json={"username": "alice", "password": "supersecret"},
    )
    assert res.status_code == 200
    assert "access_token" in res.get_json()


def test_create_and_list_task(client):
    client.post(
        "/api/auth/register",
        json={"username": "bob", "email": "b@b.com", "password": "supersecret"},
    )
    login = client.post(
        "/api/auth/login",
        json={"username": "bob", "password": "supersecret"},
    )
    token = login.get_json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    res = client.post(
        "/api/tasks",
        json={"title": "ship it", "priority": "high"},
        headers=headers,
    )
    assert res.status_code == 201

    res = client.get("/api/tasks", headers=headers)
    assert res.status_code == 200
    body = res.get_json()
    assert len(body["tasks"]) == 1
    assert body["tasks"][0]["title"] == "ship it"
