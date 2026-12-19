import pytest

from app.quiz_gen import (
    GeneratedQuestion,
    GeneratedQuiz,
    QuestionVerdict,
    ValidationBatch,
    _passes_schema_rules,
    generate_and_validate_quiz,
)

CONCEPTS = [
    {"id": "c-keys", "name": "Keys", "summary": "s"},
    {"id": "c-joins", "name": "Joins", "summary": "s"},
]


def mcq(prompt="Q?", concept="Keys", options=None, correct=0):
    return GeneratedQuestion(
        concept_name=concept, kind="mcq", prompt=prompt,
        options=["a", "b", "c", "d"] if options is None else options, correct_index=correct,
    )


def short(prompt="Explain?", concept="Joins", rubric=None):
    return GeneratedQuestion(
        concept_name=concept, kind="short", prompt=prompt,
        rubric={"expected_points": ["x"], "max_score": 2} if rubric is None else rubric,
    )


def verdicts(*flags):
    return ValidationBatch(
        verdicts=[QuestionVerdict(index=i, valid=f, reason="" if f else "bad") for i, f in enumerate(flags)]
    )


def quiz(*questions, title="Set 1"):
    return GeneratedQuiz(title=title, questions=list(questions))


class FakeAI:
    def __init__(self, quizzes, batches):
        self.quizzes, self.batches = list(quizzes), list(batches)
        self.calls, self.prompts = [], []

    def __call__(self, prompt, model_cls, **kwargs):
        self.calls.append(model_cls.__name__)
        self.prompts.append(prompt)
        return (self.quizzes if model_cls is GeneratedQuiz else self.batches).pop(0)


def run(monkeypatch, ai, excerpt="slides text"):
    monkeypatch.setattr("app.quiz_gen.generate_json", ai)
    return generate_and_validate_quiz(CONCEPTS, excerpt)


def test_well_formed_questions_pass_the_schema_rules():
    assert _passes_schema_rules(mcq())
    assert _passes_schema_rules(short())


@pytest.mark.parametrize(
    "bad",
    [
        mcq(options=["a", "b", "c"]),
        mcq(options=["a", "b", "", "d"]),
        mcq(correct=4),
        mcq(prompt="   "),
        GeneratedQuestion(concept_name="Keys", kind="mcq", prompt="Q?", options=["a", "b", "c", "d"], correct_index=None),
        short(rubric={}),
        short(rubric={"max_score": 2}),
    ],
)
def test_malformed_questions_fail_the_schema_rules(bad):
    assert not _passes_schema_rules(bad)


def test_valid_questions_are_kept_and_linked_to_concepts(monkeypatch):
    ai = FakeAI([quiz(mcq(), short())], [verdicts(True, True)])
    title, rows = run(monkeypatch, ai)
    assert title == "Set 1"
    assert [r["kind"] for r in rows] == ["mcq", "short"]
    assert [r["concept_id"] for r in rows] == ["c-keys", "c-joins"]
    assert rows[0]["rubric"] is None and rows[1]["options"] is None
    assert ai.calls == ["GeneratedQuiz", "ValidationBatch"]


def test_concept_names_match_ignoring_case_and_spaces(monkeypatch):
    ai = FakeAI([quiz(mcq(concept="  jOiNs "))], [verdicts(True)])
    _, rows = run(monkeypatch, ai)
    assert rows[0]["concept_id"] == "c-joins"


def test_unknown_concept_name_falls_back_to_the_first_concept(monkeypatch):
    # Documents current behaviour: the question is kept and attached to the first concept.
    ai = FakeAI([quiz(mcq(concept="Nonsense"))], [verdicts(True)])
    _, rows = run(monkeypatch, ai)
    assert rows[0]["concept_id"] == "c-keys"


def test_questions_that_fail_the_schema_never_reach_the_validator(monkeypatch):
    ai = FakeAI([quiz(mcq(options=["only one"]))], [])
    _, rows = run(monkeypatch, ai)
    assert rows == []
    assert ai.calls == ["GeneratedQuiz"]


def test_invalid_questions_are_dropped_after_two_regeneration_rounds(monkeypatch):
    ai = FakeAI([quiz(mcq()), quiz(mcq()), quiz(mcq())], [verdicts(False)] * 3)
    _, rows = run(monkeypatch, ai)
    assert rows == []
    assert ai.calls.count("GeneratedQuiz") == 3
    assert ai.calls.count("ValidationBatch") == 3


def test_a_regenerated_question_replaces_the_failed_one(monkeypatch):
    ai = FakeAI(
        [quiz(mcq("A"), mcq("B")), quiz(mcq("B2"))],
        [verdicts(True, False), verdicts(True)],
    )
    _, rows = run(monkeypatch, ai)
    assert [r["prompt"] for r in rows] == ["A", "B2"]


def test_a_missing_verdict_counts_as_invalid(monkeypatch):
    ai = FakeAI([quiz(mcq()), quiz(mcq()), quiz(mcq())], [verdicts()] * 3)
    _, rows = run(monkeypatch, ai)
    assert rows == []


def test_slide_excerpt_is_limited_to_6000_characters(monkeypatch):
    ai = FakeAI([quiz(mcq())], [verdicts(True)])
    run(monkeypatch, ai, excerpt="x" * 9000)
    assert "x" * 6000 in ai.prompts[0]
    assert "x" * 6001 not in ai.prompts[0]
