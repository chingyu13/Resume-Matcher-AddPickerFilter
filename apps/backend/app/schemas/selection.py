"""Pydantic schemas for the master-resume selection feature."""

from typing import Any

from pydantic import BaseModel, Field


class HiringProfile(BaseModel):
    """What a job posting optimizes for, distilled by the LLM (user-editable)."""

    competencies: list[str] = Field(default_factory=list)
    hard_skills: list[str] = Field(default_factory=list)
    domain: str = ""
    seniority_level: str = ""
    experience_years: int = 0
    emphasis_notes: str = ""


class DistillProfileRequest(BaseModel):
    """Request to distill a hiring profile from a job description."""

    job_id: str | None = None
    job_description: str | None = None


class DistillProfileResponse(BaseModel):
    profile: HiringProfile


class SelectionEntry(BaseModel):
    """Keep/drop proposal for one experience or project entry."""

    index: int
    decision: str
    relevance: int = 3
    kept_bullets: list[int] = Field(default_factory=list)
    reason: str = ""


class SelectionProposal(BaseModel):
    """Verified selection proposal over a master resume."""

    experiences: list[SelectionEntry] = Field(default_factory=list)
    projects: list[SelectionEntry] = Field(default_factory=list)
    summary_focus: str = ""
    warnings: list[str] = Field(default_factory=list)


class SelectContentRequest(BaseModel):
    """Request a selection proposal for a resume against a hiring profile."""

    resume_id: str
    profile: HiringProfile
    bullet_budget: int = Field(default=16, ge=4, le=60)


class SelectContentResponse(BaseModel):
    selection: SelectionProposal


class ApplySelectionRequest(BaseModel):
    """Apply a (user-approved) selection: create a curated copy of the resume."""

    resume_id: str
    selection: SelectionProposal
    title: str | None = None


class ApplySelectionResponse(BaseModel):
    resume_id: str
    curated_data: dict[str, Any]
