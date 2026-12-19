import logging
from typing import Literal

from pydantic import BaseModel, Field

from .ai import generate_json

log = logging.getLogger("classpulse.quiz_gen")


# ── Pydantic Schemas (The Bouncer) ───────────────────────────────────────────

class GeneratedQuestion(BaseModel):
    concept_name: str
    kind: Literal["mcq", "short"]
    prompt: str
    options: list[str] | None = None
    correct_index: int | None = None
    rubric: dict | None = None  # e.g. {"expected_points": [...], "max_score": 2}
    explanation: str | None = None


class GeneratedQuiz(BaseModel):
    title: str
    questions: list[GeneratedQuestion]


class QuestionVerdict(BaseModel):
    index: int
    valid: bool
    reason: str = ""


class ValidationBatch(BaseModel):
    verdicts: list[QuestionVerdict]


# ── Prompts ──────────────────────────────────────────────────────────────────

GEN_QUIZ_PROMPT = """
You are an expert university instructor creating a quiz set from lecture slides.

Topic / Concept Focus:
__CONCEPTS__

Relevant Slide Excerpts:
__SLIDES__

Create exactly 4 questions for this quiz set:
- 3 multiple-choice questions ("kind": "mcq") with EXACTLY 4 options. Build the 3 wrong options from common student misconceptions. Set "correct_index" to 0, 1, 2, or 3.
- 1 short-answer question ("kind": "short") with "options": null, "correct_index": null, and "rubric": {"expected_points": ["point 1", "point 2"], "max_score": 2}.

Rules:
- Every question MUST be answerable strictly from the slides above.
- Give every question a brief "explanation" (1 to 2 sentences). For MCQs, say why the correct option is right and which misconception makes the most tempting wrong option wrong. For the short-answer question, give a one-sentence model answer.
- Every "concept_name" MUST exactly match one of the concept names listed above.

Return strictly valid JSON:
{
  "title": "Short descriptive quiz title",
  "questions": [
    {
      "concept_name": "Exact concept name",
      "kind": "mcq",
      "prompt": "...",
      "options": ["opt A", "opt B", "opt C", "opt D"],
      "correct_index": 0,
      "rubric": null,
      "explanation": "1-2 sentences"
    }
  ]
}
"""

VALIDATE_PROMPT = """
You are a strict exam reviewer. Check every question below against the lecture slides.

Slide Excerpts:
__SLIDES__

Questions to validate:
__QUESTIONS__

A question is VALID (true) ONLY if:
1. It is answerable strictly from the slides above.
2. For MCQs: it has exactly 4 options and EXACTLY ONE unambiguously correct answer matching correct_index.
3. For short-answer: it has a clear prompt and a non-empty rubric.

Return strictly valid JSON:
{
  "verdicts": [
    {"index": 0, "valid": true, "reason": ""},
    {"index": 1, "valid": false, "reason": "Two options could be correct"}
  ]
}
"""


# ── Core Helper ──────────────────────────────────────────────────────────────

def _passes_schema_rules(q: GeneratedQuestion) -> bool:
    """Fast programmatic check for BR3 before asking the AI validator."""
    if not q.prompt.strip():
        return False
    if q.kind == "mcq":
        return (
            isinstance(q.options, list)
            and len(q.options) == 4
            and all(isinstance(o, str) and o.strip() for o in q.options)
            and q.correct_index in (0, 1, 2, 3)
        )
    if q.kind == "short":
        return isinstance(q.rubric, dict) and bool(q.rubric.get("expected_points"))
    return False


def generate_and_validate_quiz(
    concepts: list[dict],
    slide_excerpt: str,
    max_regen_attempts: int = 2,
) -> tuple[str, list[dict]]:
    """
    Generate one quiz set, validate with a second AI pass,
    regenerate invalid questions up to `max_regen_attempts` times,
    and drop anything still invalid (BR5).
    """
    concept_lines = "\n".join(f"- {c['name']}: {c['summary']}" for c in concepts)
    concept_map = {c["name"].strip().lower(): c["id"] for c in concepts}

    # 1. Generate initial quiz batch
    prompt = GEN_QUIZ_PROMPT.replace("__CONCEPTS__", concept_lines).replace(
        "__SLIDES__", slide_excerpt[:6000]  # stay under Groq ~8k TPM free tier
    )
    quiz = generate_json(prompt, GeneratedQuiz, temperature=0.3)

    candidates = [q for q in quiz.questions if _passes_schema_rules(q)]
    valid_rows: list[dict] = []

    # 2. Validate + regenerate loop (up to 2 retries)
    for attempt in range(max_regen_attempts + 1):
        if not candidates:
            break

        q_json = "\n".join(
            f"[{i}] ({q.kind}) {q.prompt} | options={q.options} | correct_index={q.correct_index} | rubric={q.rubric}"
            for i, q in enumerate(candidates)
        )
        v_prompt = VALIDATE_PROMPT.replace("__SLIDES__", slide_excerpt[:6000]).replace(
            "__QUESTIONS__", q_json
        )
        verdicts = generate_json(v_prompt, ValidationBatch, temperature=0.0)
        verdict_map = {v.index: v for v in verdicts.verdicts}

        failed: list[GeneratedQuestion] = []
        for i, q in enumerate(candidates):
            v = verdict_map.get(i)
            concept_id = concept_map.get(q.concept_name.strip().lower())
            if not concept_id:
                concept_id = concepts[0]["id"]  # fallback to first concept in group

            if v and v.valid:
                valid_rows.append(
                    {
                        "concept_id": concept_id,
                        "kind": q.kind,
                        "prompt": q.prompt.strip(),
                        "options": q.options if q.kind == "mcq" else None,
                        "correct_index": q.correct_index if q.kind == "mcq" else None,
                        "rubric": q.rubric if q.kind == "short" else None,
                        "explanation": (q.explanation or "").strip() or None,
                    }
                )
            else:
                reason = v.reason if v else "Missing validator verdict"
                log.info("Question %d failed validation (attempt %d): %s", i, attempt, reason)
                failed.append(q)

        if not failed or attempt == max_regen_attempts:
            break

        # Regenerate replacement batch for the failed count
        regen_prompt = (
            prompt
            + f"\n\nNOTE: {len(failed)} previous question(s) failed validation. "
            "Generate strictly unambiguous questions answerable directly from the slides."
        )
        regen_quiz = generate_json(regen_prompt, GeneratedQuiz, temperature=0.2)
        candidates = [
            q for q in regen_quiz.questions[: len(failed)] if _passes_schema_rules(q)
        ]

    return quiz.title, valid_rows