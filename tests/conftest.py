import os
import tempfile

import pytest
from fastapi.testclient import TestClient

from app import database


@pytest.fixture()
def client(tmp_path, monkeypatch):
    database.DB_PATH = tmp_path / "test.db"
    from app.main import app

    database.init_db()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def auth_headers(client):
    client.post(
        "/register",
        json={"name": "Ada", "identifier": "ada", "password": "secret123"},
    )
    response = client.post(
        "/login",
        json={"identifier": "ada", "password": "secret123"},
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
