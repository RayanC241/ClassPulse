#!/usr/bin/env python3
"""ClassPulse patch script 2. Run from the project root: python apply2.py"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKUP = ROOT / ".apply_backup" / ("b-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
FAILS = []


def read(path):
    raw = path.read_bytes().decode("utf-8-sig")
    return raw.replace("\r\n", "\n"), "\r\n" in raw


def write(path, text, crlf):
    data = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(data.encode("utf-8"))


def backup(path):
    if path.exists():
        dest = BACKUP / path.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)


def patch(rel, edits):
    path = ROOT / rel
    print(rel)
    if not path.exists():
        print("  FAIL  file not found")
        FAILS.append(rel)
        return
    text, crlf = read(path)
    changed = False
    for name, old, new in edits:
        if new in text:
            print(f"  ok    {name} (already applied)")
            continue
        n = text.count(old)
        if n != 1:
            print(f"  FAIL  {name}: anchor found {n} times (expected 1)")
            FAILS.append(f"{rel}: {name}")
            continue
        text = text.replace(old, new)
        changed = True
        print(f"  done  {name}")
    if changed:
        backup(path)
        write(path, text, crlf)


def put(rel, content):
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        old, _ = read(path)
        if old == content:
            print(f"  ok    {rel} (unchanged)")
            return
        backup(path)
    path.write_bytes(content.encode("utf-8"))
    print(f"  wrote {rel}")


if not (ROOT / "backend" / "app").exists() or not (ROOT / "frontend").exists():
    sys.exit("Run this from the classpulse root folder (the one that contains backend and frontend).")

# ------------------------------------------------------------ patches
patch("backend/tests/conftest.py", [(
    "fix foreign key name for quizzes",
    '        child_fk = self.table[:-1] + "_id"\n',
    '        child_fk = ("quiz" if self.table == "quizzes" else self.table[:-1]) + "_id"\n',
)])

patch("backend/app/main.py", [(
    "register student_quizzes and review routers",
    "app.include_router(attempts.router)\n",
    "from .routers import review, student_quizzes\n"
    "app.include_router(attempts.router)\n"
    "app.include_router(student_quizzes.router)\n"
    "app.include_router(review.router)\n",
)])

patch("frontend/components/StudentCourses.tsx", [
    (
        "import Link",
        "import { apiJson, jsonHeaders } from '@/lib/api';\n",
        "import Link from 'next/link';\nimport { apiJson, jsonHeaders } from '@/lib/api';\n",
    ),
    (
        "course title links to the quiz list",
        '<p className="text-xl font-extrabold">{c.title}</p>',
        '<Link href={`/student/courses/${c.id}`} className="text-xl font-extrabold text-sky-700 underline">{c.title}</Link>',
    ),
])

patch("frontend/components/DeckManager.tsx", [(
    "link to the review queue",
    "            Mastery dashboard →\n          </Link>\n",
    "            Mastery dashboard →\n          </Link>\n"
    "          <Link href={`/courses/${courseId}/review`} className=\"font-bold text-pink-600 underline\">\n"
    "            Review flagged answers →\n"
    "          </Link>\n",
)])

print("new files")

# ------------------------------------------------------------ backend
put("backend/app/routers/student_quizzes.py", r'''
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
'''.lstrip("\n"))

put("backend/app/routers/review.py", r'''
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
'''.lstrip("\n"))

# ------------------------------------------------------------ tests
put("backend/tests/test_student_quizzes_api.py", r'''
def test_lists_only_published_quizzes_with_progress(client, db, login, seed):
    student = login("student")
    s = seed(enrolled=student)
    db.add("quizzes", deck_id=s.deck["id"], title="Hidden draft", status="draft")
    db.add("attempts", quiz_id=s.quiz["id"], student_id=student.id, score=75.0)
    res = client.get(f"/student/courses/{s.course['id']}/quizzes")
    assert res.status_code == 200
    body = res.json()
    assert body["course"]["title"] == "Course"
    assert len(body["quizzes"]) == 1
    quiz = body["quizzes"][0]
    assert quiz["title"] == "Quiz"
    assert quiz["question_count"] == 2
    assert quiz["submitted"] is True
    assert quiz["score"] == 75.0


def test_unsubmitted_quiz_has_no_score(client, login, seed):
    student = login("student")
    s = seed(enrolled=student)
    quiz = client.get(f"/student/courses/{s.course['id']}/quizzes").json()["quizzes"][0]
    assert quiz["submitted"] is False
    assert quiz["score"] is None


def test_unenrolled_student_gets_404(client, login, seed):
    login("student")
    s = seed()
    assert client.get(f"/student/courses/{s.course['id']}/quizzes").status_code == 404


def test_teacher_cannot_use_the_student_list(client, login, seed):
    login("teacher")
    s = seed()
    assert client.get(f"/student/courses/{s.course['id']}/quizzes").status_code == 403


def test_course_without_quizzes_returns_an_empty_list(client, db, login):
    student = login("student")
    course = db.add("courses", teacher_id="t1", code="X", title="Empty")
    db.add("enrollments", course_id=course["id"], student_id=student.id)
    assert client.get(f"/student/courses/{course['id']}/quizzes").json()["quizzes"] == []
'''.lstrip("\n"))

put("backend/tests/test_review_api.py", r'''
import uuid


def flagged_setup(db, seed, teacher):
    s = seed(teacher_id=teacher.id, questions=[{"kind": "mcq"}, {"kind": "short"}])
    student_id = str(uuid.uuid4())
    db.add("profiles", id=student_id, full_name="Ayesha Rahman", role="student")
    attempt = db.add("attempts", quiz_id=s.quiz["id"], student_id=student_id, score=100.0)
    mcq, short = s.questions
    db.add("answers", attempt_id=attempt["id"], question_id=mcq["id"], response="1", score=1.0, needs_review=False)
    flagged = db.add(
        "answers", attempt_id=attempt["id"], question_id=short["id"], response="vague answer",
        score=1.0, ai_feedback="Unsure.", confidence=0.4, needs_review=True,
    )
    return s, attempt, flagged


def test_queue_lists_only_flagged_answers(client, db, login, seed):
    teacher = login("teacher")
    s, _, flagged = flagged_setup(db, seed, teacher)
    res = client.get(f"/courses/{s.course['id']}/review")
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 1
    item = items[0]
    assert item["answer_id"] == flagged["id"]
    assert item["student_name"] == "Ayesha Rahman"
    assert item["quiz_title"] == "Quiz"
    assert item["prompt"] == "Q2?"
    assert item["max_score"] == 2.0
    assert item["confidence"] == 0.4


def test_review_updates_answer_and_attempt_score(client, db, login, seed):
    teacher = login("teacher")
    s, attempt, flagged = flagged_setup(db, seed, teacher)
    res = client.post(f"/answers/{flagged['id']}/review", json={"score": 0.5, "feedback": "Missed the key term."})
    assert res.status_code == 200
    saved = [a for a in db.rows("answers") if a["id"] == flagged["id"]][0]
    assert saved["score"] == 0.5
    assert saved["needs_review"] is False
    assert saved["confidence"] == 1.0
    assert "Teacher: Missed the key term." in saved["ai_feedback"]
    assert db.rows("attempts")[0]["score"] == 66.7
    assert client.get(f"/courses/{s.course['id']}/review").json() == []


def test_score_must_be_between_zero_and_one(client, db, login, seed):
    teacher = login("teacher")
    _, _, flagged = flagged_setup(db, seed, teacher)
    assert client.post(f"/answers/{flagged['id']}/review", json={"score": 1.5}).status_code == 422
    assert client.post(f"/answers/{flagged['id']}/review", json={"score": -0.1}).status_code == 422


def test_other_teachers_cannot_review(client, db, login, seed):
    owner = login("teacher")
    s, _, flagged = flagged_setup(db, seed, owner)
    login("teacher")
    assert client.get(f"/courses/{s.course['id']}/review").status_code == 404
    assert client.post(f"/answers/{flagged['id']}/review", json={"score": 1}).status_code == 404


def test_students_cannot_use_the_review_queue(client, db, login, seed):
    owner = login("teacher")
    s, _, flagged = flagged_setup(db, seed, owner)
    login("student")
    assert client.get(f"/courses/{s.course['id']}/review").status_code == 403
    assert client.post(f"/answers/{flagged['id']}/review", json={"score": 1}).status_code == 403


def test_unknown_answer_is_404(client, login):
    login("teacher")
    assert client.post(f"/answers/{uuid.uuid4()}/review", json={"score": 1}).status_code == 404
'''.lstrip("\n"))

# ------------------------------------------------------------ frontend
put("frontend/app/student/courses/[courseId]/page.tsx", r'''
'use client';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import { apiJson } from '@/lib/api';

type Quiz = { id: string; title: string; question_count: number; submitted: boolean; score: number | null };
type Data = { course: { code: string; title: string } | null; quizzes: Quiz[] };

export default function StudentCourse() {
  const { courseId } = useParams<{ courseId: string }>();
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    apiJson<Data>(`/student/courses/${courseId}/quizzes`)
      .then(setData)
      .catch((e) => setError((e as Error).message));
  }, [courseId]);

  return (
    <main className="graph-paper min-h-screen p-10 text-slate-900">
      <Link href="/student" className="font-bold text-sky-600 underline">
        ← My courses
      </Link>
      <h1 className="mt-4 text-4xl font-extrabold">
        <span className="text-pink-500">Class</span>
        <span className="text-sky-500">Pulse</span>
      </h1>
      {data?.course && (
        <p className="mb-6 text-xl font-bold">
          {data.course.code}: {data.course.title}
        </p>
      )}
      {error && <p className="mt-4 rounded-lg bg-rose-100 p-3 font-medium text-rose-700">{error}</p>}
      {!data && !error && <p className="text-slate-600">Loading...</p>}
      {data && data.quizzes.length === 0 && (
        <p className="text-slate-600">No quizzes are published for this course yet.</p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {data?.quizzes.map((q) => (
          <div key={q.id} className="rounded-2xl border-2 border-violet-400 bg-white/80 p-5 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
            <p className="text-xl font-extrabold">{q.title}</p>
            <p className="text-slate-600">{q.question_count} questions</p>
            {q.submitted ? (
              <p className="mt-3 inline-block rounded-full bg-emerald-200 px-4 py-1 font-bold text-emerald-800">
                Submitted{q.score !== null ? `: ${q.score}%` : ''}
              </p>
            ) : (
              <Link
                href={`/quizzes/${q.id}/take`}
                className="mt-3 inline-block rounded-full border-2 border-violet-600 bg-violet-500 px-5 py-2 font-bold text-white"
              >
                Take quiz
              </Link>
            )}
          </div>
        ))}
      </div>
    </main>
  );
}
'''.lstrip("\n"))

put("frontend/app/courses/[courseId]/review/page.tsx", r'''
'use client';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import { apiJson, jsonHeaders } from '@/lib/api';

type Item = {
  answer_id: string;
  quiz_title: string;
  student_name: string;
  prompt: string;
  rubric: { expected_points?: string[]; max_score?: number } | null;
  response: string | null;
  ai_score: number;
  max_score: number;
  ai_feedback: string | null;
  confidence: number | null;
};

function ReviewCard({ item, onDone }: { item: Item; onDone: () => void }) {
  const [pct, setPct] = useState(String(Math.round(item.ai_score * 100)));
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function save() {
    const value = Number(pct);
    if (!Number.isFinite(value) || value < 0 || value > 100) {
      setError('Enter a score from 0 to 100.');
      return;
    }
    setError('');
    setBusy(true);
    try {
      await apiJson(`/answers/${item.answer_id}/review`, {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify({ score: value / 100, feedback: note.trim() || null }),
      });
      onDone();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <div className="rounded-2xl border-2 border-pink-400 bg-white/80 p-5 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
      <p className="text-sm font-bold text-pink-700">
        {item.student_name} · {item.quiz_title}
      </p>
      <p className="mt-1 text-lg font-extrabold">{item.prompt}</p>
      {item.rubric?.expected_points && (
        <p className="mt-1 text-sm text-slate-600">Rubric: {item.rubric.expected_points.join('; ')}</p>
      )}
      <p className="mt-3 rounded-xl bg-slate-100 p-3">{item.response || '(no answer)'}</p>
      <p className="mt-2 text-sm text-slate-700">
        AI gave {(item.ai_score * item.max_score).toFixed(1)} / {item.max_score}
        {item.confidence !== null && ` with confidence ${Math.round(item.confidence * 100)}%`}. {item.ai_feedback}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <label className="font-bold">
          Score (%)
          <input
            type="number"
            min={0}
            max={100}
            value={pct}
            onChange={(e) => setPct(e.target.value)}
            className="ml-2 w-24 rounded-xl border-2 border-violet-300 bg-white px-3 py-1"
          />
        </label>
        <input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Optional note to the student"
          className="min-w-48 flex-1 rounded-xl border-2 border-violet-300 bg-white px-3 py-1"
        />
        <button
          onClick={save}
          disabled={busy}
          className="rounded-full border-2 border-violet-600 bg-violet-500 px-5 py-1 font-bold text-white disabled:opacity-50"
        >
          {busy ? '...' : 'Save grade'}
        </button>
      </div>
      {error && <p className="mt-2 rounded-lg bg-rose-100 p-2 font-medium text-rose-700">{error}</p>}
    </div>
  );
}

export default function ReviewQueue() {
  const { courseId } = useParams<{ courseId: string }>();
  const [items, setItems] = useState<Item[] | null>(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setItems(await apiJson<Item[]>(`/courses/${courseId}/review`));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [courseId]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <main className="graph-paper min-h-screen p-10 text-slate-900">
      <Link href={`/teacher/courses/${courseId}`} className="font-bold text-sky-600 underline">
        ← Back to course
      </Link>
      <h1 className="mb-6 mt-4 text-4xl font-extrabold">Answers needing your review</h1>
      {error && <p className="rounded-lg bg-rose-100 p-3 font-medium text-rose-700">{error}</p>}
      {items === null && !error && <p className="text-slate-600">Loading...</p>}
      {items?.length === 0 && (
        <p className="rounded-2xl border-2 border-emerald-400 bg-white/80 p-5 font-bold">
          Nothing to review. The AI was confident about every answer.
        </p>
      )}
      <div className="flex flex-col gap-4">
        {items?.map((item) => (
          <ReviewCard key={item.answer_id} item={item} onDone={load} />
        ))}
      </div>
    </main>
  );
}
'''.lstrip("\n"))

print()
if FAILS:
    print("FINISHED WITH PROBLEMS, paste this whole output to Claude:")
    for f in FAILS:
        print("  -", f)
else:
    print("All patches applied. Originals are saved in .apply_backup/")