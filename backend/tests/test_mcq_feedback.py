EXPL = {"kind": "mcq", "explanation": "Because B is the key."}


def submit(client, s, picks):
    answers = [
        {"question_id": q["id"], "selected_index": p}
        for q, p in zip(s.questions, picks)
        if p is not None
    ]
    return client.post(f"/student/quizzes/{s.quiz['id']}/submit", json={"answers": answers})


def test_correct_answer_shows_the_explanation(client, db, login, seed):
    student = login("student")
    s = seed(enrolled=student, questions=[EXPL])
    res = submit(client, s, [1])
    feedback = res.json()["results"][0]["feedback"]
    assert feedback.startswith("Correct!")
    assert "Because B is the key." in feedback
    assert db.rows("answers")[0]["ai_feedback"] == feedback


def test_wrong_answer_names_the_right_option_and_explains(client, login, seed):
    student = login("student")
    s = seed(enrolled=student, questions=[EXPL])
    feedback = submit(client, s, [0]).json()["results"][0]["feedback"]
    assert feedback.startswith("Incorrect.")
    assert "The correct answer is: b." in feedback
    assert "Because B is the key." in feedback


def test_unanswered_question_still_teaches(client, login, seed):
    student = login("student")
    s = seed(enrolled=student, questions=[EXPL])
    feedback = submit(client, s, [None]).json()["results"][0]["feedback"]
    assert feedback.startswith("No answer selected.")
    assert "The correct answer is: b." in feedback


def test_questions_without_a_stored_explanation_still_get_the_right_option(client, login, seed):
    student = login("student")
    s = seed(enrolled=student, questions=[{"kind": "mcq"}])
    feedback = submit(client, s, [0]).json()["results"][0]["feedback"]
    assert "The correct answer is: b." in feedback
    assert "None" not in feedback


def test_explanations_are_not_sent_before_submitting(client, login, seed):
    student = login("student")
    s = seed(enrolled=student, questions=[EXPL])
    res = client.get(f"/student/quizzes/{s.quiz['id']}")
    assert "Because B is the key." not in res.text
