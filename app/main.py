"""
Integritas — AI Content Attribution API

Endpoints:
  POST /api/v1/analyze       — submit text, get attribution result + confidence + label
  POST /api/v1/appeal        — submit a creator appeal for a prior classification
  GET  /api/v1/audit-log     — retrieve structured audit log entries
  GET  /api/v1/analytics     — detection stats, appeal rate, average confidence
  GET  /                     — health check

Rate limits (per IP, per minute):
  /analyze    : 10   — Groq API call per request; enforces fair use
  /appeal     : 20   — lightweight write; higher limit for usability
  /audit-log  : 60   — read-only; liberal but prevents scraping
  /analytics  : 30   — aggregation query; moderate limit
"""

import os
import uuid
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from .audit import AuditLog
from .detector import analyze_content
from .models import (
    AnalysisRequest,
    AnalysisResponse,
    AppealRequest,
    AppealResponse,
    SignalScores,
)

load_dotenv()

_RATE_ANALYZE   = os.getenv("RATE_LIMIT_ANALYZE",   "10/minute")
_RATE_APPEAL    = os.getenv("RATE_LIMIT_APPEAL",    "20/minute")
_RATE_AUDIT     = os.getenv("RATE_LIMIT_AUDIT",     "60/minute")
_RATE_ANALYTICS = os.getenv("RATE_LIMIT_ANALYTICS", "30/minute")

limiter = Limiter(key_func=get_remote_address)
audit_log = AuditLog()


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(
    title="Integritas",
    description="AI content attribution API with multi-signal detection and appeals workflow.",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/")
async def health():
    return {"status": "ok", "service": "integritas"}


# ---------------------------------------------------------------------------
# Content analysis
# ---------------------------------------------------------------------------

@app.post("/api/v1/analyze", response_model=AnalysisResponse)
@limiter.limit(_RATE_ANALYZE)
async def analyze(request: Request, body: AnalysisRequest):
    """
    Analyze submitted text and return attribution result, confidence score,
    per-signal scores, and a plain-language transparency label.

    Rate limit: 10 requests per minute per IP.
    Reasoning: Each request makes one Groq API call; 10/min equals one check
    every 6 seconds, generous for a single writer reviewing their own work.
    """
    content_id = body.content_id or str(uuid.uuid4())
    result = analyze_content(body.content)
    audit_log.add_entry(content_id, body.content, result, creator_id=body.creator_id)

    from datetime import datetime, timezone
    return AnalysisResponse(
        content_id=content_id,
        creator_id=body.creator_id,
        attribution_result=result["attribution_result"],
        ai_probability=result["ai_probability"],
        confidence_score=result["confidence_score"],
        transparency_label=result["transparency_label"],
        signal_scores=SignalScores(**result["signal_scores"]),
        status="classified",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# Appeals
# ---------------------------------------------------------------------------

@app.post("/api/v1/appeal", response_model=AppealResponse)
@limiter.limit(_RATE_APPEAL)
async def appeal(request: Request, body: AppealRequest):
    """
    Submit a creator appeal for a prior classification.

    The content status is updated to 'under_review' and the reasoning is stored
    in the audit log alongside the original classification entry.

    Rate limit: 20 requests per minute per IP.
    """
    entry = audit_log.get_entry(body.content_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"Content ID '{body.content_id}' not found.")

    audit_log.add_appeal(body.content_id, body.creator_reasoning)

    return AppealResponse(
        content_id=body.content_id,
        status="under_review",
        message=(
            "Your appeal has been submitted and recorded. "
            "The content status is now marked as 'under review'. "
            "You can view the appeal in the audit log using your content ID."
        ),
    )


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------

@app.get("/api/v1/audit-log")
@limiter.limit(_RATE_AUDIT)
async def get_audit_log(request: Request, limit: int = 50):
    """
    Retrieve structured audit log entries, newest first.

    Each entry includes: content_id, attribution_result, confidence_score,
    signal_scores, transparency_label, timestamp, and any appeal information.

    Rate limit: 60 requests per minute per IP.
    """
    entries = audit_log.get_entries(limit=min(limit, 200))
    return {"entries": entries, "count": len(entries)}


# ---------------------------------------------------------------------------
# Analytics (stretch)
# ---------------------------------------------------------------------------

@app.get("/api/v1/analytics")
@limiter.limit(_RATE_ANALYTICS)
async def get_analytics(request: Request):
    """
    Returns aggregate detection statistics:
      - Total submissions
      - Detection breakdown (AI / Human / Uncertain counts and AI ratio)
      - Appeal rate and total appeals
      - Average confidence score

    Rate limit: 30 requests per minute per IP.
    """
    return audit_log.get_analytics()
