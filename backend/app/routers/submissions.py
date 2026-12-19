from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from ..auth import CurrentUser, require_teacher
from ..supabase_client import get_admin_client

router = APIRouter(tags=["submissions"])


def _owned_quiz(admin, quiz_id: str, teacher_id: str) -> dict:
    quizzes = admin.table("quizzes").select("id, title, deck_id").eq("id", str(quiz_id)).limit(1).execute().data
    if not quizzes:
        raise HTTPException(status_code=404, detail="Quiz not found")
    decks = admin.table("decks").select("course_id").eq("id", quizzes[0]["deck_id"]).limit(1).execute().data
    if not decks:
        raise HTTPException(status_code=404, detail="Quiz not found")
    courses = admin.table("courses").select("teacher_id").eq("id", decks[0]["course_id"]).limit(1).execute().data
    if not courses or courses[0]["teacher_id"] != teacher_id:
        raise HTTPException(status_code=404, detail="Quiz not found")
    return quizzes[0]


def _student_names(admin, student_ids: list[str]) -> dict[str, str]:
    if not student_ids:
        return {}
    rows = admin.table("profiles").select("id, full_name").in_("id", list(set(student_ids))).execute().data or []
    return {r["id"]: (r.get("full_name") or "Student") for r in rows}


@router.get("/quizzes/{quiz_id}/submissions")
def list_submissions(quiz_id: UUID, user: CurrentUser = Depends(require_teacher)):
    admin = get_admin_client()
    quiz = _owned_quiz(admin, str(quiz_id), user.id)

    attempts = (
        admin.table("attempts")
        .select("id, student_id, score, submitted_at")
        .eq("quiz_id", str(quiz_id))
        .order("submitted_at", desc=True)
        .execute()
        .data
        or []
    )
    names = _student_names(admin, [a["student_id"] for a in attempts])

    flagged: dict[str, int] = {}
    if attempts:
        rows = (
            admin.table("answers")
            .select("attempt_id")
            .eq("needs_review", True)
            .in_("attempt_id", [a["id"] for a in attempts])
            .execute()
            .data
            or []
        )
        for r in rows:
            flagged[r["attempt_id"]] = flagged.get(r["attempt_id"], 0) + 1

    return {
        "quiz": {"id": quiz["id"], "title": quiz["title"]},
        "submissions": [
            {
                "attempt_id": a["id"],
                "student_name": names.get(a["student_id"], "Student"),
                "score": a.get("score"),
                "submitted_at": a.get("submitted_at"),
                "flagged_count": flagged.get(a["id"], 0),
            }
            for a in attempts
        ],
    }


@router.get("/attempts/{attempt_id}")
def attempt_detail(attempt_id: UUID, user: CurrentUser = Depends(require_teacher)):
    admin = get_admin_client()
    attempts = (
        admin.table("attempts")
        .select("id, quiz_id, student_id, score, submitted_at")
        .eq("id", str(attempt_id))
        .limit(1)
        .execute()
        .data
    )
    if not attempts:
        raise HTTPException(status_code=404, detail="Attempt not found")
    attempt = attempts[0]
    quiz = _owned_quiz(admin, attempt["quiz_id"], user.id)
    names = _student_names(admin, [attempt["student_id"]])

    questions = (
        admin.table("questions")
        .select("id, kind, prompt, options, correct_index, rubric, position, explanation")
        .eq("quiz_id", attempt["quiz_id"])
        .order("position")
        .execute()
        .data
        or []
    )
    answers = (
        admin.table("answers")
        .select("question_id, response, score, ai_feedback, confidence, needs_review")
        .eq("attempt_id", str(attempt_id))
        .execute()
        .data
        or []
    )
    by_question = {a["question_id"]: a for a in answers}

    out = []
    for q in questions:
        a = by_question.get(q["id"]) or {}
        options = q.get("options") or []
        response = a.get("response")
        is_mcq = q["kind"] == "mcq"

        chosen = None
        student_answer = response or None
        if is_mcq:
            student_answer = None
            if response not in (None, "") and str(response).isdigit() and int(response) < len(options):
                chosen = int(response)
                student_answer = options[chosen]

        correct_index = q.get("correct_index")
        correct_answer = None
        if is_mcq and isinstance(correct_index, int) and 0 <= correct_index < len(options):
            correct_answer = options[correct_index]

        max_points = 1.0 if is_mcq else float((q.get("rubric") or {}).get("max_score") or 2)
        score = a.get("score")
        out.append(
            {
                "position": q.get("position"),
                "kind": q["kind"],
                "prompt": q["prompt"],
                "options": options or None,
                "correct_index": correct_index if is_mcq else None,
                "correct_answer": correct_answer,
                "selected_index": chosen,
                "student_answer": student_answer,
                "is_correct": (chosen is not None and chosen == correct_index) if is_mcq else None,
                "points": round(float(score) * max_points, 2) if score is not None else None,
                "max_points": max_points,
                "ai_feedback": a.get("ai_feedback"),
                "confidence": a.get("confidence"),
                "needs_review": bool(a.get("needs_review")),
            }
        )

    return {
        "id": attempt["id"],
        "quiz_title": quiz["title"],
        "student_name": names.get(attempt["student_id"], "Student"),
        "score": attempt.get("score"),
        "submitted_at": attempt.get("submitted_at"),
        "answers": out,
    }
