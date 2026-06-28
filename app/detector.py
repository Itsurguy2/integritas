"""
Multi-signal detection pipeline.

Combines three independent signals into a weighted ai_probability score and derives
a confidence score from how much the signals agree with each other.

Signals and weights:
  llm_score    : 0.50  — Groq LLaMA assessment; strongest single signal
  burstiness   : 0.35  — sentence length variance; robust for mid-length prose
  vocabulary   : 0.15  — type-token ratio; noisiest, length-dependent

Confidence formula:
  signal_std = stdev([llm_score, burstiness_score, vocabulary_score])
  confidence = clamp(1.0 - signal_std * 2.5, 0.0, 1.0)
  High std → signals disagree → low confidence.

Asymmetric thresholds (intentional):
  AI-Generated requires ai_probability > 0.72 — higher bar to prevent false accusations.
  Human-Written requires ai_probability < 0.35.
  Everything else → Uncertain.
"""

import statistics

from .signals.llm_detector import calculate_llm_score
from .signals.burstiness import calculate_burstiness_score
from .signals.vocabulary import calculate_vocabulary_score
from .labels import generate_transparency_label

_WEIGHTS = {
    "llm":        0.50,
    "burstiness": 0.35,
    "vocabulary": 0.15,
}

_AI_THRESHOLD         = 0.72
_HUMAN_THRESHOLD      = 0.35
_CONFIDENCE_THRESHOLD = 0.55


def analyze_content(text: str) -> dict:
    """
    Run the full detection pipeline and return a result dict.

    Keys: attribution_result, ai_probability, confidence_score,
          transparency_label, signal_scores
    """
    llm_score        = calculate_llm_score(text)
    burstiness_score = calculate_burstiness_score(text)
    vocabulary_score = calculate_vocabulary_score(text)

    ai_probability = (
        _WEIGHTS["llm"]        * llm_score
        + _WEIGHTS["burstiness"] * burstiness_score
        + _WEIGHTS["vocabulary"] * vocabulary_score
    )
    ai_probability = round(max(0.0, min(1.0, ai_probability)), 4)

    signal_std     = statistics.stdev([llm_score, burstiness_score, vocabulary_score])
    confidence_score = round(max(0.0, min(1.0, 1.0 - signal_std * 2.5)), 4)

    if ai_probability > _AI_THRESHOLD and confidence_score > _CONFIDENCE_THRESHOLD:
        attribution_result = "AI-Generated"
    elif ai_probability < _HUMAN_THRESHOLD and confidence_score > _CONFIDENCE_THRESHOLD:
        attribution_result = "Human-Written"
    else:
        attribution_result = "Uncertain"

    transparency_label = generate_transparency_label(
        attribution_result, ai_probability, confidence_score
    )

    return {
        "attribution_result": attribution_result,
        "ai_probability":     ai_probability,
        "confidence_score":   confidence_score,
        "transparency_label": transparency_label,
        "signal_scores": {
            "llm_score":        llm_score,
            "burstiness_score": burstiness_score,
            "vocabulary_score": vocabulary_score,
        },
    }
