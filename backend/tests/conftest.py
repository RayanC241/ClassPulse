import io
import re
import sys
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pymupdf
import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from app.auth import CurrentUser, get_current_user
from app.main import app

EMBED = re.compile(r"(\w+)\(([^()]*)\)")


def _now():
    return datetime.now(timezone.utc).isoformat()


DEFAULTS = {
    "courses": lambda: {"join_code": uuid.uuid4().hex[:6], "created_at": _now()},
    "decks": lambda: {
        "status": "uploaded", "empty_slides": 0, "error_message": None,
        "processing_started_at": None, "created_at": _now(),
    },
    "quizzes": lambda: {"status": "draft", "needs_attention": False, "created_at": _now()},
    "attempts": lambda: {"submitted_at": _now()},
    "answers": lambda: {"needs_review": False},
    "insights": lambda: {"created_at": _now()},
}
UNIQUE = {"enrollments": ("course_id", "student_id"), "attempts": ("quiz_id", "student_id")}


class Result:
    def __init__(self, data, count=None):
        self.data = data
        self.count = count


class FakeBucket:
    def __init__(self, files, bucket):
        self.files, self.bucket = files, bucket

    def upload(self, path, data, file_options=None):
        self.files[(self.bucket, path)] = data

    def remove(self, paths):
        for p in paths:
            self.files.pop((self.bucket, p), None)

    def create_signed_url(self, path, expires):
        return {"signedURL": f"https://files.test/{path}"}


class FakeStorage:
    def __init__(self):
        self.files = {}

    def from_(self, bucket):
        return FakeBucket(self.files, bucket)


class FakeQuery:
    def __init__(self, db, table):
        self.db, self.table = db, table
        self.op, self.payload = "select", None
        self.filters, self._limit, self._order, self._single = [], None, None, False
        self.cols, self.embeds, self.want_count = None, [], False

    def select(self, *args, **kwargs):
        if kwargs.get("count"):
            self.want_count = True
        spec = args[0] if args and isinstance(args[0], str) else "*"
        self.embeds = EMBED.findall(spec)
        plain = EMBED.sub("", spec)
        cols = {c.strip() for c in plain.split(",") if c.strip()}
        self.cols = cols if cols and "*" not in cols else None
        return self

    def insert(self, payload):
        self.op, self.payload = "insert", payload
        return self

    def update(self, payload):
        self.op, self.payload = "update", payload
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, col, val):
        self.filters.append(lambda r: str(r.get(col)) == str(val))
        return self

    def in_(self, col, vals):
        wanted = {str(v) for v in vals}
        self.filters.append(lambda r: str(r.get(col)) in wanted)
        return self

    def limit(self, n):
        self._limit = n
        return self

    def order(self, col, desc=False):
        self._order = (col, desc)
        return self

    def single(self):
        self._single = True
        return self

    @staticmethod
    def _project(row, spec):
        cols = {c.strip() for c in spec.split(",") if c.strip()}
        if not cols or "*" in cols:
            return dict(row)
        return {k: v for k, v in row.items() if k in cols}

    def _embed(self, row, name, spec):
        spec = spec.strip()
        parent_fk = name[:-1] + "_id"
        if parent_fk in row:
            parents = [p for p in self.db.rows(name) if str(p["id"]) == str(row[parent_fk])]
            return self._project(parents[0], spec) if parents else None
        child_fk = ("quiz" if self.table == "quizzes" else self.table[:-1]) + "_id"
        children = [c for c in self.db.rows(name) if str(c.get(child_fk)) == str(row["id"])]
        if spec == "count":
            return [{"count": len(children)}]
        return [self._project(c, spec) for c in children]

    def execute(self):
        rows = self.db.tables.setdefault(self.table, [])
        matched = [r for r in rows if all(f(r) for f in self.filters)]
        if self.op == "select":
            out = list(matched)
            if self._order:
                col, desc = self._order
                out.sort(key=lambda r: (r.get(col) is None, r.get(col)), reverse=desc)
            if self._limit is not None:
                out = out[: self._limit]
            shaped = []
            for r in out:
                row = {k: v for k, v in r.items() if k in self.cols} if self.cols else dict(r)
                for name, spec in self.embeds:
                    row[name] = self._embed(r, name, spec)
                shaped.append(row)
            data = (shaped[0] if shaped else None) if self._single else shaped
            return Result(data, count=len(matched) if self.want_count else None)
        if self.op == "insert":
            items = self.payload if isinstance(self.payload, list) else [self.payload]
            created = []
            for item in items:
                row = {"id": str(uuid.uuid4())}
                row.update(DEFAULTS.get(self.table, lambda: {})())
                row.update(item)
                keys = UNIQUE.get(self.table)
                if keys and any(all(str(r.get(k)) == str(row.get(k)) for k in keys) for r in rows):
                    raise Exception("duplicate key value violates unique constraint")
                rows.append(row)
                created.append(dict(row))
            return Result(created)
        if self.op == "update":
            for r in matched:
                r.update(self.payload)
            return Result([dict(r) for r in matched])
        self.db.tables[self.table] = [r for r in rows if not any(r is m for m in matched)]
        return Result([dict(r) for r in matched])


