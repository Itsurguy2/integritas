"""
Signal 2: Sentence Length Burstiness

What it measures: Variance in sentence length across the submission, expressed as the
coefficient of variation (CV = std / mean of word counts per sentence). Human writers
naturally vary sentence length in irregular bursts. AI writing tools produce
metronomically even sentences, resulting in a low CV.

What it misses: Formal academic writing and legal documents by humans also tend toward
uniform sentence lengths, causing false AI classifications. Poetry or stream-of-
consciousness writing may have extreme variance, causing false human classifications.
Texts with fewer than 3 sentences return a neutral 0.5.

Score: 0.0 = strongly human (high CV), 1.0 = strongly AI (low CV)
Calibration: CV=0.10 → score=1.0, CV=0.70 → score=0.0
"""

import statistics

_CV_MIN = 0.10
_CV_MAX = 0.70


def _sentence_tokenize(text: str) -> list[str]:
    try:
        import nltk
        nltk.download("punkt", quiet=True)
        nltk.download("punkt_tab", quiet=True)
        return nltk.sent_tokenize(text)
    except Exception:
        # Fallback: split on period/exclamation/question
        import re
        return [s.strip() for s in re.split(r"[.!?]+", text) if s.strip()]


def calculate_burstiness_score(text: str) -> float:
    """Return AI probability (0–1) derived from sentence length coefficient of variation."""
    sentences = _sentence_tokenize(text)

    if len(sentences) < 3:
        return 0.5  # insufficient data

    lengths = [len(s.split()) for s in sentences if s.split()]

    if len(lengths) < 3:
        return 0.5

    mean_len = statistics.mean(lengths)
    if mean_len == 0:
        return 0.5

    std_len = statistics.stdev(lengths)
    cv = std_len / mean_len

    cv = max(_CV_MIN, min(_CV_MAX, cv))
    score = 1.0 - (cv - _CV_MIN) / (_CV_MAX - _CV_MIN)
    return round(max(0.0, min(1.0, score)), 4)
