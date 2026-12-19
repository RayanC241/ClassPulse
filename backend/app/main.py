import os

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .auth import CurrentUser, get_current_user, require_teacher
from .routers import concepts, courses, decks, quizzes, attempts, analytics

app = FastAPI(title="ClassPulse API")

origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(courses.router)
app.include_router(decks.router)
app.include_router(concepts.router)
app.include_router(quizzes.router)
from .routers import review, student_quizzes
app.include_router(attempts.router)
app.include_router(student_quizzes.router)
app.include_router(review.router)
from .routers import submissions
app.include_router(submissions.router)
app.include_router(analytics.router)

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/me")
def me(user: CurrentUser = Depends(get_current_user)):
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "full_name": user.full_name,
    }


@app.get("/teacher/ping")
def teacher_ping(user: CurrentUser = Depends(require_teacher)):
    return {"message": f"Hello teacher {user.full_name or user.email}"}