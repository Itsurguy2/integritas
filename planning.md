# Integritas — Project Planning

## Overview

Integritas is an AI content attribution API. It accepts text submissions and returns a structured verdict: whether the content was likely written by an AI or a human, how confident that verdict is, and a plain-language label explaining the result to a non-technical reader.

---

## Detection Signals

The pipeline uses three independent signals. Each is computed separately and then combined into a final score.

### Signal 1 — LLM-Based Detection (Groq / llama-3.3-70b-versatile)

**What it measures:** Semantic and stylistic coherence assessed holistically by a large language model. The LLM reads the submission and estimates the probability it was written by an AI, looking for patterns like overly uniform structure, generic hedge language, absence of personal voice, and the lack of small imperfections that characterize human writing. This is a semantic signal — it captures the *meaning and feel* of the text, not just surface statistics.

**How the score is produced:** The submitted text is sent to Groq's `llama-3.3-70b-versatile` with a structured system prompt. The model returns a JSON object with an `ai_probability` field (0.0–1.0). Temperature is set to 0.1 for consistent, low-variance responses. If the API call fails, the signal returns a neutral 0.5 so the pipeline does not crash.

**What it misses:** A skilled writer who lightly edits AI output may produce text that fools the LLM's holistic assessment. Highly polished human writing (professional editors, formal reports) may score as AI-like because it shares surface characteristics with generated text. Introduces a network dependency — offline use is not supported.

---

### Signal 2 — Sentence Burstiness

**What it measures:** The variance in sentence length across the submission. Human writers naturally vary sentence length — short punchy sentences mix with long elaborated ones in irregular bursts. AI writing tools tend to produce metronomically even sentence lengths. The coefficient of variation (CV = std / mean) of sentence word-counts captures this: low CV signals AI uniformity, high CV signals human variation.

**How the score is produced:** NLTK's sentence tokenizer splits the text into sentences. Word counts per sentence are computed. CV is calculated and clamped to [0.10, 0.70], then mapped so that CV=0.10 → score=1.0 (AI-like) and CV=0.70 → score=0.0 (human-like).

**What it misses:** Formal academic writing and legal documents by humans also tend toward uniform sentence lengths, causing false positives. Poetry or stream-of-consciousness writing may have extreme variance, causing false negatives. Texts shorter than three sentences return a neutral 0.5 because the variance estimate is unreliable.

---

### Signal 3 — Vocabulary Richness (Type-Token Ratio)

**What it measures:** Lexical diversity — the proportion of unique words relative to total words (TTR = unique / total). AI models trained on large corpora tend to favor common, "safe" vocabulary; humans in natural writing draw more idiosyncratically from their personal lexicon, producing higher TTR. This signal is the weakest of the three and is weighted accordingly.

**How the score is produced:** All alphabetic tokens are extracted and lowercased. TTR is computed and clamped to [0.40, 0.80]. A lower TTR maps to a higher AI score: TTR=0.40 → score=1.0, TTR=0.80 → score=0.0.

**What it misses:** TTR is heavily length-dependent — short texts always have high TTR regardless of origin, making this signal unreliable for submissions under ~80 words. Texts with dense technical terminology (code tutorials, medical writing) repeat domain words frequently, inflating the AI score. Texts under 20 words return a neutral 0.5.

---

## How Signals Are Combined

Signals are combined into a weighted average `ai_probability`:

```
ai_probability = 0.50 × llm_score
               + 0.35 × burstiness_score
               + 0.15 × vocabulary_score
```

Weights reflect reliability and independence: the LLM signal captures semantic patterns holistically and carries the most weight; burstiness is a robust structural signal for mid-length prose; vocabulary richness (TTR) is the noisiest signal and most length-dependent, so it carries the least weight.

**Confidence score** measures how much the three signals agree with each other. If all three point in the same direction, confidence is high; if they disagree, confidence is low.

```
signal_std    = standard deviation of [llm_score, burstiness_score, vocabulary_score]
confidence    = clamp(1.0 - signal_std × 2.5, 0.0, 1.0)
```

A `signal_std` of 0.0 (perfect agreement) gives confidence=1.0. A `signal_std` of 0.40 (maximum realistic disagreement) gives confidence=0.0.

---

## Uncertainty Representation — Score Thresholds

The system uses `ai_probability` and `confidence_score` together to assign a label category:

| Category | ai_probability | confidence_score | Meaning |
|---|---|---|---|
| **High-confidence AI** | > 0.72 | > 0.55 | All or most signals agree this is AI |
| **High-confidence Human** | < 0.35 | > 0.55 | All or most signals agree this is human |
| **Uncertain** | 0.35–0.72 OR any range with confidence ≤ 0.55 | any | Signals conflict or are too weak to decide |

