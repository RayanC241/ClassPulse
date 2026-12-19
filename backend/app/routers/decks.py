from datetime import datetime, timezone
from uuid import UUID, uuid4
from pydantic import BaseModel

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile

from ..auth import CurrentUser, require_teacher
from ..parsing import MAX_SLIDES, MAX_UPLOAD_BYTES, detect_kind, parse_slides
from ..pipeline import run_quiz_generation
from ..supabase_client import get_admin_client
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile

from ..auth import CurrentUser, require_teacher
from ..parsing import MAX_SLIDES, MAX_UPLOAD_BYTES, detect_kind, parse_slides
from ..supabase_client import get_admin_client

router = APIRouter(tags=["decks"])

BUCKET = "slides"
FIELDS = ["id", "course_id", "title", "status", "file_name", "slide_count", "empty_slides", "created_at", "share_with_students"]
SELECT = ", ".join(FIELDS)
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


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


@router.post("/courses/{course_id}/decks", status_code=201)
def upload_deck(
    course_id: UUID,
    file: UploadFile = File(...),
    title: str = Form(""),
    user: CurrentUser = Depends(require_teacher),
):
    admin = get_admin_client()
    _owned_course(admin, course_id, user.id)

    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 20 MB")

    filename = (file.filename or "slides")[:200]
    kind = detect_kind(filename, data)
    if kind is None:
        raise HTTPException(status_code=422, detail="Only PDF and PPTX files are supported")

    try:
        slides = parse_slides(kind, data)
    except Exception:
        raise HTTPException(
            status_code=422, detail="Could not read this file. It may be corrupt or protected."
        )

    if len(slides) > MAX_SLIDES:
        raise HTTPException(status_code=422, detail=f"Too many slides (limit is {MAX_SLIDES})")
    empty = sum(1 for s in slides if not s.strip())
    if empty == len(slides):
        raise HTTPException(
            status_code=422,
            detail="No readable text found. Image-only slides are not supported yet.",
        )

    deck_id = uuid4()
    path = f"{course_id}/{deck_id}.{kind}"
    try:
        admin.storage.from_(BUCKET).upload(
            path, data, file_options={"content-type": CONTENT_TYPES[kind]}
        )
    except Exception:
        raise HTTPException(status_code=502, detail="Could not store the file. Please try again.")

    deck_title = title.strip()[:120] or filename.rsplit(".", 1)[0]
    try:
        row = (
            admin.table("decks")
            .insert(
                {
                    "id": str(deck_id),
                    "course_id": str(course_id),
                    "title": deck_title,
                    "file_path": path,
                    "file_name": filename,
                    "slide_text": slides,
                    "slide_count": len(slides),
                    "empty_slides": empty,
                }
            )
            .execute()
            .data[0]
        )
    except Exception:
        admin.storage.from_(BUCKET).remove([path])
        raise HTTPException(status_code=500, detail="Could not save the deck. Please try again.")

    result = {k: row[k] for k in FIELDS}
    result["warning"] = (
        f"{empty} of {len(slides)} slides have no readable text and will be skipped."
        if empty
        else None
    )
    return result


@router.get("/courses/{course_id}/decks")
def list_decks(course_id: UUID, user: CurrentUser = Depends(require_teacher)):
    admin = get_admin_client()
    _owned_course(admin, course_id, user.id)
    rows = (
        admin.table("decks")
        .select(SELECT + ", concepts(count)")
        .eq("course_id", str(course_id))
        .order("created_at", desc=True)
        .execute()
        .data
    )
    for r in rows:
        counts = r.pop("concepts", None) or [{"count": 0}]
        r["concept_count"] = counts[0]["count"]
    return rows

@router.delete("/decks/{deck_id}", status_code=204)
def delete_deck(deck_id: UUID, user: CurrentUser = Depends(require_teacher)):
    admin = get_admin_client()
    rows = (
        admin.table("decks")
        .select("id, course_id, file_path")
        .eq("id", str(deck_id))
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Deck not found")
    _owned_course(admin, UUID(rows[0]["course_id"]), user.id)

    if rows[0].get("file_path"):
        try:
            admin.storage.from_(BUCKET).remove([rows[0]["file_path"]])
        except Exception:
            pass
    admin.table("decks").delete().eq("id", str(deck_id)).execute()
    return Response(status_code=204)

@router.get("/decks/{deck_id}")
def get_deck_status(deck_id: UUID, user: CurrentUser = Depends(require_teacher)):
    """Poll deck status, error message, and quiz count during background generation."""
    admin = get_admin_client()
    rows = (
        admin.table("decks")
        .select(SELECT + ", error_message, concepts(count), quizzes(count)")
        .eq("id", str(deck_id))
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Deck not found")

    deck = rows[0]
    _owned_course(admin, UUID(deck["course_id"]), user.id)

    concept_counts = deck.pop("concepts", None) or [{"count": 0}]
    quiz_counts = deck.pop("quizzes", None) or [{"count": 0}]
    deck["concept_count"] = concept_counts[0]["count"]
    deck["quiz_count"] = quiz_counts[0]["count"]
    return deck


@router.post("/decks/{deck_id}/generate-quizzes", status_code=202)
def trigger_quiz_generation(
    deck_id: UUID,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(require_teacher),
):
    """Start Part 3.2 quiz generation + validation in the background."""
    admin = get_admin_client()
    rows = (
        admin.table("decks")
        .select("id, course_id, status")
        .eq("id", str(deck_id))
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Deck not found")

    deck = rows[0]
    _owned_course(admin, UUID(deck["course_id"]), user.id)

    if deck["status"] == "processing":
        raise HTTPException(
            status_code=409,
            detail="This deck is already being processed. Please wait.",
        )

    # Mark processing immediately so duplicate clicks are blocked
    admin.table("decks").update(
        {
            "status": "processing",
            "error_message": None,
            "processing_started_at": datetime.now(timezone.utc).isoformat(),
        }
    ).eq("id", str(deck_id)).execute()

    background_tasks.add_task(run_quiz_generation, str(deck_id))
    return {"id": str(deck_id), "status": "processing"}

@router.get("/decks/{deck_id}/file")
def deck_file_url(deck_id: UUID, user: CurrentUser = Depends(require_teacher)):
    admin = get_admin_client()
    rows = (
        admin.table("decks")
        .select("id, course_id, file_path")
        .eq("id", str(deck_id))
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Deck not found")
    _owned_course(admin, UUID(rows[0]["course_id"]), user.id)

    path = rows[0].get("file_path")
    if not path:
        raise HTTPException(status_code=404, detail="This deck has no stored file")
    try:
        res = admin.storage.from_(BUCKET).create_signed_url(path, 300)
    except Exception:
        raise HTTPException(status_code=502, detail="Could not create a link to the file")
    url = res.get("signedURL") or res.get("signedUrl") or res.get("signed_url")
    if not url:
        raise HTTPException(status_code=502, detail="Could not create a link to the file")
    return {"url": url}

class SharingBody(BaseModel):
    share: bool


@router.patch("/decks/{deck_id}/sharing")
def set_sharing(deck_id: UUID, body: SharingBody, user: CurrentUser = Depends(require_teacher)):
    admin = get_admin_client()
    rows = admin.table("decks").select("id, course_id").eq("id", str(deck_id)).limit(1).execute().data
    if not rows:
        raise HTTPException(status_code=404, detail="Deck not found")
    _owned_course(admin, UUID(rows[0]["course_id"]), user.id)
    admin.table("decks").update({"share_with_students": body.share}).eq("id", str(deck_id)).execute()
    return {"share_with_students": body.share}
