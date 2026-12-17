import logging
from uuid import uuid4

from .ai import AIError, generate_json
from .concepts import CONCEPT_PROMPT, RawConceptList, build_slide_text, clean_concepts
from .supabase_client import get_admin_client

log = logging.getLogger("classpulse.pipeline")


def run_concept_extraction(deck_id: str) -> None:
    admin = get_admin_client()
    try:
        rows = admin.table("decks").select("slide_text").eq("id", deck_id).limit(1).execute().data
        slides = (rows[0]["slide_text"] if rows else None) or []
        text = build_slide_text(slides)
        if not text:
            raise AIError("This deck has no readable text.")

        result = generate_json(CONCEPT_PROMPT.replace("__SLIDES__", text), RawConceptList)
        concepts = clean_concepts(result.concepts)
        if len(concepts) < 2:
            raise AIError("The AI found too few concepts. Please try again.")

        admin.table("concepts").delete().eq("deck_id", deck_id).execute()
        ids = [str(uuid4()) for _ in concepts]
        admin.table("concepts").insert(
            [{"id": ids[i], "deck_id": deck_id, "name": c["name"], "summary": c["summary"]} for i, c in enumerate(concepts)]
        ).execute()

        edges = [
            {"concept_id": ids[i], "prereq_id": ids[j]}
            for i, c in enumerate(concepts)
            for j in c["prereq_idx"]
        ]
        if edges:
            try:
                admin.table("concept_prereqs").insert(edges).execute()
            except Exception:
                admin.table("concepts").delete().eq("deck_id", deck_id).execute()
                raise

        admin.table("decks").update(
            {"status": "uploaded", "error_message": None, "processing_started_at": None}
        ).eq("id", deck_id).execute()
    except Exception as e:
        log.exception("Concept extraction failed for deck %s", deck_id)
        message = str(e) if isinstance(e, AIError) else "Something went wrong while extracting concepts."
        admin.table("decks").update(
            {"status": "failed", "error_message": message[:300], "processing_started_at": None}
        ).eq("id", deck_id).execute()

from .quiz_gen import generate_and_validate_quiz


def run_quiz_generation(deck_id: str) -> None:
    admin = get_admin_client()
    try:
        deck_rows = (
            admin.table("decks")
            .select("slide_text")
            .eq("id", deck_id)
            .limit(1)
            .execute()
            .data
        )
        slides = (deck_rows[0]["slide_text"] if deck_rows else None) or []
        slide_text = build_slide_text(slides)
        if not slide_text:
            raise AIError("This deck has no readable text.")

        concepts = (
            admin.table("concepts")
            .select("id, name, summary")
            .eq("deck_id", deck_id)
            .execute()
            .data
            or []
        )
        if len(concepts) < 2:
            raise AIError("Extract concepts first before generating quizzes.")

        # Split concepts into 4-5 quiz groups (BR2)
        num_quizzes = min(5, max(2, len(concepts) // 2))
        chunk_size = max(1, (len(concepts) + num_quizzes - 1) // num_quizzes)
        groups = [
            concepts[i : i + chunk_size] for i in range(0, len(concepts), chunk_size)
        ][:5]

        # Clear old draft quizzes for this deck if re-generating
        admin.table("quizzes").delete().eq("deck_id", deck_id).eq(
            "status", "draft"
        ).execute()

        created_count = 0
        for idx, group in enumerate(groups, start=1):
            title, valid_questions = generate_and_validate_quiz(group, slide_text)
            if not valid_questions:
                continue

            quiz_id = str(uuid4())
            admin.table("quizzes").insert(
                {
                    "id": quiz_id,
                    "deck_id": deck_id,
                    "title": title or f"Quiz Set {idx}",
                    "status": "draft",
                }
            ).execute()

            question_rows = [
                {**q, "quiz_id": quiz_id, "position": pos}
                for pos, q in enumerate(valid_questions)
            ]
            admin.table("questions").insert(question_rows).execute()
            created_count += 1

        if created_count == 0:
            raise AIError("No valid questions passed validation. Please try again.")

        admin.table("decks").update(
            {
                "status": "quizzes_ready",
                "error_message": None,
                "processing_started_at": None,
            }
        ).eq("id", deck_id).execute()

    except Exception as e:
        log.exception("Quiz generation failed for deck %s", deck_id)
        message = (
            str(e)
            if isinstance(e, AIError)
            else "Something went wrong while generating quizzes."
        )
        admin.table("decks").update(
            {
                "status": "failed",
                "error_message": message[:300],
                "processing_started_at": None,
            }
        ).eq("id", deck_id).execute()