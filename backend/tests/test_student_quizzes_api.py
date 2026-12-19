def test_lists_only_published_quizzes_with_progress(client, db, login, seed):
    student = login("student")
    s = seed(enrolled=student)
    db.add("quizzes", deck_id=s.deck["id"], title="Hidden draft", status="draft")
    db.add("attempts", quiz_id=s.quiz["id"], student_id=student.id, score=75.0)
    res = client.get(f"/student/courses/{s.course['id']}/quizzes")
    assert res.status_code == 200
    body = res.json()
    assert body["course"]["title"] == "Course"
    assert len(body["quizzes"]) == 1
    quiz = body["quizzes"][0]
    assert quiz["title"] == "Quiz"
    assert quiz["question_count"] == 2
    assert quiz["submitted"] is True
    assert quiz["score"] == 75.0


def test_unsubmitted_quiz_has_no_score(client, login, seed):
    student = login("student")
    s = seed(enrolled=student)
    quiz = client.get(f"/student/courses/{s.course['id']}/quizzes").json()["quizzes"][0]
    assert quiz["submitted"] is False
    assert quiz["score"] is None


def test_unenrolled_student_gets_404(client, login, seed):
    login("student")
    s = seed()
    assert client.get(f"/student/courses/{s.course['id']}/quizzes").status_code == 404


def test_teacher_cannot_use_the_student_list(client, login, seed):
    login("teacher")
    s = seed()
    assert client.get(f"/student/courses/{s.course['id']}/quizzes").status_code == 403


def test_course_without_quizzes_returns_an_empty_list(client, db, login):
    student = login("student")
    course = db.add("courses", teacher_id="t1", code="X", title="Empty")
    db.add("enrollments", course_id=course["id"], student_id=student.id)
    assert client.get(f"/student/courses/{course['id']}/quizzes").json()["quizzes"] == []
