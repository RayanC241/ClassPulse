from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_me_requires_token():
    assert client.get("/me").status_code == 401


def test_teacher_ping_requires_token():
    assert client.get("/teacher/ping").status_code == 401