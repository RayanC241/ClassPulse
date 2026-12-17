import logging
import re
import time
from typing import TypeVar

from openai import OpenAI
from pydantic import BaseModel

from .config import get_settings

log = logging.getLogger("classpulse.ai")
T = TypeVar("T", bound=BaseModel)

_client: OpenAI | None = None


class AIError(Exception):
    """An error whose message is safe to show to the teacher."""


def _get_client() -> OpenAI:
    global _client
    settings = get_settings()
    if not settings.groq_api_key:
        raise AIError("GROQ_API_KEY is not set in backend/.env")
    if _client is None:
        _client = OpenAI(
            base_url=settings.ai_base_url,
            api_key=settings.groq_api_key,
        )
    return _client


def _strip_fences(text: str) -> str:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    return re.sub(r"\s*```$", "", t)


def generate_json(
    prompt: str,
    model_cls: type[T],
    *,
    retries: int = 3,
    temperature: float = 0.2,
) -> T:
    """Ask Groq (OpenAI-compatible) for JSON, validate with Pydantic, retry up to `retries` times."""
    settings = get_settings()
    last: Exception | None = None
    for attempt in range(retries):
        try:
            resp = _get_client().chat.completions.create(
                model=settings.ai_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a precise JSON API. Return only valid JSON matching the requested schema.",
                    },
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=temperature,
            )
            raw = resp.choices[0].message.content or ""
            return model_cls.model_validate_json(_strip_fences(raw))
        except AIError:
            raise
        except Exception as e:
            last = e
            log.warning(
                "AI attempt %d/%d failed: %s: %s",
                attempt + 1,
                retries,
                type(e).__name__,
                e,
            )
            if attempt < retries - 1:
                time.sleep(2**attempt)
    raise AIError(
        f"The AI service failed after {retries} attempts ({type(last).__name__}). Try again in a minute."
    )