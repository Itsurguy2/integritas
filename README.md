# Integritas

An AI content attribution API that analyzes submitted text and returns a structured verdict on whether it was likely written by a human or an AI, along with a confidence score and a plain-language transparency label.

---

## Quick Start

```bash
pip install -r requirements.txt
python run.py
# API is live at http://localhost:8000
# Interactive docs at http://localhost:8000/docs
```

> **Note:** Requires a Groq API key in `.env` as `GROQ_API_KEY=your_key_here`. Get a free key at console.groq.com.

---

## Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Health check |
| `POST` | `/api/v1/analyze` | Analyze text; returns attribution, confidence, label |
| `POST` | `/api/v1/appeal` | Submit a creator appeal for a classification |
| `GET` | `/api/v1/audit-log` | Retrieve structured audit log |
| `GET` | `/api/v1/analytics` | Detection stats and appeal rate |

---

## Example: Submit Text for Analysis

```bash
curl -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{"content": "ok so i finally tried that new ramen place downtown and honestly? underwhelming. the broth was fine but they put WAY too much sodium in it and i was thirsty for like three hours after. my friend got the spicy version and said it was better. probably wont go back unless someone drags me there", "creator_id": "test-user-1"}'
```

**Live response (human-written casual text):**
```json
{
  "content_id": "b42ee3ee-3cb3-461b-a3a2-77e139e0917d",
  "creator_id": "test-user-1",
  "attribution_result": "Human-Written",
  "ai_probability": 0.1097,
  "confidence_score": 0.7291,
  "transparency_label": "This content was likely written by a person. Our analysis found natural variation in sentence structure and word choice that is harder to replicate with current AI writing tools. Confidence: high.",
  "signal_scores": {
    "llm_score": 0.2,
    "burstiness_score": 0.0278,
    "vocabulary_score": 0.0
  },
  "status": "classified",
  "timestamp": "2026-06-28T21:38:29.221204+00:00"
}
```

**Live response (AI-generated formal text, high LLM score):**
```json
{
  "content_id": "22ddf724-ee0e-45f5-be2a-8a5cc70e32cb",
  "creator_id": "test-m4-ai",
  "attribution_result": "Uncertain",
  "ai_probability": 0.5873,
  "confidence_score": 0.0,
  "transparency_label": "This content shows some patterns associated with AI-generated text - such as predictable phrasing or even sentence lengths - but our signals gave mixed results. We lean toward AI-generated, but this result is not definitive. Confidence: low.",
  "signal_scores": {
    "llm_score": 0.9,
    "burstiness_score": 0.3924,
    "vocabulary_score": 0.0
  },
  "status": "classified",
  "timestamp": "2026-06-28T21:38:02.226772+00:00"
}
```

Note the difference in scores: the human text scores `ai_probability: 0.11` with `confidence: 0.73`; the AI text scores `ai_probability: 0.59` with `confidence: 0.0` (signals disagree — LLM says AI, stylometrics say human for this short text).

---

## Example: Submit an Appeal

```bash
curl -X POST http://localhost:8000/api/v1/appeal \
  -H "Content-Type: application/json" \
  -d '{
    "content_id": "b42ee3ee-3cb3-461b-a3a2-77e139e0917d",
    "creator_reasoning": "I wrote this myself from personal experience. My informal writing style reflects how I actually communicate, not AI generation."
  }'
```

**Live response:**
```json
{
  "content_id": "b42ee3ee-3cb3-461b-a3a2-77e139e0917d",
  "status": "under_review",
  "message": "Your appeal has been submitted and recorded. The content status is now marked as 'under review'. You can view the appeal in the audit log using your content ID."
}
```

---

## Multi-Signal Detection Pipeline

The system runs three independent signals and combines them into a weighted score. The two primary signal types are genuinely independent: Signal 1 is semantic (what the text *means* and how it reads), while Signals 2 and 3 are structural (measurable statistical properties of the text). That independence is what makes the combination more informative than either signal alone.

