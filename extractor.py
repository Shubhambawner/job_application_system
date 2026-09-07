from typing import List, Optional, Union
from pydantic import BaseModel
from .client import freellm, ModelTier


class CompensationExtraction(BaseModel):
    """Structured compensation extracted from salary snippets or web search results."""
    company_name: str
    role_title: str
    min_lpa: Optional[float] = None
    max_lpa: Optional[float] = None
    average_lpa: Optional[float] = None
    currency: str = "INR"
    confidence: float = 0.0
    source_notes: str = ""


class FilterEvaluation(BaseModel):
    """Structured job fit evaluation for Job Filter Agent."""
    decision: str  # YES or NO
    reason: str
    extracted_yoe: Optional[float] = None
    estimated_tc_lpa: Optional[float] = None
    confidence: float = 0.0
    explanation: str = ""


def extract_compensation(
    text_input: str,
    company: str = "",
    role: str = "",
    tier: Union[ModelTier, str, int] = ModelTier.HIGH
) -> CompensationExtraction:
    """Extracts salary ranges and LPA figures from unorganized search snippets with tier fallback."""
    instruction = (
        f"Extract compensation / salary figures for company '{company}' and role '{role}'. "
        "Convert any figures to INR Lakhs Per Annum (LPA). "
        "For example, 25,00,000 INR = 25.0 LPA. If given as a range like 20 - 30 Lakhs, "
        "set min_lpa=20.0, max_lpa=30.0, average_lpa=25.0."
    )
    return freellm.extract_structured_data(
        text_input=text_input,
        schema_class=CompensationExtraction,
        instruction=instruction,
        tier=tier
    )


def evaluate_job_listing(
    job_description: str,
    company: str,
    title: str,
    tier: Union[ModelTier, str, int] = ModelTier.HIGH
) -> FilterEvaluation:
    """Evaluates whether a candidate with <= 3 YOE should apply for this role with tier fallback."""
    instruction = (
        f"Analyze this job posting for '{title}' at '{company}'. "
        "Requirements: Candidate has maximum 3 years of experience. "
        "Target roles: AI / Fullstack / Backend / Software Engineer. "
        "Reject roles strictly requiring > 3 years of experience, or senior titles like Staff/Principal/Director/VP."
    )
    return freellm.extract_structured_data(
        text_input=job_description,
        schema_class=FilterEvaluation,
        instruction=instruction,
        tier=tier
    )
