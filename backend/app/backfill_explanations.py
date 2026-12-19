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
