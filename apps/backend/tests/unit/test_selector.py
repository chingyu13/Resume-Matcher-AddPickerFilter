"""Unit tests for the master-resume selection service (deterministic, no LLM)."""

import copy

from app.services.selector import (
    _normalize_profile,
    apply_selection,
    verify_selection,
)


def _valid_selection() -> dict:
    return {
        "experiences": [
            {
                "index": 0,
                "decision": "keep",
                "relevance": 5,
                "kept_bullets": [0, 2],
                "reason": "Core match",
            },
            {
                "index": 1,
                "decision": "drop",
                "relevance": 1,
                "kept_bullets": [],
                "reason": "Irrelevant",
            },
        ],
        "projects": [
            {
                "index": 0,
                "decision": "keep",
                "relevance": 4,
                "kept_bullets": [0],
                "reason": "Shows depth",
            }
        ],
        "summary_focus": "Emphasize APIs",
    }


class TestVerifySelection:
    def test_valid_proposal_passes_through(self, sample_resume):
        selection, warnings = verify_selection(_valid_selection(), sample_resume)
        assert warnings == []
        assert selection["experiences"][0]["kept_bullets"] == [0, 2]
        assert selection["experiences"][1]["decision"] == "drop"
        assert selection["summary_focus"] == "Emphasize APIs"

    def test_missing_entry_kept_in_full(self, sample_resume):
        proposal = _valid_selection()
        proposal["experiences"].pop(1)  # entry 1 not evaluated
        selection, warnings = verify_selection(proposal, sample_resume)
        entry = selection["experiences"][1]
        assert entry["decision"] == "keep"
        assert entry["kept_bullets"] == [0, 1]  # StartupCo has 2 bullets
        assert any("missing from proposal" in w for w in warnings)

    def test_out_of_range_index_skipped(self, sample_resume):
        proposal = _valid_selection()
        proposal["experiences"].append(
            {"index": 99, "decision": "drop", "kept_bullets": []}
        )
        selection, warnings = verify_selection(proposal, sample_resume)
        assert len(selection["experiences"]) == 2
        assert any("nonexistent entry 99" in w for w in warnings)

    def test_duplicate_index_skipped(self, sample_resume):
        proposal = _valid_selection()
        proposal["experiences"].append(
            {"index": 0, "decision": "drop", "kept_bullets": []}
        )
        selection, warnings = verify_selection(proposal, sample_resume)
        assert selection["experiences"][0]["decision"] == "keep"
        assert any("duplicate proposal" in w for w in warnings)

    def test_invalid_decision_becomes_keep(self, sample_resume):
        proposal = _valid_selection()
        proposal["experiences"][0]["decision"] = "rewrite"
        selection, warnings = verify_selection(proposal, sample_resume)
        assert selection["experiences"][0]["decision"] == "keep"
        assert any("invalid decision" in w for w in warnings)

    def test_relevance_clamped_and_defaulted(self, sample_resume):
        proposal = _valid_selection()
        proposal["experiences"][0]["relevance"] = 42
        proposal["experiences"][1]["relevance"] = "not a number"
        selection, _ = verify_selection(proposal, sample_resume)
        assert selection["experiences"][0]["relevance"] == 5
        assert selection["experiences"][1]["relevance"] == 3

    def test_invalid_bullets_filtered(self, sample_resume):
        proposal = _valid_selection()
        proposal["experiences"][0]["kept_bullets"] = [0, 0, 99, "x", 2]
        selection, _ = verify_selection(proposal, sample_resume)
        assert selection["experiences"][0]["kept_bullets"] == [0, 2]

    def test_keep_with_no_valid_bullets_keeps_all(self, sample_resume):
        proposal = _valid_selection()
        proposal["experiences"][0]["kept_bullets"] = [99]
        selection, warnings = verify_selection(proposal, sample_resume)
        assert selection["experiences"][0]["kept_bullets"] == [0, 1, 2]
        assert any("no valid bullets" in w for w in warnings)

    def test_drop_forces_empty_bullets(self, sample_resume):
        proposal = _valid_selection()
        proposal["experiences"][1]["kept_bullets"] = [0]
        selection, _ = verify_selection(proposal, sample_resume)
        assert selection["experiences"][1]["kept_bullets"] == []

    def test_all_dropped_restores_first_experience(self, sample_resume):
        proposal = _valid_selection()
        for entry in proposal["experiences"]:
            entry["decision"] = "drop"
            entry["kept_bullets"] = []
        selection, warnings = verify_selection(proposal, sample_resume)
        assert selection["experiences"][0]["decision"] == "keep"
        assert selection["experiences"][0]["kept_bullets"] == [0, 1, 2]
        assert any("all entries were dropped" in w for w in warnings)

    def test_garbage_input_yields_full_keep(self, sample_resume):
        selection, warnings = verify_selection({"experiences": "nope"}, sample_resume)
        assert [e["decision"] for e in selection["experiences"]] == ["keep", "keep"]
        assert warnings  # every entry reported as missing


class TestApplySelection:
    def test_drops_entry_and_trims_bullets(self, sample_resume):
        selection, _ = verify_selection(_valid_selection(), sample_resume)
        curated = apply_selection(sample_resume, selection)
        assert len(curated["workExperience"]) == 1
        kept = curated["workExperience"][0]
        assert kept["company"] == "Acme Corp"
        # Bullets 0 and 2, verbatim, in original order
        assert kept["description"] == [
            "Built REST APIs serving 50K requests/day using Python and FastAPI",
            "Mentored 3 junior developers on backend best practices",
        ]
        assert len(curated["personalProjects"]) == 1
        assert curated["personalProjects"][0]["description"] == [
            "CLI tool generating API clients from OpenAPI specs"
        ]

    def test_bullet_order_normalized_to_document_order(self, sample_resume):
        proposal = _valid_selection()
        proposal["experiences"][0]["kept_bullets"] = [2, 0]
        selection, _ = verify_selection(proposal, sample_resume)
        curated = apply_selection(sample_resume, selection)
        assert curated["workExperience"][0]["description"][0].startswith("Built REST")

    def test_does_not_mutate_input(self, sample_resume):
        original = copy.deepcopy(sample_resume)
        selection, _ = verify_selection(_valid_selection(), sample_resume)
        apply_selection(sample_resume, selection)
        assert sample_resume == original

    def test_untouched_sections_preserved(self, sample_resume):
        selection, _ = verify_selection(_valid_selection(), sample_resume)
        curated = apply_selection(sample_resume, selection)
        assert curated["education"] == sample_resume["education"]
        assert curated["additional"] == sample_resume["additional"]
        assert curated["personalInfo"] == sample_resume["personalInfo"]

    def test_empty_selection_keeps_everything(self, sample_resume):
        curated = apply_selection(sample_resume, {"experiences": [], "projects": []})
        assert len(curated["workExperience"]) == 2
        assert len(curated["personalProjects"]) == 1


class TestNormalizeProfile:
    def test_full_profile_normalized(self):
        profile = _normalize_profile(
            {
                "competencies": ["a", "", 3, None],
                "hard_skills": "not a list",
                "domain": None,
                "seniority_level": "senior",
                "experience_years": "7",
                "emphasis_notes": "notes",
            }
        )
        assert profile["competencies"] == ["a", "3"]
        assert profile["hard_skills"] == []
        assert profile["domain"] == ""
        assert profile["experience_years"] == 7
        assert profile["emphasis_notes"] == "notes"

    def test_negative_and_invalid_years(self):
        assert _normalize_profile({"experience_years": -3})["experience_years"] == 0
        assert _normalize_profile({"experience_years": "many"})["experience_years"] == 0