**Thresholds are asymmetric by design.** On a writing platform, falsely labeling a human creator's work as AI-generated is more harmful than missing an AI submission. The AI-Generated threshold is set higher (0.72) than the Human-Written threshold (0.35) so that borderline cases land in Uncertain rather than risk a false accusation. Thresholds were validated by testing GPT-4 output (should score AI-Generated), casual human writing (should score Human-Written), and formal academic human prose (should score Uncertain — not AI-Generated).

---

## Transparency Label Variants

The label is always displayed to the content creator. Labels use plain English — no technical jargon.

**High-confidence AI (ai_probability > 0.72, confidence > 0.55):**
> "This content was likely written by AI. Our analysis found highly predictable word choices and unusually consistent sentence structure — two patterns that appear together frequently in AI-generated text. Confidence: high."

**High-confidence Human (ai_probability < 0.35, confidence > 0.55):**
> "This content was likely written by a person. Our analysis found natural variation in sentence structure and word choice that is harder to replicate with current AI writing tools. Confidence: high."

**Uncertain — leaning AI (ai_probability 0.50–0.65 OR low confidence + AI lean):**
> "This content shows some patterns associated with AI-generated text — such as predictable phrasing or even sentence lengths — but our signals gave mixed results. We lean toward AI-generated, but this result is not definitive. Confidence: low."

**Uncertain — leaning Human (ai_probability 0.35–0.50 OR low confidence + human lean):**
> "This content shows some patterns associated with human writing, but our signals gave mixed results. We lean toward human-written, but this result is not definitive. Confidence: low."

**Uncertain — no lean (ai_probability 0.45–0.55, very low confidence):**
> "Our analysis returned mixed signals on this content. Some patterns suggest AI-generated text, while others are more consistent with human writing. We are not confident enough to make a clear determination. A human reviewer would be needed to make a final call."

---

## Appeals Workflow

When a creator believes their content was misclassified, they can submit an appeal via `POST /api/v1/appeal` with their reasoning.

**Flow:**
1. Creator submits appeal with `content_id` and `creator_reasoning`.
2. System validates that the `content_id` exists in the audit log.
3. Content status is updated to `"under_review"` in the audit log.
4. The appeal reasoning and timestamp are stored alongside the original classification entry.
5. The appeal appears in `GET /api/v1/audit-log` with `appeal_status: "under_review"`.

**Anticipated edge cases:**

1. **Duplicate appeals:** A creator submits a second appeal for the same content ID. The system accepts the update and overwrites the previous appeal reasoning, resetting the timestamp. This prevents stale appeals from blocking re-submission after a creator refines their argument.

2. **Appeal on content that was correctly flagged:** The system stores the appeal and marks it under review regardless of the original verdict's accuracy. Human moderators (out of scope for this prototype) would make the final determination. The system does not automatically resolve appeals or change verdicts.

3. **Appeal submitted with no reasoning:** The API validates that `creator_reasoning` is a non-empty string (minimum 10 characters). This prevents accidental blank submissions that would give reviewers nothing to act on.

---

## Rate Limiting — Reasoning

| Endpoint | Limit | Reasoning |
|---|---|---|
| `POST /api/v1/analyze` | 10 req/min | Each analysis calls the Groq API and runs two local heuristics. 10/min = one submission every 6 seconds, generous for a writer checking their own work but prevents automated bulk abuse. |
| `POST /api/v1/appeal` | 20 req/min | Appeals are lightweight writes. Higher limit allows a user to submit several appeals in sequence without friction, but prevents flooding. |
| `GET /api/v1/audit-log` | 60 req/min | Read-only; limited to prevent audit log scraping but liberal enough for dashboard polling. |
| `GET /api/v1/analytics` | 30 req/min | Moderate — analytics queries aggregate over the full table. |

---

## AI Tool Plan

### M3 — Submission Endpoint + Signal 1 (Groq LLM)

**Spec sections provided to AI:** Detection Signals (Signal 1 description), Architecture diagram, API surface definition.

**What to ask AI to generate:** FastAPI app skeleton with `POST /api/v1/analyze`, the Groq signal function (`app/signals/llm_detector.py`) with the structured prompt, JSON parsing, and neutral fallback on error.

**How to verify the output:** Test the endpoint with three inputs before wiring into the pipeline — a clearly AI paragraph, a casual human message, and a short text under 10 words. Confirm the LLM score varies meaningfully (not clustering around 0.5 for all three). Confirm the fallback returns 0.5 when the API key is missing rather than crashing.

---

### M4 — Signal 2 & 3 + Confidence Scoring

**Spec sections provided to AI:** Detection Signals (Signal 2 and 3), "How Signals Are Combined" section, Uncertainty Representation thresholds, Architecture diagram.

**What to ask AI to generate:** `burstiness.py` and `vocabulary.py` signal functions, the weighted average formula in `detector.py`, and the confidence score calculation using signal standard deviation.

