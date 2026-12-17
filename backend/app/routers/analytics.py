from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..ai import AIError, generate_json
from ..auth import CurrentUser, require_teacher
from ..supabase_client import get_admin_client

router = APIRouter(tags=["analytics"])


class InsightResult(BaseModel):
    summary: str
    weak_concepts: list[str]
    recommended_action: str


INSIGHT_PROMPT = """
You are an academic analytics assistant for a university teacher.

Concept mastery averages for this course (0% to 100%):
__MASTERY__

Write a concise, practical insight summary:
- "summary": 2-3 plain-English sentences describing overall performance and where students are struggling.
- "weak_concepts": list of concept names below 70% mastery (empty list if all are >= 70%).
- "recommended_action": 1 concrete action the teacher should take in the next lecture.

Return strictly valid JSON:
{"summary": "...", "weak_concepts": ["..."], "recommended_action": "..."}
"""


def _owned_course(admin, course_id: UUID, teacher_id: str) -> None:
    rows = (
        admin.table("courses")
        .select("id, teacher_id")
        .eq("id", str(course_id))
        .limit(1)
        .execute()
        .data
    )
    if not rows or rows[0]["teacher_id"] != teacher_id:
        raise HTTPException(status_code=404, detail="Course not found")


def _compute_mastery(admin, course_id: UUID) -> list[dict]:
    """Compute average mastery (%) per concept for a course from real question attempts."""
    decks = (
        admin.table("decks")
        .select("id")
        .eq("course_id", str(course_id))
        .execute()
        .data
        or []
    )
    deck_ids = [d["id"] for d in decks]
    if not deck_ids:
        return []

    concepts = (
        admin.table("concepts")
        .select("id, name")
        .in_("deck_id", deck_ids)
        .execute()
        .data
        or []
    )
    if not concepts:
        return []

    concept_name = {c["id"]: c["name"] for c in concepts}

    questions = (
        admin.table("questions")
        .select("id, concept_id, kind, rubric")
        .in_("concept_id", list(concept_name.keys()))
        .execute()
        .data
        or []
    )
    if not questions:
        return []

    q_meta = {
        q["id"]: {
            "concept_id": q["concept_id"],
            "max_score": 1.0 if q["kind"] == "mcq" else float((q.get("rubric") or {}).get("max_score") or 2),
        }
        for q in questions
    }

    # Pull graded answers from attempt_answers (safe fallback if table is empty or missing)
    try:
        answers = (
            admin.table("attempt_answers")
            .select("question_id, score")
            .in_("question_id", list(q_meta.keys()))
            .execute()
            .data
            or []
        )
    except Exception:
        answers = []

    buckets: dict[str, dict] = {
        cid: {"concept_id": cid, "concept_name": name, "earned": 0.0, "possible": 0.0, "attempts": 0}
        for cid, name in concept_name.items()
    }

    for a in answers:
        meta = q_meta.get(a.get("question_id"))
        if not meta or a.get("score") is None:
            continue
        b = buckets[meta["concept_id"]]
        b["earned"] += float(a["score"])
        b["possible"] += meta["max_score"]
        b["attempts"] += 1

    result = []
    for b in buckets.values():
        pct = round((b["earned"] / b["possible"]) * 100, 1) if b["possible"] > 0 else 0.0
        result.append(
            {
                "concept_id": b["concept_id"],
                "concept_name": b["concept_name"],
                "mastery_pct": pct,
                "attempts": b["attempts"],
            }
        )

    return sorted(result, key=lambda x: x["mastery_pct"])


@router.get("/courses/{course_id}/mastery")
def get_course_mastery(course_id: UUID, user: CurrentUser = Depends(require_teacher)):
    """5.1: Return concept mastery percentages for the teacher dashboard bar chart."""
    admin = get_admin_client()
    _owned_course(admin, course_id, user.id)
    concepts = _compute_mastery(admin, course_id)
    return {"course_id": str(course_id), "concepts": concepts}


@router.post("/courses/{course_id}/mastery/insight")
def generate_mastery_insight(course_id: UUID, user: CurrentUser = Depends(require_teacher)):
    """5.2: Generate an AI insight summary under the mastery bar chart using Groq."""
    admin = get_admin_client()
    _owned_course(admin, course_id, user.id)
    concepts = _compute_mastery(admin, course_id)

    with_data = [c for c in concepts if c["attempts"] > 0]
    if not with_data:
        raise HTTPException(
            status_code=422,
            detail="No graded student attempts yet. Once students submit a quiz, insights can be generated.",
        )

    lines = "\n".join(
        f"- {c['concept_name']}: {c['mastery_pct']}% ({c['attempts']} answers)"
        for c in with_data
    )
    try:
        insight = generate_json(
            INSIGHT_PROMPT.replace("__MASTERY__", lines),
            InsightResult,
            temperature=0.2,
        )
        return insight.model_dump()
    except AIError as e:
        raise HTTPException(status_code=502, detail=str(e))