import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas import CourseCreate, JoinRequest

client = TestClient(app)


def test_course_endpoints_need_login():
    assert client.get("/courses").status_code == 401
    assert client.post("/courses", json={"code": "CSE327", "title": "SE"}).status_code == 401
    assert client.post("/courses/join", json={"join_code": "abc123"}).status_code == 401


def test_course_title_cannot_be_empty():
    with pytest.raises(ValidationError):
        CourseCreate(code="CSE327", title="   ")


def test_join_code_too_short():
    with pytest.raises(ValidationError):
        JoinRequest(join_code="ab")