**How to verify the output:** Run the same three test inputs from M3 through the full pipeline. Confirm that clearly AI text scores `ai_probability > 0.72` with `confidence > 0.55`, casual human text scores `ai_probability < 0.35`, and formal human prose lands in Uncertain (not AI-Generated). Confirm that two inputs with the same `ai_probability` but different signal agreement produce meaningfully different `confidence_score` values.

---

### M5 — Production Layer (Labels, Appeals, Rate Limiting, Audit Log)

**Spec sections provided to AI:** Transparency Label Variants, Appeals Workflow, Rate Limiting table, Architecture diagram.

**What to ask AI to generate:** `labels.py` label generation logic, `POST /api/v1/appeal` endpoint, `audit.py` SQLite schema and write/read functions, slowapi rate limiter setup.

**How to verify the output:** Confirm all three required label variants are reachable by testing inputs that trigger each path. Submit an appeal and confirm `appeal_status` updates to `"under_review"` in the audit log. Trigger the rate limit on `/analyze` (11 rapid requests) and confirm a 429 response. Retrieve the audit log and confirm entries include timestamp, confidence score, and attribution result in structured JSON.

---

## Stretch Features Planned

- **Ensemble detection:** 3 signals with documented weighting (covered above).
- **Analytics dashboard:** `GET /api/v1/analytics` returns detection breakdown, appeal rate, and average confidence score.

---

## Architecture

### Narrative

**Submission flow:** A piece of text enters via `POST /api/v1/analyze`, passes through the slowapi rate limiter, and is handed to the detection pipeline. Three independent signals run in sequence — the Groq LLM call returns a semantic AI probability, the burstiness signal computes sentence length variance, and the vocabulary signal computes TTR. Their weighted average becomes `ai_probability`; the standard deviation of the three scores becomes `confidence_score`. The label generator maps those two numbers to a plain-language verdict. The full result is written to the SQLite audit log and returned as JSON.

**Appeal flow:** A creator submits `POST /api/v1/appeal` with their `content_id` and reasoning. The system looks up the existing audit log entry, updates the row to `appeal_status = "under_review"`, and stores the creator's reasoning and timestamp. No reclassification happens — the status change and appeal text are what the system records, leaving the final decision to a human reviewer.

### Submission Flow Diagram

```
  Client
    │
    │  POST /api/v1/analyze  {"content": "..."}
    ▼
┌─────────────────────────────────────────────────┐
│           FastAPI + slowapi (10 req/min)         │
└───────────────────────┬─────────────────────────┘
                        │ raw text
                        ▼
┌─────────────────────────────────────────────────┐
│              Detection Pipeline                  │
│                                                  │
│  ┌──────────────────┐  ┌──────────┐  ┌────────┐ │
│  │  Groq LLM Signal │  │Burstiness│  │  TTR   │ │
│  │  (semantic)      │  │(sent. CV)│  │(vocab) │ │
│  │  weight = 0.50   │  │wt = 0.35 │  │wt=0.15 │ │
│  └────────┬─────────┘  └────┬─────┘  └───┬────┘ │
│           │  llm_score      │bust_score   │ttr   │
│           └────────────┬────┘─────────────┘      │
│                        │ weighted average         │
│                        ▼                          │
│              ai_probability (0–1)                 │
│              confidence_score (stdev → 0–1)       │
└───────────────────────┬─────────────────────────┘
                        │ ai_probability, confidence
                        ▼
┌─────────────────────────────────────────────────┐
│              Label Generator                     │
│  ai_prob > 0.72 + conf > 0.55 → AI-Generated    │
│  ai_prob < 0.35 + conf > 0.55 → Human-Written   │
│  otherwise                    → Uncertain        │
└───────────────────────┬─────────────────────────┘
                        │ attribution_result + label text
                        ▼
┌─────────────────────────────────────────────────┐
│              SQLite Audit Log                    │
│  Writes: content_id, result, scores, timestamp  │
└───────────────────────┬─────────────────────────┘
                        │ full result JSON
                        ▼
                     Client
```

### Appeal Flow Diagram

```
  Client
    │
    │  POST /api/v1/appeal  {"content_id": "...", "creator_reasoning": "..."}
    ▼
┌─────────────────────────────────────────────────┐
│           FastAPI + slowapi (20 req/min)         │
└───────────────────────┬─────────────────────────┘
                        │ content_id + reasoning
                        ▼
┌─────────────────────────────────────────────────┐
│              Audit Log Lookup                    │
│  Does content_id exist? → 404 if not            │
└───────────────────────┬─────────────────────────┘
                        │ existing row found
                        ▼
┌─────────────────────────────────────────────────┐
│              Audit Log Update                    │
│  appeal_status    = "under_review"              │
│  appeal_reasoning = creator's text              │
│  appeal_timestamp = UTC now                     │
└───────────────────────┬─────────────────────────┘
                        │ updated row
                        ▼
                     Client
              {"status": "under_review", ...}
```
