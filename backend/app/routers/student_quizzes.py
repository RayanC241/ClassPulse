from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from ..auth import CurrentUser, get_current_user
from ..supabase_client import get_admin_client

router = APIRouter(tags=["student-quizzes"])


@router.get("/student/courses/{course_id}/quizzes")
def list_course_quizzes(course_id: UUID, user: CurrentUser = Depends(get_current_user)):
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Students only")
    admin = get_admin_client()

    enrolled = (
        admin.table("enrollments")
        .select("course_id")
        .eq("course_id", str(course_id))
        .eq("student_id", user.id)
        .limit(1)
        .execute()
        .data
    )
    if not enrolled:
        raise HTTPException(status_code=404, detail="Course not found")

    courses = admin.table("courses").select("id, code, title").eq("id", str(course_id)).limit(1).execute().data
    course = courses[0] if courses else None

    decks = admin.table("decks").select("id").eq("course_id", str(course_id)).execute().data or []
    deck_ids = [d["id"] for d in decks]
    if not deck_ids:
        return {"course": course, "quizzes": []}

    quizzes = (
        admin.table("quizzes")
        .select("id, title, deck_id, created_at")
        .eq("status", "published")
        .in_("deck_id", deck_ids)
        .order("created_at")
        .execute()
        .data
        or []
    )
    if not quizzes:
        return {"course": course, "quizzes": []}

    quiz_ids = [q["id"] for q in quizzes]
    questions = admin.table("questions").select("quiz_id").in_("quiz_id", quiz_ids).execute().data or []
    counts: dict[str, int] = {}
    for q in questions:
        counts[q["quiz_id"]] = counts.get(q["quiz_id"], 0) + 1

    attempts = (
        admin.table("attempts")
        .select("quiz_id, score")
        .eq("student_id", user.id)
        .in_("quiz_id", quiz_ids)
        .execute()
        .data
        or []
    )
    done = {a["quiz_id"]: a.get("score") for a in attempts}

    return {
        "course": course,
        "quizzes": [
            {
                "id": q["id"],
                "title": q["title"],
                "question_count": counts.get(q["id"], 0),
                "submitted": q["id"] in done,
                "score": done.get(q["id"]),
            }
            for q in quizzes
        ],
    }
