import uuid

from app.ai import AIError
from app.routers.analytics import InsightResult


def stub_ai(monkeypatch, result=None, error=None):
    prompts = []

    def fake(prompt, model_cls, **kwargs):
        prompts.append(prompt)
        if error is not None:
            raise error
        return result

    monkeypatch.setattr("app.routers.analytics.generate_json", fake)
    return prompts


def with_answer(db, s, score):
    db.add("answers", attempt_id=str(uuid.uuid4()), question_id=s.questions[0]["id"], score=score)


def test_insight_uses_real_mastery_numbers(client, db, login, seed, monkeypatch):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    with_answer(db, s, 0.4)
    prompts = stub_ai(
        monkeypatch,
        InsightResult(summary="Keys are weak", weak_concepts=["Keys"], recommended_action="Re-teach keys"),
    )
    res = client.post(f"/courses/{s.course['id']}/mastery/insight")
    assert res.status_code == 200
    assert res.json() == {
        "summary": "Keys are weak",
        "weak_concepts": ["Keys"],
        "recommended_action": "Re-teach keys",
    }
    assert "Keys: 40.0%" in prompts[0]


def test_insight_needs_graded_attempts(client, login, seed, monkeypatch):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    prompts = stub_ai(monkeypatch, InsightResult(summary="s", weak_concepts=[], recommended_action="a"))
    res = client.post(f"/courses/{s.course['id']}/mastery/insight")
    assert res.status_code == 422
    assert prompts == []


def test_ai_failure_becomes_a_502(client, db, login, seed, monkeypatch):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    with_answer(db, s, 1.0)
    stub_ai(monkeypatch, error=AIError("The AI service failed after 3 attempts"))
    res = client.post(f"/courses/{s.course['id']}/mastery/insight")
    assert res.status_code == 502
    assert "failed" in res.json()["detail"]


def test_insight_is_teacher_only_and_owner_only(client, db, login, seed, monkeypatch):
    s = seed()
    with_answer(db, s, 1.0)
    stub_ai(monkeypatch, InsightResult(summary="s", weak_concepts=[], recommended_action="a"))
    login("teacher")
    assert client.post(f"/courses/{s.course['id']}/mastery/insight").status_code == 404
    login("student")
    assert client.post(f"/courses/{s.course['id']}/mastery/insight").status_code == 403
