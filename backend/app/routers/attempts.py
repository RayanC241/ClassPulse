from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..ai import AIError, generate_json
from ..auth import CurrentUser, get_current_user
from ..supabase_client import get_admin_client

router = APIRouter(tags=["student-attempts"])


# ── Pydantic Schemas ─────────────────────────────────────────────────────────

class AnswerSubmission(BaseModel):
    question_id: UUID
    selected_index: int | None = None
    text_answer: str | None = None


class QuizSubmission(BaseModel):
    answers: list[AnswerSubmission]


class ShortGradeResult(BaseModel):
    score: float = Field(ge=0)
    confidence: float = Field(ge=0.0, le=1.0)
    feedback: str


GRADE_SHORT_PROMPT = """
You are a fair university TA grading a student's short-answer response.

Question:
__PROMPT__

Rubric (expected points & max score):
Expected points: __POINTS__
Max score: __MAX_SCORE__

Student's answer:
__ANSWER__

Grade strictly against the rubric:
- "score": a number from 0 up to __MAX_SCORE__ (half-points like 0.5 or 1.5 are allowed).
- "confidence": a number from 0.0 to 1.0 reflecting how sure you are about this grade. Use below 0.7 if the student's answer is vague, ambiguous, or borderline.
- "feedback": 1 short, constructive sentence explaining the score.

Return strictly valid JSON:
{"score": 1.5, "confidence": 0.85, "feedback": "..."}
"""


def _grade_short_answer(prompt: str, rubric: dict | None, student_text: str) -> dict:
    max_score = float((rubric or {}).get("max_score") or 2)
    points = (rubric or {}).get("expected_points") or []

    if not student_text or not student_text.strip():
        return {
            "score": 0.0,
            "max_score": max_score,
            "confidence": 1.0,
            "needs_review": False,
            "feedback": "No answer provided.",
        }

    try:
        filled = (
            GRADE_SHORT_PROMPT.replace("__PROMPT__", prompt)
            .replace("__POINTS__", "; ".join(points) or "Accurate explanation")
            .replace("__MAX_SCORE__", str(max_score))
            .replace("__ANSWER__", student_text.strip()[:1000])
        )
        res = generate_json(filled, ShortGradeResult, temperature=0.0)
        score = min(max(res.score, 0.0), max_score)
        return {
            "score": round(score, 2),
            "max_score": max_score,
            "confidence": round(res.confidence, 2),
            "needs_review": res.confidence < 0.7,
            "feedback": res.feedback.strip(),
        }
    except AIError:
        return {
            "score": 0.0,
            "max_score": max_score,
            "confidence": 0.0,
            "needs_review": True,
            "feedback": "AI grading unavailable right now — flagged for teacher review.",
        }


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/student/quizzes/{quiz_id}")
def get_published_quiz_for_student(
    quiz_id: UUID,
    user: CurrentUser = Depends(get_current_user),
):
    """Return a published quiz WITHOUT answer keys (correct_index) or rubrics."""
    admin = get_admin_client()
    rows = (
        admin.table("quizzes")
        .select("id, deck_id, title, status")
        .eq("id", str(quiz_id))
        .eq("status", "published")
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Published quiz not found")

    quiz = rows[0]
    # Deliberately omit correct_index and rubric
    questions = (
        admin.table("questions")
        .select("id, quiz_id, kind, prompt, options, position")
        .eq("quiz_id", str(quiz_id))
        .order("position")
        .execute()
        .data
        or []
    )
    quiz["questions"] = questions
    return quiz


@router.post("/student/quizzes/{quiz_id}/submit")
def submit_quiz_attempt(
    quiz_id: UUID,
    body: QuizSubmission,
    user: CurrentUser = Depends(get_current_user),
):
    """Grade MCQs instantly and short answers via Groq with confidence flagging."""
    admin = get_admin_client()
    quizzes = (
        admin.table("quizzes")
        .select("id, title, status")
        .eq("id", str(quiz_id))
        .eq("status", "published")
        .limit(1)
        .execute()
        .data
    )
    if not quizzes:
        raise HTTPException(status_code=404, detail="Published quiz not found")

    questions = (
        admin.table("questions")
        .select("id, kind, prompt, options, correct_index, rubric, position")
        .eq("quiz_id", str(quiz_id))
        .order("position")
        .execute()
        .data
        or []
    )
    answer_map = {str(a.question_id): a for a in body.answers}

    results = []
    total_score = 0.0
    total_possible = 0.0
    flagged_count = 0

    for q in questions:
        qid = q["id"]
        sub = answer_map.get(qid)

        if q["kind"] == "mcq":
            max_pts = 1.0
            chosen = sub.selected_index if sub else None
            is_correct = chosen is not None and chosen == q["correct_index"]
            pts = 1.0 if is_correct else 0.0
            total_score += pts
            total_possible += max_pts
            results.append(
                {
                    "question_id": qid,
                    "kind": "mcq",
                    "score": pts,
                    "max_score": max_pts,
                    "is_correct": is_correct,
                    "correct_index": q["correct_index"],
                    "confidence": 1.0,
                    "needs_review": False,
                    "feedback": "Correct!" if is_correct else "Incorrect.",
                }
            )
        else:
            text_ans = (sub.text_answer or "") if sub else ""
            graded = _grade_short_answer(q["prompt"], q.get("rubric"), text_ans)
            total_score += graded["score"]
            total_possible += graded["max_score"]
            if graded["needs_review"]:
                flagged_count += 1
            results.append(
                {
                    "question_id": qid,
                    "kind": "short",
                    **graded,
                }
            )

    return {
        "quiz_id": str(quiz_id),
        "student_id": user.id,
        "total_score": round(total_score, 2),
        "total_possible": round(total_possible, 2),
        "percentage": round((total_score / total_possible) * 100, 1) if total_possible else 0.0,
        "flagged_for_review": flagged_count,
        "results": results,
    }