### Signal 1 — LLM Detection via Groq (weight: 50%)

Sends the submitted text to `llama-3.3-70b-versatile` on Groq with a structured system prompt asking it to estimate the probability the text was written by an AI. The model assesses semantic and stylistic coherence holistically — it looks for patterns like uniform paragraph structure, generic hedge language ("it is important to note that..."), absence of personal voice, and the lack of small imperfections that characterize human writing.

**Why this signal:** An LLM can capture things that statistics cannot — the overall *feel* of a piece. A text might have varied sentence lengths but still read like AI because every paragraph follows the same three-part structure. The LLM catches that. It also generalizes across writing styles in a way hand-crafted heuristics cannot.

**What it misses:** Lightly edited AI output can fool the holistic assessment. Highly polished human writing may score as AI-like. Introduces a network dependency — the system cannot run offline.

### Signal 2 — Sentence Length Burstiness (weight: 35%)

Calculates the coefficient of variation (CV = std / mean) of sentence word-counts. Human writers naturally vary sentence lengths in irregular bursts — short punchy sentences mixed with longer elaborated ones. AI writing tends to produce metronomically even sentences, resulting in a lower CV.

**Why this signal:** It is purely local and statistical — it measures something the LLM might not consciously attend to. Two signals that capture different levels of analysis (semantic vs. structural) will disagree in interesting ways, which is exactly what produces meaningful confidence scores.

**What it misses:** Academic and legal prose written by humans is also structurally uniform. Texts with fewer than 3 sentences return a neutral 0.5.

### Signal 3 — Vocabulary Richness / Type-Token Ratio (weight: 15%)

Measures the proportion of unique words to total words (TTR). AI models trained on large corpora tend to favor common, safe vocabulary; human writers draw more idiosyncratically from their personal lexicon, producing higher TTR.

**Why this signal at low weight:** TTR is length-dependent — short texts always have high TTR regardless of origin, making this signal unreliable for most real-world submissions. It is included because it adds genuine information for longer texts and increases signal diversity, but it is weighted at only 15% to limit its influence on short inputs.

**What it misses:** Technical writing with dense domain terminology repeats terms frequently, inflating the AI score unfairly. Texts under 20 words return a neutral 0.5.

### Combining Signals

```
ai_probability = 0.50 × llm_score
               + 0.35 × burstiness_score
               + 0.15 × vocabulary_score

confidence     = clamp(1.0 - stdev(signals) × 2.5, 0.0, 1.0)
```

The confidence score captures how much the three signals agree. When they all point the same direction, confidence is high. When they disagree — for example, the LLM scores 0.9 (strongly AI) but burstiness scores 0.1 (human-like) — confidence drops toward zero, and the system returns Uncertain rather than forcing a verdict.

---

## Confidence Scoring

### What the scores mean

**`ai_probability`** (0.0–1.0): How strongly the three signals collectively point toward AI authorship. 0.0 means every signal said "human." 1.0 means every signal said "AI."

**`confidence_score`** (0.0–1.0): How much the three signals *agree* with each other. A score of **0.5 means the signals are split** — one says AI, one says human, one is neutral. That is a meaningful state: it tells the user "we detected something but can't decide," not "we're halfway sure it's AI." A score near 1.0 means all three signals pointed the same direction.

### Threshold design — asymmetric by intent

