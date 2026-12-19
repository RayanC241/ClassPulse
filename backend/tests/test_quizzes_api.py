import uuid


def pick(seeded, n=0):
    return seeded.questions[n]["id"]


def test_deck_quiz_list_counts_questions(client, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft")
    res = client.get(f"/decks/{s.deck['id']}/quizzes")
    assert res.status_code == 200
    rows = res.json()
    assert len(rows) == 1
    assert rows[0]["question_count"] == 2
    assert "questions" not in rows[0]


def test_deck_quiz_list_hidden_from_other_teachers(client, login, seed):
    login("teacher")
    s = seed(status="draft")
    assert client.get(f"/decks/{s.deck['id']}/quizzes").status_code == 404


def test_teacher_review_shows_answer_key_in_position_order(client, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft")
    body = client.get(f"/quizzes/{s.quiz['id']}").json()
    assert [q["position"] for q in body["questions"]] == [1, 2]
    assert body["questions"][0]["correct_index"] == 1
    assert "decks" not in body


def test_review_hidden_from_other_teachers(client, login, seed):
    login("teacher")
    s = seed(status="draft")
    assert client.get(f"/quizzes/{s.quiz['id']}").status_code == 404


def test_student_cannot_use_teacher_quiz_endpoints(client, login, seed):
    login("student")
    s = seed(status="draft")
    assert client.get(f"/quizzes/{s.quiz['id']}").status_code == 403
    assert client.patch(f"/quizzes/{s.quiz['id']}/status", json={"status": "published"}).status_code == 403
    assert client.delete(f"/questions/{pick(s)}").status_code == 403


def test_edit_prompt_is_trimmed_and_saved(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft")
    res = client.patch(f"/questions/{pick(s)}", json={"prompt": "  New prompt  "})
    assert res.status_code == 200
    assert res.json()["prompt"] == "New prompt"
    assert db.rows("questions")[0]["prompt"] == "New prompt"


def test_blank_prompt_is_rejected(client, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft")
    assert client.patch(f"/questions/{pick(s)}", json={"prompt": "   "}).status_code == 422


def test_mcq_needs_exactly_four_non_empty_options(client, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft")
    assert client.patch(f"/questions/{pick(s)}", json={"options": ["a", "b", "c"]}).status_code == 422
    assert client.patch(f"/questions/{pick(s)}", json={"options": ["a", "b", "", "d"]}).status_code == 422


def test_correct_index_must_be_0_to_3(client, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft")
    for bad in (4, -1):
        assert client.patch(f"/questions/{pick(s)}", json={"correct_index": bad}).status_code == 422


def test_valid_mcq_edit_is_saved(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft")
    res = client.patch(f"/questions/{pick(s)}", json={"options": ["w", "x", "y", "z"], "correct_index": 2})
    assert res.status_code == 200
    saved = db.rows("questions")[0]
    assert saved["options"] == ["w", "x", "y", "z"]
    assert saved["correct_index"] == 2


def test_rubric_only_applies_to_short_questions(client, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft", questions=[{"kind": "short"}, {"kind": "mcq"}])
    rubric = {"expected_points": ["z"], "max_score": 3}
    assert client.patch(f"/questions/{pick(s, 0)}", json={"rubric": rubric}).status_code == 200
    assert client.patch(f"/questions/{pick(s, 1)}", json={"rubric": rubric}).status_code == 400


def test_empty_patch_is_rejected(client, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft")
    assert client.patch(f"/questions/{pick(s)}", json={}).status_code == 400


def test_other_teachers_questions_are_protected(client, login, seed):
    login("teacher")
    s = seed(status="draft")
    assert client.patch(f"/questions/{pick(s)}", json={"prompt": "Hacked"}).status_code == 404
    assert client.delete(f"/questions/{pick(s)}").status_code == 404


def test_published_quiz_questions_are_locked(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="published")
    assert client.patch(f"/questions/{pick(s)}", json={"prompt": "Changed"}).status_code == 409
    assert client.delete(f"/questions/{pick(s)}").status_code == 409
    assert len(db.rows("questions")) == 2


def test_delete_question_from_draft(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft")
    assert client.delete(f"/questions/{pick(s)}").status_code == 204
    assert len(db.rows("questions")) == 1


def test_cannot_publish_an_empty_quiz(client, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft", questions=[])
    res = client.patch(f"/quizzes/{s.quiz['id']}/status", json={"status": "published"})
    assert res.status_code == 422


def test_publish_and_unpublish(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft")
    res = client.patch(f"/quizzes/{s.quiz['id']}/status", json={"status": "published"})
    assert res.status_code == 200
    assert db.rows("quizzes")[0]["status"] == "published"
    res = client.patch(f"/quizzes/{s.quiz['id']}/status", json={"status": "draft"})
    assert res.status_code == 200
    assert db.rows("quizzes")[0]["status"] == "draft"


def test_cannot_unpublish_once_students_submitted(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="published")
    db.add("attempts", quiz_id=s.quiz["id"], student_id=str(uuid.uuid4()), score=50.0)
    res = client.patch(f"/quizzes/{s.quiz['id']}/status", json={"status": "draft"})
    assert res.status_code == 409
    assert db.rows("quizzes")[0]["status"] == "published"


def test_unknown_status_is_rejected(client, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, status="draft")
    assert client.patch(f"/quizzes/{s.quiz['id']}/status", json={"status": "archived"}).status_code == 422
