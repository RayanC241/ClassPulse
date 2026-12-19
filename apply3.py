#!/usr/bin/env python3
"""ClassPulse patch script 3. Run from the project root: python apply3.py"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKUP = ROOT / ".apply_backup" / ("c-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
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
MCQ_HELPER = '''def _mcq_feedback(q: dict, is_correct: bool, chosen) -> str:
    options = q.get("options") or []
    idx = q.get("correct_index")
    right = options[idx] if isinstance(idx, int) and 0 <= idx < len(options) else None
    expl = (q.get("explanation") or "").strip()
    if is_correct:
        head = "Correct!"
    elif chosen is None:
        head = "No answer selected."
    else:
        head = "Incorrect."
    if not is_correct and right:
        head += f" The correct answer is: {right}."
    return f"{head} {expl}".strip()


'''
RESP_ANCHOR = "def _response_text(kind: str, sub) -> str:\n"

patch("backend/app/routers/attempts.py", [
    ("MCQ feedback helper", RESP_ANCHOR, MCQ_HELPER + RESP_ANCHOR),
    (
        "load explanations with the questions",
        '.select("id, kind, prompt, options, correct_index, rubric, position")',
        '.select("id, kind, prompt, options, correct_index, rubric, position, explanation")',
    ),
    (
        "use explanation in MCQ feedback",
        '"feedback": "Correct!" if is_correct else "Incorrect.",',
        '"feedback": _mcq_feedback(q, is_correct, chosen),',
    ),
])

patch("backend/app/quiz_gen.py", [
    (
        "explanation field on generated questions",
        '    rubric: dict | None = None  # e.g. {"expected_points": [...], "max_score": 2}\n',
        '    rubric: dict | None = None  # e.g. {"expected_points": [...], "max_score": 2}\n'
        "    explanation: str | None = None\n",
    ),
    (
        "ask the AI for explanations",
        "- Every question MUST be answerable strictly from the slides above.\n",
        "- Every question MUST be answerable strictly from the slides above.\n"
        '- Give every question a brief "explanation" (1 to 2 sentences). For MCQs, say why the correct option is right '
        "and which misconception makes the most tempting wrong option wrong. For the short-answer question, give a "
        "one-sentence model answer.\n",
    ),
    (
        "explanation in the JSON example",
        '      "rubric": null\n    }\n',
        '      "rubric": null,\n      "explanation": "1-2 sentences"\n    }\n',
    ),
    (
        "keep the explanation when saving rows",
        '                        "rubric": q.rubric if q.kind == "short" else None,\n',
        '                        "rubric": q.rubric if q.kind == "short" else None,\n'
        '                        "explanation": (q.explanation or "").strip() or None,\n',
    ),
])

patch("backend/app/main.py", [(
    "register the submissions router",
    "app.include_router(review.router)\n",
    "app.include_router(review.router)\n"
    "from .routers import submissions\n"
    "app.include_router(submissions.router)\n",
)])

patch("frontend/components/DeckActions.tsx", [(
    "Results link on published quizzes",
    "                  Review\n                </Link>\n",
    "                  Review\n                </Link>\n"
    "                {q.status === 'published' && (\n"
    "                  <Link href={`/quizzes/${q.id}/submissions`} className=\"font-bold text-pink-600 underline\">\n"
    "                    Results\n"
    "                  </Link>\n"
    "                )}\n",
)])


def check_pipeline():
    rel = "backend/app/pipeline.py"
    path = ROOT / rel
    print(rel + " (check only)")
    if not path.exists():
        print("  FAIL  file not found")
        FAILS.append(rel)
        return
    text, _ = read(path)
    lines = text.split("\n")
    hits = [i for i, line in enumerate(lines) if "question_rows" in line]
    if not hits:
        print("  WARN  could not find question_rows")
        FAILS.append(rel + ": question_rows")
        return
    start, end = max(0, hits[0] - 2), min(len(lines), hits[0] + 20)
    block = "\n".join(lines[start:end])
    for line in lines[start:end]:
        print("    | " + line)
    if "explanation" in block or "**" in block:
        print("  ok    extra question fields look like they are passed through")
    else:
        print("  WARN  the explanation may be dropped here. Paste the lines above to Claude.")
        FAILS.append(rel + ": explanation may not be saved")


check_pipeline()

print("new files")

put("backend/app/routers/submissions.py", r'''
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
'''.lstrip("\n"))

put("backend/app/backfill_explanations.py", r'''
"""Add AI explanations to multiple-choice questions that have none.

Run from the backend folder with the virtual environment active:
    python -m app.backfill_explanations
