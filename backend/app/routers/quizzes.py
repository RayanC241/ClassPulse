from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from ..auth import CurrentUser, require_teacher
from ..supabase_client import get_admin_client

router = APIRouter(tags=["quizzes"])


def _owned_course(admin, course_id: str, teacher_id: str) -> None:
    rows = (
        admin.table("courses")
        .select("id, teacher_id")
        .eq("id", course_id)
        .limit(1)
        .execute()
        .data
    )
    if not rows or rows[0]["teacher_id"] != teacher_id:
        raise HTTPException(status_code=404, detail="Course not found")


def _owned_quiz(admin, quiz_id: UUID, teacher_id: str) -> dict:
    rows = (
        admin.table("quizzes")
        .select("id, deck_id, title, status, created_at, decks(course_id)")
        .eq("id", str(quiz_id))
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Quiz not found")
    quiz = rows[0]
    course_id = (quiz.get("decks") or {}).get("course_id")
    if not course_id:
        raise HTTPException(status_code=404, detail="Course not found")
    _owned_course(admin, course_id, teacher_id)
    return quiz


class QuestionUpdate(BaseModel):
    prompt: str | None = None
    options: list[str] | None = None
    correct_index: int | None = None
    rubric: dict | None = None


class QuizStatusUpdate(BaseModel):
    status: Literal["draft", "published"]


@router.get("/decks/{deck_id}/quizzes")
def list_deck_quizzes(deck_id: UUID, user: CurrentUser = Depends(require_teacher)):
    """List all quizzes (draft & published) for a deck."""
    admin = get_admin_client()
    decks = (
        admin.table("decks")
        .select("id, course_id")
        .eq("id", str(deck_id))
        .limit(1)
        .execute()
        .data
    )
    if not decks:
        raise HTTPException(status_code=404, detail="Deck not found")
    _owned_course(admin, decks[0]["course_id"], user.id)

    rows = (
        admin.table("quizzes")
        .select("id, deck_id, title, status, created_at, questions(count)")
        .eq("deck_id", str(deck_id))
        .order("created_at")
        .execute()
        .data
        or []
    )
    for r in rows:
        counts = r.pop("questions", None) or [{"count": 0}]
        r["question_count"] = counts[0]["count"]
    return rows


@router.get("/quizzes/{quiz_id}")
def get_quiz_for_review(quiz_id: UUID, user: CurrentUser = Depends(require_teacher)):
    """Get full quiz with questions, answer keys, and rubrics (teacher only)."""
    admin = get_admin_client()
    quiz = _owned_quiz(admin, quiz_id, user.id)
    quiz.pop("decks", None)

    questions = (
        admin.table("questions")
        .select("id, quiz_id, concept_id, kind, prompt, options, correct_index, rubric, position")
        .eq("quiz_id", str(quiz_id))
        .order("position")
        .execute()
        .data
        or []
    )
    quiz["questions"] = questions
    return quiz


@router.patch("/questions/{question_id}")
def update_question(
    question_id: UUID,
    body: QuestionUpdate,
    user: CurrentUser = Depends(require_teacher),
):
    """Edit a single question's prompt, options, correct_index, or rubric."""
    admin = get_admin_client()
    q_rows = (
        admin.table("questions")
        .select("id, quiz_id, kind")
        .eq("id", str(question_id))
        .limit(1)
        .execute()
        .data
    )
    if not q_rows:
        raise HTTPException(status_code=404, detail="Question not found")
    q = q_rows[0]
    quiz = _owned_quiz(admin, UUID(q["quiz_id"]), user.id)
    if quiz["status"] == "published":
        raise HTTPException(status_code=409, detail="Unpublish the quiz before editing its questions")

    updates: dict = {}
    if body.prompt is not None:
        if not body.prompt.strip():
            raise HTTPException(status_code=422, detail="Prompt cannot be empty")
        updates["prompt"] = body.prompt.strip()
    if body.options is not None and q["kind"] == "mcq":
        if len(body.options) != 4 or any(not o.strip() for o in body.options):
            raise HTTPException(status_code=422, detail="MCQ must have exactly 4 non-empty options")
        updates["options"] = [o.strip() for o in body.options]
    if body.correct_index is not None and q["kind"] == "mcq":
        if body.correct_index not in (0, 1, 2, 3):
            raise HTTPException(status_code=422, detail="correct_index must be 0, 1, 2, or 3")
        updates["correct_index"] = body.correct_index
    if body.rubric is not None and q["kind"] == "short":
        updates["rubric"] = body.rubric

    if not updates:
        raise HTTPException(status_code=400, detail="No valid fields to update")

    updated = (
        admin.table("questions")
        .update(updates)
        .eq("id", str(question_id))
        .execute()
        .data[0]
    )
    return updated


@router.delete("/questions/{question_id}", status_code=204)
def delete_question(question_id: UUID, user: CurrentUser = Depends(require_teacher)):
    """Delete a single question from a quiz."""
    admin = get_admin_client()
    q_rows = (
        admin.table("questions")
        .select("id, quiz_id")
        .eq("id", str(question_id))
        .limit(1)
        .execute()
        .data
    )
    if not q_rows:
        raise HTTPException(status_code=404, detail="Question not found")
    quiz = _owned_quiz(admin, UUID(q_rows[0]["quiz_id"]), user.id)
    if quiz["status"] == "published":
        raise HTTPException(status_code=409, detail="Unpublish the quiz before deleting its questions")

    admin.table("questions").delete().eq("id", str(question_id)).execute()
    return Response(status_code=204)


@router.patch("/quizzes/{quiz_id}/status")
def set_quiz_status(
    quiz_id: UUID,
    body: QuizStatusUpdate,
    user: CurrentUser = Depends(require_teacher),
):
    """Publish a draft quiz (or revert to draft)."""
    admin = get_admin_client()
    _owned_quiz(admin, quiz_id, user.id)

    if body.status == "draft":
        has_attempts = (
            admin.table("attempts").select("id").eq("quiz_id", str(quiz_id)).limit(1).execute().data
        )
        if has_attempts:
            raise HTTPException(
                status_code=409,
                detail="Students have already submitted this quiz, so it cannot go back to draft",
            )

    if body.status == "published":
        count_rows = (
            admin.table("questions")
            .select("id", count="exact")
            .eq("quiz_id", str(quiz_id))
            .execute()
        )
        if (count_rows.count or 0) == 0:
            raise HTTPException(status_code=422, detail="Cannot publish a quiz with 0 questions")

    updated = (
        admin.table("quizzes")
        .update({"status": body.status})
        .eq("id", str(quiz_id))
        .execute()
        .data[0]
    )
    return updated