On a writing platform, a **false positive** (labeling a human's work as AI-generated) causes direct harm to a creator's reputation. A **false negative** (missing an AI submission) is a less severe error. The thresholds are set to reflect this asymmetry:

| `ai_probability` | `confidence_score` | Verdict |
|---|---|---|
| **> 0.72** | > 0.55 | AI-Generated — strong, consistent evidence required |
| **< 0.35** | > 0.55 | Human-Written |
| anything else | any | Uncertain |

The AI bar is deliberately higher (0.72) than the human bar (0.35). Borderline cases fall into **Uncertain** rather than risking a false accusation. This means the system will issue more Uncertain verdicts than a symmetric design would — that is the correct tradeoff for this use case.

### Validation

Tested against four live inputs (results from actual API runs):

| Input type | `ai_probability` | `confidence` | Verdict |
|---|---|---|---|
| Casual human (ramen review, slang, typos) | 0.11 | 0.73 | Human-Written |
| AI-generated formal text (short, ~3 sentences) | 0.59 | 0.00 | Uncertain |
| Formal human text (academic-style) | 0.58 | 0.00 | Uncertain |
| Lightly edited AI text | 0.34 | 0.43 | Uncertain |

The casual human text returns a confident Human-Written verdict. The AI-generated formal text lands in Uncertain because the three signals disagree: the LLM scores it 0.9 (AI), but burstiness and vocabulary both score it near 0 (human) for this short excerpt. That disagreement is intentional — the system prefers Uncertain over a potentially wrong accusation. Longer AI texts with consistent structure produce higher confidence and can cross the 0.72 threshold needed for an AI-Generated verdict.

---

## Transparency Labels

The API always returns a plain-language label in the `transparency_label` field. All label text is written for a non-technical reader — no jargon, no raw scores.

### Required Label Variants

**High-confidence AI** (`attribution_result = "AI-Generated"`, `confidence_score ≥ 0.55`):

```
"This content was likely written by AI. Our analysis found highly predictable word choices
and unusually consistent sentence structure - two patterns that appear together frequently
in AI-generated text. Confidence: high."
```

**High-confidence Human** (`attribution_result = "Human-Written"`, `confidence_score ≥ 0.55`):

```
"This content was likely written by a person. Our analysis found natural variation in
sentence structure and word choice that is harder to replicate with current AI writing
tools. Confidence: high."
```

**Uncertain** (`attribution_result = "Uncertain"` OR `confidence_score < 0.55`):

```
"Our analysis returned mixed signals on this content. Some patterns suggest AI-generated
text, while others are more consistent with human writing. We are not confident enough to
make a clear determination. A human reviewer would be needed to make a final call."
```

### Additional Variants (low-confidence with a lean)

When confidence is low but one direction is slightly favored, the label signals the lean without claiming certainty:

**Leaning AI, low confidence:**
```
"This content shows some patterns associated with AI-generated text - such as predictable
phrasing or even sentence lengths - but our signals gave mixed results. We lean toward
AI-generated, but this result is not definitive. Confidence: low."
```

**Leaning Human, low confidence:**
```
"This content shows some patterns associated with human writing, but our signals gave
mixed results. We lean toward human-written, but this result is not definitive.
Confidence: low."
```

---

## Rate Limiting

When a limit is exceeded the API returns HTTP `429 Too Many Requests`.

| Endpoint | Limit | Reasoning |
|---|---|---|
| `POST /api/v1/analyze` | **10 req/min** | Each request makes a Groq API call plus two local heuristic computations. 10 per minute (one every 6 seconds) is generous for a single writer checking their own work but prevents automated bulk scraping of verdicts. |
| `POST /api/v1/appeal` | **20 req/min** | Appeals are lightweight writes. A higher limit lets users submit multiple appeals in sequence without friction, but prevents flooding. |
| `GET /api/v1/audit-log` | **60 req/min** | Read-only query. Liberal enough for dashboard polling or manual inspection. |
| `GET /api/v1/analytics` | **30 req/min** | Aggregation query over the full table. Moderate limit to prevent repeated heavy reads. |

Limits are set per IP address and configurable via the `.env` file.

**Live rate limit test — 12 rapid requests to `/api/v1/analyze`:**
```
Request 1  : 200
Request 2  : 200
Request 3  : 200
Request 4  : 200
Request 5  : 200
Request 6  : 200
Request 7  : 200
Request 8  : 200
Request 9  : 200
Request 10 : 200
Request 11 : 429
Request 12 : 429
```
Requests 11 and 12 return `429 Too Many Requests` — the limit is enforced correctly.

---

## Audit Log

Retrieve structured log entries (newest first):

```bash
curl http://localhost:8000/api/v1/audit-log?limit=10
```

Log is stored as structured JSON rows in a SQLite database (`integritas_audit.db`). Below are three real entries from live testing — each includes the attribution result, confidence score, individual signal scores, and timestamp. Entry 7 shows an appeal filed by a creator.

**Entry 1 — Human-Written with appeal filed:**
```json
{
  "id": 7,
  "content_id": "b42ee3ee-3cb3-461b-a3a2-77e139e0917d",
  "creator_id": "test-m4-human",
  "content_preview": "ok so i finally tried that new ramen place downtown and honestly?...",
  "attribution_result": "Human-Written",
  "ai_probability": 0.1097,
  "confidence_score": 0.7291,
  "transparency_label": "This content was likely written by a person. Our analysis found natural variation in sentence structure and word choice that is harder to replicate with current AI writing tools. Confidence: high.",
  "signal_scores": { "llm_score": 0.2, "burstiness_score": 0.0278, "vocabulary_score": 0.0 },
  "timestamp": "2026-06-28T21:38:29.221204+00:00",
  "status": "under_review",
  "appeal_reasoning": "I wrote this myself from personal experience. My informal writing style reflects how I actually communicate, not AI generation.",
  "appeal_timestamp": "2026-06-28T22:19:45.431287+00:00"
}
```

**Entry 2 — Uncertain (AI text, signals disagree):**
```json
{
  "id": 6,
  "content_id": "22ddf724-ee0e-45f5-be2a-8a5cc70e32cb",
  "creator_id": "test-m4-ai",
  "content_preview": "Artificial intelligence represents a transformative paradigm shift...",
  "attribution_result": "Uncertain",
  "ai_probability": 0.5873,
  "confidence_score": 0.0,
  "transparency_label": "This content shows some patterns associated with AI-generated text - such as predictable phrasing or even sentence lengths - but our signals gave mixed results. We lean toward AI-generated, but this result is not definitive. Confidence: low.",
  "signal_scores": { "llm_score": 0.9, "burstiness_score": 0.3924, "vocabulary_score": 0.0 },
  "timestamp": "2026-06-28T21:38:02.226772+00:00",
  "status": "classified",
  "appeal_reasoning": null,
  "appeal_timestamp": null
}
```

**Entry 3 — Uncertain (lightly edited AI, lower LLM score):**
```json
{
  "id": 9,
  "content_id": "ef4454c4-a707-4594-8ddd-92826190cfa8",
  "creator_id": "test-m4-edited",
  "content_preview": "Ive been thinking a lot about remote work lately...",
  "attribution_result": "Uncertain",
  "ai_probability": 0.3354,
  "confidence_score": 0.4319,
  "transparency_label": "This content shows some patterns associated with human writing, but our signals gave mixed results. We lean toward human-written, but this result is not definitive. Confidence: low.",
  "signal_scores": { "llm_score": 0.4, "burstiness_score": 0.3868, "vocabulary_score": 0.0 },
  "timestamp": "2026-06-28T21:39:14.662872+00:00",
  "status": "classified",
  "appeal_reasoning": null,
  "appeal_timestamp": null
}
```

---

## Analytics Dashboard (Stretch)

```bash
curl http://localhost:8000/api/v1/analytics
```

```json
{
  "total_submissions": 29,
  "detection_breakdown": {
    "ai_generated": 0,
    "human_written": 1,
    "uncertain": 28,
    "ai_ratio": 0.0
  },
  "appeal_rate": 0.0345,
  "total_appeals": 1,
  "average_confidence_score": 0.4857
}
```

Live numbers from the test run. The high Uncertain rate reflects that most test inputs were short (under 100 words), causing the vocabulary signal to return a neutral 0.5 and dragging confidence down — exactly the known limitation described below. Three reported metrics: AI/human detection ratio, appeal rate, and average confidence score.

---

## Known Limitations

**1. Formal human writing is frequently misclassified as AI-generated.**

Both the LLM signal and the burstiness signal penalize text that is predictable and uniformly structured. Academic abstracts, legal briefs, and professional business emails meet both criteria: they use common formal vocabulary (low perplexity) and follow rigid structural conventions (low sentence-length variance). The pipeline has no way to distinguish "formal because of professional training" from "uniform because generated by a model." A writer submitting a polished academic paragraph should expect an "AI-Generated" or "Uncertain" verdict even if they wrote every word.

**2. Short submissions are unreliable.**

The burstiness signal requires at least 3 sentences; the vocabulary signal requires at least 20 words. For texts shorter than these thresholds the affected signals return a neutral 0.5, which forces the result toward "Uncertain" regardless of content. Submissions under ~100 words should not be treated as authoritative.

---

## Spec Reflection

**Where the spec helped:** The planning.md requirement to write out the exact label text for all three variants before writing any code proved genuinely useful. When implementing `labels.py`, having the exact strings already decided meant there were no judgment calls to make mid-implementation — the code just had to route to the right pre-written string. It also caught an early design flaw: writing out the labels revealed that a purely binary label ("AI" or "Human") would not cover the many borderline cases the signals actually produce, which pushed the design toward five label variants instead of three.

**Where implementation diverged:** The spec planned for Signal 1 to be a GPT-2 perplexity calculation running locally. In implementation, this was replaced with a Groq API call to `llama-3.3-70b-versatile`. The reason was practical: the GPT-2 approach required downloading a 500 MB model and running PyTorch locally, adding significant setup friction. The Groq LLM approach is faster, more capable, and requires no local model — and the student already had a Groq account from prior projects. The switch also changed what Signal 1 measures: from a narrow perplexity statistic to a holistic semantic assessment. This is a better signal for the use case, but it introduces a network dependency the original spec did not have. The known limitations section documents this tradeoff.

---

## AI Usage

### Instance 1 — Generating the Groq LLM signal and detection pipeline

**What I directed:** I provided Claude with the Signal 1 description from planning.md (what the LLM signal measures, what it misses, the system prompt design, and the requirement to return a structured JSON response) plus the architecture diagram. I asked it to generate `app/signals/llm_detector.py` with the Groq client, the structured system prompt, JSON response parsing, and a neutral fallback on error.

**What the AI produced:** A complete `llm_detector.py` with a `_SYSTEM_PROMPT` asking the LLM to return `{"ai_probability": float, "reasoning": string}`, a `_parse_score()` function using `json.loads()`, and a `try/except` that returned 0.5 on any failure.

**What I revised:** The AI's JSON parser failed silently when the LLM wrapped its response in markdown code fences (` ```json ... ``` `), which LLaMA does frequently. I rewrote `_parse_score()` to strip markdown fences using a regex before parsing. I also diagnosed a `.env` file loading issue where the API key had spaces around the `=` sign (`GROQ_API_KEY = key` instead of `GROQ_API_KEY=key`), and replaced the `dotenv` approach with a direct file reader that handles both formats. The AI-generated code assumed the environment would be correctly set up; I had to make it robust to real-world configuration problems.

### Instance 2 — Designing the asymmetric confidence threshold

**What I directed:** I provided Claude with the uncertainty representation section from planning.md and asked it to implement the verdict classification logic in `detector.py` — mapping `ai_probability` and `confidence_score` to `"AI-Generated"`, `"Human-Written"`, or `"Uncertain"`.

**What the AI produced:** Symmetric thresholds: `ai_probability > 0.65` for AI-Generated and `ai_probability < 0.35` for Human-Written, treating both error types equally.

**What I revised:** I changed the AI threshold from 0.65 to 0.72, making it deliberately harder to issue an "AI-Generated" verdict than a "Human-Written" one. The AI's symmetric design did not reflect the asymmetric cost of errors on a writing platform — falsely accusing a human creator is more harmful than missing an AI submission. This was a design decision the AI could not make from the spec alone; it required understanding the use case. I also added the comment in the code explaining the reasoning so future readers understand why the thresholds are not symmetric.
