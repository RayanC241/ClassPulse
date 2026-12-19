from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auth import CurrentUser, require_teacher
from ..supabase_client import get_admin_client

router = APIRouter(tags=["review"])


class ReviewBody(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    feedback: str | None = Field(default=None, max_length=500)


def _owned_course(admin, course_id: str, teacher_id: str) -> None:
    rows = admin.table("courses").select("id, teacher_id").eq("id", str(course_id)).limit(1).execute().data
    if not rows or rows[0]["teacher_id"] != teacher_id:
        raise HTTPException(status_code=404, detail="Course not found")


def _max_points(question: dict) -> float:
    if question["kind"] == "mcq":
        return 1.0
    return float((question.get("rubric") or {}).get("max_score") or 2)


def _recompute_attempt(admin, attempt_id: str) -> None:
    answers = admin.table("answers").select("question_id, score").eq("attempt_id", attempt_id).execute().data or []
    if not answers:
        return
    qids = [a["question_id"] for a in answers]
    questions = admin.table("questions").select("id, kind, rubric").in_("id", qids).execute().data or []
    by_id = {q["id"]: q for q in questions}
    earned = possible = 0.0
    for a in answers:
        q = by_id.get(a["question_id"])
        if not q:
            continue
        m = _max_points(q)
        possible += m
        earned += float(a.get("score") or 0) * m
    pct = round(earned / possible * 100, 1) if possible else 0.0
    admin.table("attempts").update({"score": pct}).eq("id", attempt_id).execute()


@router.get("/courses/{course_id}/review")
def flagged_answers(course_id: UUID, user: CurrentUser = Depends(require_teacher)):
    admin = get_admin_client()
    _owned_course(admin, str(course_id), user.id)

    decks = admin.table("decks").select("id").eq("course_id", str(course_id)).execute().data or []
    if not decks:
        return []
    quizzes = admin.table("quizzes").select("id, title").in_("deck_id", [d["id"] for d in decks]).execute().data or []
    if not quizzes:
        return []
    quiz_title = {q["id"]: q["title"] for q in quizzes}
    questions = (
        admin.table("questions")
        .select("id, quiz_id, kind, prompt, rubric")
        .in_("quiz_id", list(quiz_title.keys()))
        .execute()
        .data
        or []
    )
    if not questions:
        return []
    q_by_id = {q["id"]: q for q in questions}

    answers = (
        admin.table("answers")
        .select("id, attempt_id, question_id, response, score, ai_feedback, confidence")
        .eq("needs_review", True)
        .in_("question_id", list(q_by_id.keys()))
        .execute()
        .data
        or []
    )
    if not answers:
        return []

    attempts = admin.table("attempts").select("id, student_id").in_("id", [a["attempt_id"] for a in answers]).execute().data or []
    student_of = {a["id"]: a["student_id"] for a in attempts}
    profiles = admin.table("profiles").select("id, full_name").in_("id", list(set(student_of.values()))).execute().data or []
    name_of = {p["id"]: p.get("full_name") or "Student" for p in profiles}

    out = []
    for a in answers:
        q = q_by_id[a["question_id"]]
        out.append(
            {
                "answer_id": a["id"],
                "quiz_title": quiz_title.get(q["quiz_id"], ""),
                "student_name": name_of.get(student_of.get(a["attempt_id"]), "Student"),
                "prompt": q["prompt"],
                "rubric": q.get("rubric"),
                "response": a.get("response"),
                "ai_score": float(a.get("score") or 0),
                "max_score": _max_points(q),
                "ai_feedback": a.get("ai_feedback"),
                "confidence": a.get("confidence"),
            }
        )
    return out


@router.post("/answers/{answer_id}/review")
def review_answer(answer_id: UUID, body: ReviewBody, user: CurrentUser = Depends(require_teacher)):
    admin = get_admin_client()
    answers = admin.table("answers").select("id, attempt_id, question_id, ai_feedback").eq("id", str(answer_id)).limit(1).execute().data
    if not answers:
        raise HTTPException(status_code=404, detail="Answer not found")
    answer = answers[0]

    questions = admin.table("questions").select("id, quiz_id").eq("id", answer["question_id"]).limit(1).execute().data
    quizzes = admin.table("quizzes").select("id, deck_id").eq("id", questions[0]["quiz_id"]).limit(1).execute().data if questions else []
    decks = admin.table("decks").select("id, course_id").eq("id", quizzes[0]["deck_id"]).limit(1).execute().data if quizzes else []
    if not decks:
        raise HTTPException(status_code=404, detail="Answer not found")
    _owned_course(admin, decks[0]["course_id"], user.id)

    update = {"score": round(body.score, 3), "needs_review": False, "confidence": 1.0}
    note = (body.feedback or "").strip()
    if note:
        update["ai_feedback"] = ((answer.get("ai_feedback") or "") + " Teacher: " + note).strip()
    admin.table("answers").update(update).eq("id", str(answer_id)).execute()
    _recompute_attempt(admin, answer["attempt_id"])
    return {"ok": True}
