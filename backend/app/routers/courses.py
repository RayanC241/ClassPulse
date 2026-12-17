from fastapi import APIRouter, Depends, HTTPException

from ..auth import CurrentUser, get_current_user, require_teacher
from ..schemas import CourseCreate, JoinRequest
from ..supabase_client import get_admin_client

router = APIRouter(prefix="/courses", tags=["courses"])


@router.post("", status_code=201)
def create_course(body: CourseCreate, user: CurrentUser = Depends(require_teacher)):
    admin = get_admin_client()
    row = (
        admin.table("courses")
        .insert({"teacher_id": user.id, "code": body.code, "title": body.title})
        .execute()
        .data[0]
    )
    row["student_count"] = 0
    return row


@router.get("")
def list_courses(user: CurrentUser = Depends(get_current_user)):
    admin = get_admin_client()

    if user.role == "teacher":
        rows = (
            admin.table("courses")
            .select("id, code, title, join_code, created_at, enrollments(count)")
            .eq("teacher_id", user.id)
            .order("created_at", desc=True)
            .execute()
            .data
        )
        result = []
        for r in rows:
            counts = r.pop("enrollments", None) or [{"count": 0}]
            r["student_count"] = counts[0]["count"]
            result.append(r)
        return result

    rows = (
        admin.table("enrollments")
        .select("courses(id, code, title, created_at)")
        .eq("student_id", user.id)
        .execute()
        .data
    )
    return [r["courses"] for r in rows if r.get("courses")]


@router.post("/join")
def join_course(body: JoinRequest, user: CurrentUser = Depends(get_current_user)):
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Students only")

    admin = get_admin_client()
    found = (
        admin.table("courses")
        .select("id, code, title")
        .eq("join_code", body.join_code.lower())
        .limit(1)
        .execute()
        .data
    )
    if not found:
        raise HTTPException(status_code=404, detail="No course with that join code")
    course = found[0]

    already = (
        admin.table("enrollments")
        .select("course_id")
        .eq("course_id", course["id"])
        .eq("student_id", user.id)
        .execute()
        .data
    )
    if already:
        raise HTTPException(status_code=409, detail="You are already enrolled in this course")

    admin.table("enrollments").insert(
        {"course_id": course["id"], "student_id": user.id}
    ).execute()
    return course