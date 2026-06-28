from pydantic import BaseModel, Field
from typing import Optional


class AnalysisRequest(BaseModel):
    content: str = Field(..., min_length=10, description="Text content to analyze")
    content_id: Optional[str] = Field(None, description="Optional caller-supplied ID")
    creator_id: Optional[str] = Field(None, description="ID of the creator submitting the content")


class SignalScores(BaseModel):
    llm_score:        float = Field(..., description="Groq LLM assessment signal (0=human, 1=AI)")
    burstiness_score: float = Field(..., description="Sentence burstiness signal (0=human, 1=AI)")
    vocabulary_score: float = Field(..., description="Vocabulary richness signal (0=human, 1=AI)")


class AnalysisResponse(BaseModel):
    content_id: str
    creator_id: Optional[str]
    attribution_result: str = Field(..., description="AI-Generated | Human-Written | Uncertain")
    ai_probability: float = Field(..., ge=0.0, le=1.0)
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    transparency_label: str
    signal_scores: SignalScores
    status: str = "classified"
    timestamp: str


class AppealRequest(BaseModel):
    content_id: str
    creator_reasoning: str = Field(..., min_length=10, description="Creator's reasoning for the appeal")


class AppealResponse(BaseModel):
    content_id: str
    status: str
    message: str


class AuditEntry(BaseModel):
    id: int
    content_id: str
    content_preview: str
    attribution_result: str
    ai_probability: float
    confidence_score: float
    transparency_label: str
    signal_scores: dict
    timestamp: str
    appeal_status: Optional[str] = None
    appeal_reasoning: Optional[str] = None
    appeal_timestamp: Optional[str] = None
