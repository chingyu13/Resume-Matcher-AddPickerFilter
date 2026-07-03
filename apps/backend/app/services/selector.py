"""Master-resume selection service.

Implements the "Tailor from Master" selection stage: distill a hiring profile
from a job description, then propose which experiences/projects (and which of
their bullets) from a large master resume are worth keeping for this job.

The LLM only *proposes*; ``verify_selection`` deterministically validates every
proposal against the actual resume structure, and the user reviews the result
in the UI before anything is applied. Selection never rewrites text.
"""

import json
import logging
from typing import Any

from app.llm import complete_json
from app.prompts import DISTILL_PROFILE_PROMPT, SELECT_CONTENT_PROMPT
from app.services.improver import _sanitize_user_input

logger = logging.getLogger(__name__)

DEFAULT_BULLET_BUDGET = 16
_VALID_DECISIONS = frozenset({"keep", "drop"})
_SECTION_KEYS = ("experiences", "projects")
_RESUME_SECTION_MAP = {"experiences": "workExperience", "projects": "personalProjects"}


async def distill_profile(job_description: str) -> dict[str, Any]:
    """Distill a job description into a hiring profile.

    Args:
        job_description: Raw job description text.

    Returns:
        Hiring profile dict (competencies, hard_skills, domain, seniority_level,
        experience_years, emphasis_notes).
    """
    sanitized_jd = _sanitize_user_input(job_description)
    prompt = DISTILL_PROFILE_PROMPT.format(job_description=sanitized_jd)
    profile = await complete_json(
        prompt=prompt,
        system_prompt="You are an expert technical recruiter analyzing what a job posting truly optimizes for.",
        schema_type="keywords",
    )
    return _normalize_profile(profile)