"""
import time

from pydantic import BaseModel

from .ai import AIError, generate_json
from .supabase_client import get_admin_client

BATCH = 8


class Item(BaseModel):
    index: int
    explanation: str


class Batch(BaseModel):
    explanations: list[Item]


PROMPT = """You are a university instructor. For each multiple-choice question below, write a brief explanation
(1 to 2 sentences) of why the correct option is right and, where useful, why the most tempting wrong option is wrong.
Use only the information in the question and its options.

__QUESTIONS__

Return strictly valid JSON:
{"explanations": [{"index": 0, "explanation": "..."}]}
"""


def main():
    admin = get_admin_client()
    rows = (
        admin.table("questions")
        .select("id, prompt, options, correct_index, explanation")
        .eq("kind", "mcq")
        .execute()
        .data
        or []
    )
    todo = [
        r
        for r in rows
        if not (r.get("explanation") or "").strip()
        and isinstance(r.get("options"), list)
        and isinstance(r.get("correct_index"), int)
    ]
    print(f"{len(todo)} multiple-choice questions need an explanation.")

    added = 0
    for start in range(0, len(todo), BATCH):
        chunk = todo[start : start + BATCH]
        lines = "\n".join(
            f"[{i}] {q['prompt']} | options={q['options']} | correct option number={q['correct_index']} (counting from 0)"
            for i, q in enumerate(chunk)
        )
        try:
            result = generate_json(PROMPT.replace("__QUESTIONS__", lines), Batch, temperature=0.2)
        except AIError as e:
            print("  skipped a batch:", e)
            continue
        for item in result.explanations:
            text = item.explanation.strip()
            if 0 <= item.index < len(chunk) and text:
                admin.table("questions").update({"explanation": text[:600]}).eq("id", chunk[item.index]["id"]).execute()
                added += 1
        print(f"  {min(start + BATCH, len(todo))}/{len(todo)}")
        time.sleep(2)
    print(f"Done. Added {added} explanations.")


if __name__ == "__main__":
    main()
'''.lstrip("\n"))

put("backend/tests/test_mcq_feedback.py", r'''
EXPL = {"kind": "mcq", "explanation": "Because B is the key."}


def submit(client, s, picks):
    answers = [
        {"question_id": q["id"], "selected_index": p}
        for q, p in zip(s.questions, picks)
        if p is not None
    ]
    return client.post(f"/student/quizzes/{s.quiz['id']}/submit", json={"answers": answers})


def test_correct_answer_shows_the_explanation(client, db, login, seed):
    student = login("student")
    s = seed(enrolled=student, questions=[EXPL])
    res = submit(client, s, [1])
    feedback = res.json()["results"][0]["feedback"]
    assert feedback.startswith("Correct!")
    assert "Because B is the key." in feedback
    assert db.rows("answers")[0]["ai_feedback"] == feedback


def test_wrong_answer_names_the_right_option_and_explains(client, login, seed):
    student = login("student")
    s = seed(enrolled=student, questions=[EXPL])
    feedback = submit(client, s, [0]).json()["results"][0]["feedback"]
    assert feedback.startswith("Incorrect.")
    assert "The correct answer is: b." in feedback
    assert "Because B is the key." in feedback


def test_unanswered_question_still_teaches(client, login, seed):
    student = login("student")
    s = seed(enrolled=student, questions=[EXPL])
    feedback = submit(client, s, [None]).json()["results"][0]["feedback"]
    assert feedback.startswith("No answer selected.")
    assert "The correct answer is: b." in feedback


def test_questions_without_a_stored_explanation_still_get_the_right_option(client, login, seed):
    student = login("student")
    s = seed(enrolled=student, questions=[{"kind": "mcq"}])
    feedback = submit(client, s, [0]).json()["results"][0]["feedback"]
    assert "The correct answer is: b." in feedback
    assert "None" not in feedback


def test_explanations_are_not_sent_before_submitting(client, login, seed):
    student = login("student")
    s = seed(enrolled=student, questions=[EXPL])
    res = client.get(f"/student/quizzes/{s.quiz['id']}")
    assert "Because B is the key." not in res.text
'''.lstrip("\n"))

put("backend/tests/test_submissions_api.py", r'''
import uuid


def make_attempt(db, s, name="Ayesha Rahman", picks=("1", "0")):
    student_id = str(uuid.uuid4())
    db.add("profiles", id=student_id, full_name=name, role="student")
    attempt = db.add("attempts", quiz_id=s.quiz["id"], student_id=student_id, score=50.0)
    for q, p in zip(s.questions, picks):
        db.add(
            "answers", attempt_id=attempt["id"], question_id=q["id"], response=p,
            score=1.0 if p == "1" else 0.0, ai_feedback="fb", confidence=1.0, needs_review=False,
        )
    return attempt


def test_teacher_sees_every_submission_with_name_and_score(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    make_attempt(db, s, "Ayesha Rahman")
    make_attempt(db, s, "Tanvir Ahmed")
    res = client.get(f"/quizzes/{s.quiz['id']}/submissions")
    assert res.status_code == 200
    body = res.json()
    assert body["quiz"]["title"] == "Quiz"
    assert sorted(r["student_name"] for r in body["submissions"]) == ["Ayesha Rahman", "Tanvir Ahmed"]
    assert all(r["score"] == 50.0 for r in body["submissions"])


def test_flagged_answers_are_counted(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    make_attempt(db, s)
    db.rows("answers")[0]["needs_review"] = True
    rows = client.get(f"/quizzes/{s.quiz['id']}/submissions").json()["submissions"]
    assert rows[0]["flagged_count"] == 1


def test_quiz_without_submissions_returns_an_empty_list(client, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    assert client.get(f"/quizzes/{s.quiz['id']}/submissions").json()["submissions"] == []


def test_detail_shows_what_the_student_picked_next_to_the_key(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    attempt = make_attempt(db, s, picks=("1", "0"))
    body = client.get(f"/attempts/{attempt['id']}").json()
    assert body["student_name"] == "Ayesha Rahman"
    first, second = body["answers"]
    assert first["student_answer"] == "b" and first["is_correct"] is True and first["points"] == 1.0
    assert second["student_answer"] == "a" and second["is_correct"] is False and second["points"] == 0.0
    assert second["correct_answer"] == "b"
    assert second["max_points"] == 1.0


def test_unanswered_mcq_shows_no_selection(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id)
    attempt = make_attempt(db, s, picks=("", ""))
    first = client.get(f"/attempts/{attempt['id']}").json()["answers"][0]
    assert first["student_answer"] is None
    assert first["is_correct"] is False


def test_short_answers_show_the_students_text_and_points(client, db, login, seed):
    teacher = login("teacher")
    s = seed(teacher_id=teacher.id, questions=[{"kind": "short"}])
    student_id = str(uuid.uuid4())
    attempt = db.add("attempts", quiz_id=s.quiz["id"], student_id=student_id, score=75.0)
    db.add(
        "answers", attempt_id=attempt["id"], question_id=s.questions[0]["id"], response="my essay",
        score=0.75, ai_feedback="Good", confidence=0.5, needs_review=True,
    )
    item = client.get(f"/attempts/{attempt['id']}").json()["answers"][0]
    assert item["student_answer"] == "my essay"
    assert item["points"] == 1.5 and item["max_points"] == 2.0
    assert item["needs_review"] is True


def test_other_teachers_cannot_see_submissions(client, db, login, seed):
    owner = login("teacher")
    s = seed(teacher_id=owner.id)
    attempt = make_attempt(db, s)
    login("teacher")
    assert client.get(f"/quizzes/{s.quiz['id']}/submissions").status_code == 404
    assert client.get(f"/attempts/{attempt['id']}").status_code == 404


def test_students_cannot_see_other_students_answers(client, db, login, seed):
    owner = login("teacher")
    s = seed(teacher_id=owner.id)
    attempt = make_attempt(db, s)
    login("student")
    assert client.get(f"/quizzes/{s.quiz['id']}/submissions").status_code == 403
    assert client.get(f"/attempts/{attempt['id']}").status_code == 403


def test_unknown_attempt_is_404(client, login):
    login("teacher")
    assert client.get(f"/attempts/{uuid.uuid4()}").status_code == 404
'''.lstrip("\n"))

put("frontend/app/quizzes/[quizId]/submissions/page.tsx", r'''
'use client';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import { apiJson } from '@/lib/api';

type Submission = {
  attempt_id: string;
  student_name: string;
  score: number | null;
  submitted_at: string | null;
  flagged_count: number;
};
type Listing = { quiz: { id: string; title: string }; submissions: Submission[] };
type AnswerRow = {
  position: number | null;
  kind: 'mcq' | 'short';
  prompt: string;
  options: string[] | null;
  correct_index: number | null;
  correct_answer: string | null;
  selected_index: number | null;
  student_answer: string | null;
  is_correct: boolean | null;
  points: number | null;
  max_points: number;
  ai_feedback: string | null;
  confidence: number | null;
  needs_review: boolean;
};
type Detail = { answers: AnswerRow[] };

function AnswerCard({ a, n }: { a: AnswerRow; n: number }) {
  const border =
    a.is_correct === true ? 'border-emerald-400' : a.is_correct === false ? 'border-rose-400' : 'border-violet-300';
  return (
    <div className={`rounded-xl border-2 ${border} bg-white p-4`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-extrabold">
          {n}. {a.prompt}
        </p>
        <span className="rounded-full bg-slate-100 px-3 py-1 text-sm font-bold">
          {a.points ?? 0} / {a.max_points}
        </span>
      </div>
      {a.kind === 'mcq' && a.options ? (
        <ul className="mt-2 grid gap-1">
          {a.options.map((o, i) => {
            const picked = i === a.selected_index;
            const right = i === a.correct_index;
            return (
              <li
                key={i}
                className={`rounded-lg px-3 py-1 ${
                  right ? 'bg-emerald-100 font-bold' : picked ? 'bg-rose-100 font-bold' : 'bg-slate-50'
                }`}
              >
                {o}
                {picked && ' (student chose this)'}
                {right && ' (correct)'}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="mt-2 rounded-lg bg-slate-100 p-3">{a.student_answer || '(no answer)'}</p>
      )}
      {a.kind === 'mcq' && a.selected_index === null && (
        <p className="mt-1 text-sm font-bold text-rose-700">The student left this question blank.</p>
      )}
      {a.ai_feedback && (
        <p className="mt-2 rounded-lg bg-sky-50 p-2 text-sm">
          <b>Feedback:</b> {a.ai_feedback}
          {a.confidence !== null && a.kind === 'short' && ` (AI confidence ${Math.round(a.confidence * 100)}%)`}
        </p>
      )}
      {a.needs_review && (
        <p className="mt-1 text-sm font-bold text-pink-700">Flagged for teacher review</p>
      )}
    </div>
  );
}

export default function Submissions() {
  const { quizId } = useParams<{ quizId: string }>();
  const [data, setData] = useState<Listing | null>(null);
  const [error, setError] = useState('');
  const [openId, setOpenId] = useState('');
  const [details, setDetails] = useState<Record<string, Detail>>({});

  useEffect(() => {
    apiJson<Listing>(`/quizzes/${quizId}/submissions`)
      .then(setData)
      .catch((e) => setError((e as Error).message));
  }, [quizId]);

  async function toggle(id: string) {
    if (openId === id) {
      setOpenId('');
      return;
    }
    setOpenId(id);
    if (!details[id]) {
      try {
        const d = await apiJson<Detail>(`/attempts/${id}`);
        setDetails((prev) => ({ ...prev, [id]: d }));
      } catch (e) {
        setError((e as Error).message);
      }
    }
  }

  return (
    <main className="graph-paper min-h-screen p-10 text-slate-900">
      <Link href="/teacher" className="font-bold text-sky-600 underline">
        ← Back to courses
      </Link>
      <h1 className="mb-1 mt-4 text-4xl font-extrabold">Student results</h1>
      {data && <p className="mb-6 text-xl font-bold">{data.quiz.title}</p>}
      {error && <p className="mb-4 rounded-lg bg-rose-100 p-3 font-medium text-rose-700">{error}</p>}
      {!data && !error && <p className="text-slate-600">Loading...</p>}
      {data && data.submissions.length === 0 && (
        <p className="rounded-2xl border-2 border-sky-400 bg-white/80 p-5 font-bold">
          No student has submitted this quiz yet.
        </p>
      )}
      <div className="flex flex-col gap-3">
        {data?.submissions.map((s) => (
          <div
            key={s.attempt_id}
            className="rounded-2xl border-2 border-violet-400 bg-white/80 p-4 shadow-[4px_4px_0_rgba(0,0,0,0.12)]"
          >
            <button onClick={() => toggle(s.attempt_id)} className="flex w-full flex-wrap items-center justify-between gap-3 text-left">
              <span className="text-lg font-extrabold">{s.student_name}</span>
              <span className="flex items-center gap-3">
                {s.flagged_count > 0 && (
                  <span className="rounded-full bg-pink-200 px-3 py-1 text-sm font-bold text-pink-800">
                    {s.flagged_count} to review
                  </span>
                )}
                <span className="rounded-full bg-emerald-200 px-3 py-1 font-bold text-emerald-800">
                  {s.score ?? 0}%
                </span>
                <span className="font-bold text-sky-600 underline">{openId === s.attempt_id ? 'Hide' : 'View answers'}</span>
              </span>
            </button>
            {openId === s.attempt_id && (
              <div className="mt-3 flex flex-col gap-3">
                {!details[s.attempt_id] && <p className="text-slate-600">Loading...</p>}
                {details[s.attempt_id]?.answers.map((a, i) => (
                  <AnswerCard key={i} a={a} n={i + 1} />
                ))}
              </div>
            )}
          </div>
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