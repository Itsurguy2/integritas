"""
Generates plain-language transparency labels based on attribution result and confidence.

Label variants (also documented in planning.md):
  - High-confidence AI
  - High-confidence Human
  - Uncertain leaning AI (low confidence or borderline probability)
  - Uncertain leaning Human (low confidence or borderline probability)
  - Uncertain no clear lean
"""

_HIGH_CONFIDENCE_AI = (
    "This content was likely written by AI. Our analysis found highly predictable "
    "word choices and unusually consistent sentence structure - two patterns that appear "
    "together frequently in AI-generated text. Confidence: high."
)

_HIGH_CONFIDENCE_HUMAN = (
    "This content was likely written by a person. Our analysis found natural variation "
    "in sentence structure and word choice that is harder to replicate with current AI "
    "writing tools. Confidence: high."
)

_LOW_CONFIDENCE_AI = (
    "This content shows some patterns associated with AI-generated text - such as "
    "predictable phrasing or even sentence lengths - but our signals gave mixed results. "
    "We lean toward AI-generated, but this result is not definitive. Confidence: low."
)

_LOW_CONFIDENCE_HUMAN = (
    "This content shows some patterns associated with human writing, but our signals "
    "gave mixed results. We lean toward human-written, but this result is not definitive. "
    "Confidence: low."
)

_UNCERTAIN = (
    "Our analysis returned mixed signals on this content. Some patterns suggest "
    "AI-generated text, while others are more consistent with human writing. "
    "We are not confident enough to make a clear determination. "
    "A human reviewer would be needed to make a final call."
)

HIGH_CONFIDENCE_THRESHOLD = 0.55


def generate_transparency_label(
    attribution_result: str,
    ai_probability: float,
    confidence_score: float,
) -> str:
    high_conf = confidence_score >= HIGH_CONFIDENCE_THRESHOLD

    if attribution_result == "AI-Generated" and high_conf:
        return _HIGH_CONFIDENCE_AI

    if attribution_result == "Human-Written" and high_conf:
        return _HIGH_CONFIDENCE_HUMAN

    if attribution_result == "Uncertain" or not high_conf:
        if ai_probability > 0.50:
            return _LOW_CONFIDENCE_AI
        if ai_probability < 0.50:
            return _LOW_CONFIDENCE_HUMAN
        return _UNCERTAIN

    return _UNCERTAIN