def _normalize_profile(profile: dict[str, Any]) -> dict[str, Any]:
    """Coerce a hiring profile to a stable shape with safe defaults."""

    def _string_list(value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        return [str(item) for item in value if isinstance(item, (str, int, float)) and str(item).strip()]

    normalized: dict[str, Any] = {
        "competencies": _string_list(profile.get("competencies")),
        "hard_skills": _string_list(profile.get("hard_skills")),
        "domain": str(profile.get("domain") or ""),
        "seniority_level": str(profile.get("seniority_level") or ""),
        "emphasis_notes": str(profile.get("emphasis_notes") or ""),
    }
    try:
        normalized["experience_years"] = max(0, int(profile.get("experience_years") or 0))
    except (TypeError, ValueError):
        normalized["experience_years"] = 0
    return normalized


def _extract_description_bullets(entry: Any) -> list[str]:
    """Return the bullet list of an experience/project entry."""
    if not isinstance(entry, dict):
        return []
    description = entry.get("description")
    if isinstance(description, list):
        return [str(item) for item in description]
    if isinstance(description, str) and description.strip():
        return [description]
    return []


def _section_entries(resume_data: dict[str, Any], section: str) -> list[Any]:
    resume_key = _RESUME_SECTION_MAP[section]
    entries = resume_data.get(resume_key)
    return entries if isinstance(entries, list) else []


def verify_selection(
    selection: dict[str, Any], resume_data: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """Deterministically validate an LLM selection proposal.

    Guarantees the returned selection:
    - covers every experience/project exactly once (missing entries are added
      as ``keep`` with all bullets, so nothing silently disappears),
    - references only indexes that exist,
    - uses only valid decisions, and
    - never drops ALL experiences.

    Args:
        selection: Raw LLM selection proposal.
        resume_data: The resume's processed_data JSON.

    Returns:
        Tuple of (sanitized selection, list of human-readable warnings).
    """
    warnings: list[str] = []
    result: dict[str, Any] = {
        "summary_focus": str(selection.get("summary_focus") or ""),
    }

    for section in _SECTION_KEYS:
        entries = _section_entries(resume_data, section)
        proposals = selection.get(section)
        if not isinstance(proposals, list):
            proposals = []

        by_index: dict[int, dict[str, Any]] = {}
        for proposal in proposals:
            if not isinstance(proposal, dict):
                continue
            try:
                index = int(proposal.get("index"))
            except (TypeError, ValueError):
                warnings.append(f"{section}: proposal with invalid index skipped")
                continue
            if index < 0 or index >= len(entries):
                warnings.append(f"{section}: proposal for nonexistent entry {index} skipped")
                continue
            if index in by_index:
                warnings.append(f"{section}: duplicate proposal for entry {index} skipped")
                continue
            by_index[index] = proposal

        sanitized_entries: list[dict[str, Any]] = []
        for index, entry in enumerate(entries):
            bullets = _extract_description_bullets(entry)
            proposal = by_index.get(index)
            if proposal is None:
                warnings.append(f"{section}: entry {index} missing from proposal; kept in full")
                sanitized_entries.append(
                    {
                        "index": index,
                        "decision": "keep",
                        "relevance": 3,
                        "kept_bullets": list(range(len(bullets))),
                        "reason": "Not evaluated by AI; kept by default.",
                    }
                )
                continue

            decision = str(proposal.get("decision") or "").lower()
            if decision not in _VALID_DECISIONS:
                warnings.append(f"{section}: entry {index} had invalid decision; kept in full")
                decision = "keep"

            try:
                relevance = min(5, max(1, int(proposal.get("relevance"))))
            except (TypeError, ValueError):
                relevance = 3

            raw_kept = proposal.get("kept_bullets")
            kept_bullets: list[int] = []
            if isinstance(raw_kept, list):
                for raw in raw_kept:
                    try:
                        bullet_index = int(raw)
                    except (TypeError, ValueError):
                        continue
                    if 0 <= bullet_index < len(bullets) and bullet_index not in kept_bullets:
                        kept_bullets.append(bullet_index)
            if decision == "keep" and not kept_bullets and bullets:
                warnings.append(
                    f"{section}: entry {index} kept but no valid bullets selected; kept all"
                )
                kept_bullets = list(range(len(bullets)))
            if decision == "drop":
                kept_bullets = []

            sanitized_entries.append(
                {
                    "index": index,
                    "decision": decision,
                    "relevance": relevance,
                    "kept_bullets": kept_bullets,
                    "reason": str(proposal.get("reason") or ""),
                }
            )

        result[section] = sanitized_entries

    experience_proposals = result.get("experiences", [])
    if experience_proposals and all(p["decision"] == "drop" for p in experience_proposals):
        warnings.append("experiences: all entries were dropped; restored the first entry")
        first = experience_proposals[0]
        first["decision"] = "keep"
        bullets = _extract_description_bullets(_section_entries(resume_data, "experiences")[0])
        first["kept_bullets"] = list(range(len(bullets)))

    return result, warnings


async def select_content(
    resume_data: dict[str, Any],
    hiring_profile: dict[str, Any],
    bullet_budget: int = DEFAULT_BULLET_BUDGET,
) -> dict[str, Any]:
    """Propose a curated subset of a master resume for a hiring profile.

    Args:
        resume_data: The master resume's processed_data JSON.
        hiring_profile: Output of :func:`distill_profile` (possibly user-edited).
        bullet_budget: Total bullets allowed across all kept entries.

    Returns:
        Verified selection dict with ``experiences``, ``projects``,
        ``summary_focus``, and ``warnings``.
    """
    prompt = SELECT_CONTENT_PROMPT.format(
        hiring_profile=json.dumps(hiring_profile, ensure_ascii=False),
        resume_json=json.dumps(resume_data, ensure_ascii=False),
        bullet_budget=bullet_budget,
    )
    raw_selection = await complete_json(
        prompt=prompt,
        system_prompt="You are an expert resume strategist curating content. You never rewrite text, only select.",
        schema_type="keywords",
        max_tokens=8192,
    )
    selection, warnings = verify_selection(raw_selection, resume_data)
    if warnings:
        logger.warning("Selection verification adjustments: %s", "; ".join(warnings))
    selection["warnings"] = warnings
    return selection


def apply_selection(
    resume_data: dict[str, Any], selection: dict[str, Any]
) -> dict[str, Any]:
    """Build the curated resume JSON from a (user-approved) selection.

    Pure function: returns a new dict, does not mutate the input. Text is
    copied verbatim from the master resume — selection never rewrites.

    Args:
        resume_data: The master resume's processed_data JSON.
        selection: Verified selection (from :func:`select_content`, possibly
            edited by the user in review).

    Returns:
        New resume JSON containing only kept entries and kept bullets.
    """
    curated = json.loads(json.dumps(resume_data))

    for section in _SECTION_KEYS:
        resume_key = _RESUME_SECTION_MAP[section]
        entries = curated.get(resume_key)
        if not isinstance(entries, list):
            continue
        proposals = {
            p["index"]: p
            for p in selection.get(section, [])
            if isinstance(p, dict) and isinstance(p.get("index"), int)
        }
        kept_entries: list[Any] = []
        for index, entry in enumerate(entries):
            proposal = proposals.get(index)
            if proposal is None or proposal.get("decision") == "keep":
                if proposal is not None and isinstance(entry, dict):
                    bullets = _extract_description_bullets(entry)
                    kept_indexes = sorted(
                        i for i in proposal.get("kept_bullets", []) if 0 <= i < len(bullets)
                    )
                    if bullets and kept_indexes:
                        entry = dict(entry)
                        entry["description"] = [bullets[i] for i in kept_indexes]
                kept_entries.append(entry)
        curated[resume_key] = kept_entries

    return curated
