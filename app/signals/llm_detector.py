"""
Signal 1: LLM-Based Detection (Groq / llama-3.3-70b-versatile)

What it measures: Semantic and stylistic coherence assessed holistically by a large
language model. The LLM reads the submission and estimates the probability it was
written by an AI, looking for patterns like overly uniform structure, generic hedge
language, absence of personal voice, and the lack of small imperfections that
characterize human writing. This is a semantic signal — it captures the meaning and
feel of the text, not just surface statistics.

What it misses: Skilled editing of AI output can fool the holistic assessment. Highly
polished human writing may score as AI-like because it shares surface characteristics
with generated text. Introduces a network dependency — offline use not supported.

Score: 0.0 = strongly human, 1.0 = strongly AI
"""

import json
import os
import re
from pathlib import Path


def _load_groq_key() -> str | None:
    """Read GROQ_API_KEY from environment or directly from the .env file."""
    key = os.getenv("GROQ_API_KEY", "")
    if key and key != "your_groq_api_key_here":
        return key

    env_file = Path(__file__).resolve().parent.parent.parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.upper().startswith("GROQ_API_KEY"):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
                if key and key != "your_groq_api_key_here":
                    return key
    return None


def _get_client():
    from groq import Groq
    api_key = _load_groq_key()
    if not api_key:
        raise ValueError("GROQ_API_KEY not found in environment or .env file.")
    return Groq(api_key=api_key)


def _parse_score(raw: str) -> float:
    """
    Extract ai_probability from LLM response.
    Handles plain JSON and responses wrapped in markdown code fences.
    """
    # Strip markdown code fences if present (```json ... ``` or ``` ... ```)
    cleaned = re.sub(r"```(?:json)?\s*", "", raw).strip()
    cleaned = cleaned.replace("```", "").strip()

    result = json.loads(cleaned)
    return float(result["ai_probability"])


_SYSTEM_PROMPT = """You are an AI content detection expert. Analyze the text and estimate
the probability it was written by an AI rather than a human.

Look for:
- Unusually uniform sentence structure and length
- Generic, hedge-heavy phrasing with no personal voice
- Absence of typos, contractions, or informal language where expected
- Overly balanced paragraph structure
- Lack of specific personal detail or opinion

Respond with ONLY a valid JSON object — no extra text, no markdown:
{"ai_probability": <float 0.0 to 1.0>, "reasoning": "<one concise sentence>"}"""


def calculate_llm_score(text: str) -> float:
    """Return AI probability (0–1) from Groq LLM assessment."""
    if not text or len(text.split()) < 5:
        return 0.5

    try:
        client = _get_client()
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": f"Analyze this text:\n\n{text}"},
            ],
            temperature=0.1,
            max_tokens=120,
        )
        raw = response.choices[0].message.content.strip()
        score = _parse_score(raw)
        return round(max(0.0, min(1.0, score)), 4)

    except json.JSONDecodeError as e:
        raw_preview = locals().get("raw", "")[:200]
        print(f"[llm_detector] JSON parse failed: {e} | raw response: {raw_preview!r}")
        return 0.5

    except Exception as e:
        print(f"[llm_detector] Groq call failed: {type(e).__name__}: {e}")
        return 0.5
