from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from ..auth import CurrentUser, require_teacher
from ..pipeline import run_concept_extraction
from ..supabase_client import get_admin_client

router = APIRouter(tags=["concepts"])

STALE_AFTER = timedelta(minutes=5)


def _owned_deck(admin, deck_id: UUID, teacher_id: str) -> dict:
    decks = (
        admin.table("decks")
        .select("id, course_id, status, processing_started_at")
        .eq("id", str(deck_id))
        .limit(1)
        .execute()
        .data
    )
    if not decks:
        raise HTTPException(status_code=404, detail="Deck not found")
    course = (
        admin.table("courses")
        .select("teacher_id")
        .eq("id", decks[0]["course_id"])
        .limit(1)
        .execute()
        .data
    )
    if not course or course[0]["teacher_id"] != teacher_id:
        raise HTTPException(status_code=404, detail="Deck not found")
    return decks[0]


def _is_fresh(started_at: str | None) -> bool:
    if not started_at:
        return False
    started = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
    return datetime.now(timezone.utc) - started < STALE_AFTER


@router.post("/decks/{deck_id}/extract", status_code=202)
def start_extraction(
    deck_id: UUID,
    background: BackgroundTasks,
    user: CurrentUser = Depends(require_teacher),
):
    admin = get_admin_client()
    deck = _owned_deck(admin, deck_id, user.id)

    if deck["status"] == "processing" and _is_fresh(deck["processing_started_at"]):
        raise HTTPException(status_code=409, detail="This deck is already being processed")

    has_quizzes = admin.table("quizzes").select("id").eq("deck_id", str(deck_id)).limit(1).execute().data
    if has_quizzes:
        raise HTTPException(status_code=409, detail="Quizzes already exist for this deck")

    admin.table("decks").update(
        {
            "status": "processing",
            "error_message": None,
            "processing_started_at": datetime.now(timezone.utc).isoformat(),
        }
    ).eq("id", str(deck_id)).execute()

    background.add_task(run_concept_extraction, str(deck_id))
    return {"status": "processing"}


@router.get("/decks/{deck_id}/concepts")
def get_concepts(deck_id: UUID, user: CurrentUser = Depends(require_teacher)):
    admin = get_admin_client()
    _owned_deck(admin, deck_id, user.id)

    rows = (
        admin.table("concepts")
        .select("id, name, summary")
        .eq("deck_id", str(deck_id))
        .order("name")
        .execute()
        .data
    )
    if not rows:
        return []
    ids = [r["id"] for r in rows]
    edges = admin.table("concept_prereqs").select("concept_id, prereq_id").in_("concept_id", ids).execute().data
    name_by_id = {r["id"]: r["name"] for r in rows}
    for r in rows:
        r["prerequisites"] = [name_by_id[e["prereq_id"]] for e in edges if e["concept_id"] == r["id"] and e["prereq_id"] in name_by_id]
    return rows