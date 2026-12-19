import uuid


def make_attempt(db, s, name="Ayesha Rahman", picks=("1", "0")):
    student_id = str(uuid.uuid4())
    db.add("profiles", id=student_id, full_name=name, role="student")
    attempt = db.add("attempts", quiz_id=s.quiz["id"], student_id=student_id, score=50.0)
    for q, p in zip(s.questions, picks):
        db.add(
            "answers", attempt_id=attempt["id"], question_id=q["id"], response=p,
            score=1.0 if p == "1" else 0.0, ai_feedback="fb", confidence=1.0, needs_review=False,
        )
    return attempt


def test_teacher_sees_every_submission_with_name_and_score(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    make_attempt(db, s, "Ayesha Rahman")
    make_attempt(db, s, "Tanvir Ahmed")
    res = client.get(f"/quizzes/{s.quiz['id']}/submissions")
    assert res.status_code == 200
    body = res.json()
    assert body["quiz"]["title"] == "Quiz"
    assert sorted(r["student_name"] for r in body["submissions"]) == ["Ayesha Rahman", "Tanvir Ahmed"]
    assert all(r["score"] == 50.0 for r in body["submissions"])


def test_flagged_answers_are_counted(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    make_attempt(db, s)
    db.rows("answers")[0]["needs_review"] = True
    rows = client.get(f"/quizzes/{s.quiz['id']}/submissions").json()["submissions"]
    assert rows[0]["flagged_count"] == 1


def test_quiz_without_submissions_returns_an_empty_list(client, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    assert client.get(f"/quizzes/{s.quiz['id']}/submissions").json()["submissions"] == []


def test_detail_shows_what_the_student_picked_next_to_the_key(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    attempt = make_attempt(db, s, picks=("1", "0"))
    body = client.get(f"/attempts/{attempt['id']}").json()
    assert body["student_name"] == "Ayesha Rahman"
    first, second = body["answers"]
    assert first["student_answer"] == "b" and first["is_correct"] is True and first["points"] == 1.0
    assert second["student_answer"] == "a" and second["is_correct"] is False and second["points"] == 0.0
    assert second["correct_answer"] == "b"
    assert second["max_points"] == 1.0


def test_unanswered_mcq_shows_no_selection(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    attempt = make_attempt(db, s, picks=("", ""))
    first = client.get(f"/attempts/{attempt['id']}").json()["answers"][0]
    assert first["student_answer"] is None
    assert first["is_correct"] is False


def test_short_answers_show_the_students_text_and_points(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, questions=[{"kind": "short"}])
    student_id = str(uuid.uuid4())
    attempt = db.add("attempts", quiz_id=s.quiz["id"], student_id=student_id, score=75.0)
    db.add(
        "answers", attempt_id=attempt["id"], question_id=s.questions[0]["id"], response="my essay",
        score=0.75, ai_feedback="Good", confidence=0.5, needs_review=True,
    )
    item = client.get(f"/attempts/{attempt['id']}").json()["answers"][0]
    assert item["student_answer"] == "my essay"
    assert item["points"] == 1.5 and item["max_points"] == 2.0
    assert item["needs_review"] is True


def test_other_teachers_cannot_see_submissions(client, db, login, seed):
    owner = login("teacher")
    s = seed(teacher_id=owner.id)
    attempt = make_attempt(db, s)
    login("teacher")
    assert client.get(f"/quizzes/{s.quiz['id']}/submissions").status_code == 404
    assert client.get(f"/attempts/{attempt['id']}").status_code == 404


def test_students_cannot_see_other_students_answers(client, db, login, seed):
    owner = login("teacher")
    s = seed(teacher_id=owner.id)
    attempt = make_attempt(db, s)
    login("student")
    assert client.get(f"/quizzes/{s.quiz['id']}/submissions").status_code == 403
    assert client.get(f"/attempts/{attempt['id']}").status_code == 403


def test_unknown_attempt_is_404(client, login):
    login("teacher")
    assert client.get(f"/attempts/{uuid.uuid4()}").status_code == 404
