"""Master-resume selection endpoints ("Tailor from Master" stage 1-2).

Flow: distill a hiring profile from the JD → propose a keep/drop selection
over the master resume → after user review, apply the selection as a new
curated resume that feeds the existing improve/tailor pipeline.
"""

import logging

from fastapi import APIRouter, HTTPException

from app.database import db
from app.schemas.selection import (
    ApplySelectionRequest,
    ApplySelectionResponse,
    DistillProfileRequest,
    DistillProfileResponse,
    HiringProfile,
    SelectContentRequest,
    SelectContentResponse,
    SelectionProposal,
)
from app.services.selector import apply_selection, distill_profile, select_content

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/selection", tags=["Selection"])


async def _load_resume_data(resume_id: str) -> dict:
    resume = await db.get_resume(resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    processed_data = resume.get("processed_data")
    if not isinstance(processed_data, dict):
        raise HTTPException(
            status_code=400,
            detail="Resume has no processed data. Re-upload or retry processing first.",
        )
    return resume


@router.post("/profile", response_model=DistillProfileResponse)
async def distill_profile_endpoint(
    request: DistillProfileRequest,
) -> DistillProfileResponse:
    """Distill a hiring profile from a job description (by id or raw text)."""
    job_description = (request.job_description or "").strip()
    if not job_description and request.job_id:
        job = await db.get_job(request.job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        job_description = (job.get("content") or "").strip()
    if not job_description:
        raise HTTPException(status_code=400, detail="No job description provided")

    try:
        profile = await distill_profile(job_description)
    except Exception as e:
        logger.error(f"Profile distillation failed: {e}")
        raise HTTPException(
            status_code=500, detail="Profile distillation failed. Please try again."
        )
    return DistillProfileResponse(profile=HiringProfile(**profile))


@router.post("/select", response_model=SelectContentResponse)
async def select_content_endpoint(
    request: SelectContentRequest,
) -> SelectContentResponse:
    """Propose which experiences/projects/bullets to keep for a hiring profile."""
    resume = await _load_resume_data(request.resume_id)

    try:
        selection = await select_content(
            resume_data=resume["processed_data"],
            hiring_profile=request.profile.model_dump(),
            bullet_budget=request.bullet_budget,
        )
    except Exception as e:
        logger.error(f"Content selection failed for resume {request.resume_id}: {e}")
        raise HTTPException(
            status_code=500, detail="Content selection failed. Please try again."
        )
    return SelectContentResponse(selection=SelectionProposal(**selection))


@router.post("/apply", response_model=ApplySelectionResponse)
async def apply_selection_endpoint(
    request: ApplySelectionRequest,
) -> ApplySelectionResponse:
    """Create a curated (non-master) copy of the resume from an approved selection."""
    resume = await _load_resume_data(request.resume_id)

    try:
        curated_data = apply_selection(
            resume["processed_data"], request.selection.model_dump()
        )
        curated = await db.create_resume(
            content=resume.get("content") or "",
            content_type=resume.get("content_type") or "md",
            filename=resume.get("filename"),
            is_master=False,
            parent_id=request.resume_id,
            processed_data=curated_data,
            processing_status="completed",
            title=request.title or "Curated from master",
            original_markdown=resume.get("original_markdown"),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Applying selection failed for resume {request.resume_id}: {e}")
        raise HTTPException(
            status_code=500, detail="Applying selection failed. Please try again."
        )
    return ApplySelectionResponse(
        resume_id=curated["resume_id"], curated_data=curated_data
    )
