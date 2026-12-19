import uuid


def flagged_setup(db, seed, teacher):
    s = seed(teacher_id=teacher.id, questions=[{"kind": "mcq"}, {"kind": "short"}])
    student_id = str(uuid.uuid4())
    db.add("profiles", id=student_id, full_name="Ayesha Rahman", role="student")
    attempt = db.add("attempts", quiz_id=s.quiz["id"], student_id=student_id, score=100.0)
    mcq, short = s.questions
    db.add("answers", attempt_id=attempt["id"], question_id=mcq["id"], response="1", score=1.0, needs_review=False)
    flagged = db.add(
        "answers", attempt_id=attempt["id"], question_id=short["id"], response="vague answer",
        score=1.0, ai_feedback="Unsure.", confidence=0.4, needs_review=True,
    )
    return s, attempt, flagged


def test_queue_lists_only_flagged_answers(client, db, login, seed):
    teacher = login("teacher")
    s, _, flagged = flagged_setup(db, seed, teacher)
    res = client.get(f"/courses/{s.course['id']}/review")
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 1
    item = items[0]
    assert item["answer_id"] == flagged["id"]
    assert item["student_name"] == "Ayesha Rahman"
    assert item["quiz_title"] == "Quiz"
    assert item["prompt"] == "Q2?"
    assert item["max_score"] == 2.0
    assert item["confidence"] == 0.4


def test_review_updates_answer_and_attempt_score(client, db, login, seed):
    teacher = login("teacher")
    s, attempt, flagged = flagged_setup(db, seed, teacher)
    res = client.post(f"/answers/{flagged['id']}/review", json={"score": 0.5, "feedback": "Missed the key term."})
    assert res.status_code == 200
    saved = [a for a in db.rows("answers") if a["id"] == flagged["id"]][0]
    assert saved["score"] == 0.5
    assert saved["needs_review"] is False
    assert saved["confidence"] == 1.0
    assert "Teacher: Missed the key term." in saved["ai_feedback"]
    assert db.rows("attempts")[0]["score"] == 66.7
    assert client.get(f"/courses/{s.course['id']}/review").json() == []


def test_score_must_be_between_zero_and_one(client, db, login, seed):
    teacher = login("teacher")
    _, _, flagged = flagged_setup(db, seed, teacher)
    assert client.post(f"/answers/{flagged['id']}/review", json={"score": 1.5}).status_code == 422
    assert client.post(f"/answers/{flagged['id']}/review", json={"score": -0.1}).status_code == 422


def test_other_teachers_cannot_review(client, db, login, seed):
    owner = login("teacher")
    s, _, flagged = flagged_setup(db, seed, owner)
    login("teacher")
    assert client.get(f"/courses/{s.course['id']}/review").status_code == 404
    assert client.post(f"/answers/{flagged['id']}/review", json={"score": 1}).status_code == 404


def test_students_cannot_use_the_review_queue(client, db, login, seed):
    owner = login("teacher")
    s, _, flagged = flagged_setup(db, seed, owner)
    login("student")
    assert client.get(f"/courses/{s.course['id']}/review").status_code == 403
    assert client.post(f"/answers/{flagged['id']}/review", json={"score": 1}).status_code == 403


def test_unknown_answer_is_404(client, login):
    login("teacher")
    assert client.post(f"/answers/{uuid.uuid4()}/review", json={"score": 1}).status_code == 404
