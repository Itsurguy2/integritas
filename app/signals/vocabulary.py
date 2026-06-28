"""
Signal 3: Vocabulary Richness (Type-Token Ratio)

What it measures: Lexical diversity — the proportion of unique words to total words
(TTR = unique / total). AI models favor common, "safe" vocabulary from training
distributions; human writers draw more idiosyncratically from their personal lexicon,
producing higher TTR. This is the weakest of the three signals and is weighted least.

What it misses: TTR is length-dependent — short texts always have high TTR regardless
of origin, making this unreliable under ~80 words. Technical writing (code tutorials,
medical notes) naturally repeats domain terms, inflating the AI score unfairly.
Texts under 20 words return a neutral 0.5.

Score: 0.0 = strongly human (high TTR), 1.0 = strongly AI (low TTR)
Calibration: TTR=0.40 → score=1.0, TTR=0.80 → score=0.0
"""

import re

_TTR_MIN = 0.40
_TTR_MAX = 0.80


def calculate_vocabulary_score(text: str) -> float:
    """Return AI probability (0–1) derived from type-token ratio."""
    words = re.findall(r"\b[a-z]+\b", text.lower())

    if len(words) < 20:
        return 0.5  # insufficient data

    ttr = len(set(words)) / len(words)
    ttr = max(_TTR_MIN, min(_TTR_MAX, ttr))

    # Lower TTR → more likely AI
    score = 1.0 - (ttr - _TTR_MIN) / (_TTR_MAX - _TTR_MIN)
    return round(max(0.0, min(1.0, score)), 4)