class FakeDB:
    def __init__(self):
        self.tables = {}
        self.storage = FakeStorage()

    def table(self, name):
        return FakeQuery(self, name)

    def add(self, table, **row):
        return self.table(table).insert(row).execute().data[0]

    def rows(self, table):
        return self.tables.get(table, [])


@pytest.fixture
def db(monkeypatch):
    fake = FakeDB()
    for name, mod in list(sys.modules.items()):
        if name.startswith("app") and mod is not None and hasattr(mod, "get_admin_client"):
            monkeypatch.setattr(mod, "get_admin_client", lambda: fake)
    return fake


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def login(client):
    def _login(role="teacher", name="Test User"):
        user = CurrentUser(id=str(uuid.uuid4()), email=f"{role}@test.dev", role=role, full_name=name)
        app.dependency_overrides[get_current_user] = lambda: user
        return user
    return _login


@pytest.fixture
def seed(db):
    def _seed(teacher_id=None, status="published", questions=None, enrolled=None):
        course = db.add("courses", teacher_id=teacher_id or str(uuid.uuid4()), code="C1", title="Course")
        deck = db.add("decks", course_id=course["id"], title="Deck")
        concept = db.add("concepts", deck_id=deck["id"], name="Keys", summary="s")
        quiz = db.add("quizzes", deck_id=deck["id"], title="Quiz", status=status)
        specs = [{"kind": "mcq"}, {"kind": "mcq"}] if questions is None else questions
        made = []
        for i, spec in enumerate(specs, 1):
            row = {"quiz_id": quiz["id"], "concept_id": concept["id"], "position": i, "prompt": f"Q{i}?"}
            if spec["kind"] == "mcq":
                row.update(kind="mcq", options=["a", "b", "c", "d"], correct_index=1, rubric=None)
            else:
                row.update(
                    kind="short", options=None, correct_index=None,
                    rubric={"expected_points": ["x", "y"], "max_score": 2},
                )
            row.update(spec)
            made.append(db.add("questions", **row))
        if enrolled is not None:
            db.add("enrollments", course_id=course["id"], student_id=enrolled.id)
        return SimpleNamespace(course=course, deck=deck, concept=concept, quiz=quiz, questions=made)
    return _seed


@pytest.fixture
def make_pdf():
    def _make(texts):
        doc = pymupdf.open()
        for t in texts:
            page = doc.new_page()
            if t:
                page.insert_text((72, 72), t)
        data = doc.tobytes()
        doc.close()
        return data
    return _make


@pytest.fixture
def make_pptx():
    def _make(texts):
        prs = Presentation()
        for t in texts:
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = t
            slide.placeholders[1].text = "Body of " + t
        buf = io.BytesIO()
        prs.save(buf)
        return buf.getvalue()
    return _make
