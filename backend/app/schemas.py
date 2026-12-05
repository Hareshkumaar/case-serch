from typing import Literal, Optional
from pydantic import BaseModel, Field


class CaseInput(BaseModel):
    case_type: str = Field(..., min_length=2)
    summary: str = Field(..., min_length=10)
    incident_date: str = ""
    evidence: list[str] = Field(default_factory=list)


class CaseFacts(BaseModel):
    case_type: str = ""
    client_role: str = ""
    relief_sought: str = ""
    intake_clarity: int = Field(default=3, ge=1, le=5)
    structured_parts: list[str] = Field(default_factory=list)
    parties: list[str] = Field(default_factory=list)
    court: Optional[str] = None
    incident_date: Optional[str] = None
    claim_amount: Optional[str] = None
    key_facts: list[str] = Field(default_factory=list)
    evidence_present: list[str] = Field(default_factory=list)
    evidence_missing: list[str] = Field(default_factory=list)
    legal_issues: list[str] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)


class Judgment(BaseModel):
    title: str
    court: str = "Unknown Court"
    year: str = ""
    result: Literal["in_favour", "against", "unclear"] = "unclear"
    summary: str
    url: str


class LawItem(BaseModel):
    act: str
    section: str
    note: str


class Limitation(BaseModel):
    days_passed: Optional[int] = None
    status: Literal["within_limit", "near_limit", "expired", "unknown"] = "unknown"
    note: str


class GEvalPart(BaseModel):
    part: str
    title: str
    score: int = Field(..., ge=1, le=5)
    level: str
    reason: str


class Report(BaseModel):
    score: int = Field(..., ge=0, le=100)
    label: Literal["Strong", "Medium", "Weak"]
    suggestion: Literal["Take", "Take with caution", "Decline"]
    detected_category: str = ""
    client_role: str = ""
    intake_clarity: int = Field(default=3, ge=1, le=5)
    structured_parts: list[str] = Field(default_factory=list)
    summary: str
    laws: list[LawItem] = Field(default_factory=list)
    limitation: Limitation
    strong_points: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    similar_cases: list[Judgment] = Field(default_factory=list)
    geval_parts: list[GEvalPart] = Field(default_factory=list)
    model_used: str = "gemini"
    cached: bool = False
    disclaimer: str = "Decision support only. Not legal advice. Always verify laws and judgments before relying on them."
