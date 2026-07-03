"""Integration tests for the master-resume selection endpoints."""

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
def client():
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
def sample_profile() -> dict:
    return {
        "competencies": ["end-to-end ownership", "stakeholder communication"],
        "hard_skills": ["Python", "FastAPI"],
        "domain": "payments",
        "seniority_level": "senior",
        "experience_years": 5,
        "emphasis_notes": "Production focus.",
    }


class TestDistillProfile:
    """POST /api/v1/selection/profile"""

    @patch("app.routers.selection.distill_profile", new_callable=AsyncMock)
    async def test_profile_from_raw_text(self, mock_distill, client, sample_profile):
        mock_distill.return_value = sample_profile
        async with client:
            resp = await client.post(
                "/api/v1/selection/profile",
                json={"job_description": "Senior Backend Engineer at TechCorp"},
            )
        assert resp.status_code == 200
        assert resp.json()["profile"]["hard_skills"] == ["Python", "FastAPI"]
        mock_distill.assert_awaited_once()

    @patch("app.routers.selection.distill_profile", new_callable=AsyncMock)
    @patch("app.routers.selection.db", new_callable=AsyncMock)
    async def test_profile_from_job_id(
        self, mock_db, mock_distill, client, sample_profile
    ):
        mock_db.get_job.return_value = {"job_id": "job-1", "content": "Some JD text"}
        mock_distill.return_value = sample_profile
        async with client:
            resp = await client.post(
                "/api/v1/selection/profile", json={"job_id": "job-1"}
            )
        assert resp.status_code == 200
        mock_db.get_job.assert_awaited_once_with("job-1")

    @patch("app.routers.selection.db", new_callable=AsyncMock)
    async def test_unknown_job_id_returns_404(self, mock_db, client):
        mock_db.get_job.return_value = None
        async with client:
            resp = await client.post(
                "/api/v1/selection/profile", json={"job_id": "nope"}
            )
        assert resp.status_code == 404

    async def test_no_input_returns_400(self, client):
        async with client:
            resp = await client.post("/api/v1/selection/profile", json={})
        assert resp.status_code == 400

    @patch("app.routers.selection.distill_profile", new_callable=AsyncMock)
    async def test_llm_failure_returns_500_generic(self, mock_distill, client):
        mock_distill.side_effect = RuntimeError("secret internal detail")
        async with client:
            resp = await client.post(
                "/api/v1/selection/profile", json={"job_description": "JD"}
            )
        assert resp.status_code == 500
        assert "secret" not in resp.json()["detail"]


class TestSelectContent:
    """POST /api/v1/selection/select"""

    @patch("app.routers.selection.select_content", new_callable=AsyncMock)
    @patch("app.routers.selection.db", new_callable=AsyncMock)
    async def test_select_success(
        self, mock_db, mock_select, client, sample_resume, sample_profile
    ):
        mock_db.get_resume.return_value = {
            "resume_id": "res-1",
            "processed_data": sample_resume,
        }
        mock_select.return_value = {
            "experiences": [
                {
                    "index": 0,
                    "decision": "keep",
                    "relevance": 5,
                    "kept_bullets": [0],
                    "reason": "Match",
                },
                {
                    "index": 1,
                    "decision": "drop",
                    "relevance": 1,
                    "kept_bullets": [],
                    "reason": "Off-domain",
                },
            ],
            "projects": [],
            "summary_focus": "APIs",
            "warnings": [],
        }
        async with client:
            resp = await client.post(
                "/api/v1/selection/select",
                json={
                    "resume_id": "res-1",
                    "profile": sample_profile,
                    "bullet_budget": 10,
                },
            )
        assert resp.status_code == 200
        selection = resp.json()["selection"]
        assert selection["experiences"][1]["decision"] == "drop"
        assert mock_select.await_args.kwargs["bullet_budget"] == 10

    @patch("app.routers.selection.db", new_callable=AsyncMock)
    async def test_unknown_resume_returns_404(self, mock_db, client, sample_profile):
        mock_db.get_resume.return_value = None
        async with client:
            resp = await client.post(
                "/api/v1/selection/select",
                json={"resume_id": "nope", "profile": sample_profile},
            )
        assert resp.status_code == 404

    @patch("app.routers.selection.db", new_callable=AsyncMock)
    async def test_unprocessed_resume_returns_400(
        self, mock_db, client, sample_profile
    ):
        mock_db.get_resume.return_value = {"resume_id": "res-1", "processed_data": None}
        async with client:
            resp = await client.post(
                "/api/v1/selection/select",
                json={"resume_id": "res-1", "profile": sample_profile},
            )
        assert resp.status_code == 400


class TestApplySelection:
    """POST /api/v1/selection/apply"""

    @patch("app.routers.selection.db", new_callable=AsyncMock)
    async def test_apply_creates_curated_resume(self, mock_db, client, sample_resume):
        mock_db.get_resume.return_value = {
            "resume_id": "master-1",
            "content": "raw markdown",
            "content_type": "md",
            "filename": "master.pdf",
            "processed_data": sample_resume,
            "original_markdown": "raw markdown",
        }
        mock_db.create_resume.return_value = {"resume_id": "curated-1"}
        selection = {
            "experiences": [
                {
                    "index": 0,
                    "decision": "keep",
                    "relevance": 5,
                    "kept_bullets": [0],
                    "reason": "",
                },
                {
                    "index": 1,
                    "decision": "drop",
                    "relevance": 1,
                    "kept_bullets": [],
                    "reason": "",
                },
            ],
            "projects": [],
            "summary_focus": "",
            "warnings": [],
        }
        async with client:
            resp = await client.post(
                "/api/v1/selection/apply",
                json={
                    "resume_id": "master-1",
                    "selection": selection,
                    "title": "Curated for TechCorp",
                },
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["resume_id"] == "curated-1"
        assert len(data["curated_data"]["workExperience"]) == 1

        create_kwargs = mock_db.create_resume.await_args.kwargs
        assert create_kwargs["is_master"] is False
        assert create_kwargs["parent_id"] == "master-1"
        assert create_kwargs["title"] == "Curated for TechCorp"
        assert len(create_kwargs["processed_data"]["workExperience"]) == 1

    @patch("app.routers.selection.db", new_callable=AsyncMock)
    async def test_apply_unknown_resume_returns_404(self, mock_db, client):
        mock_db.get_resume.return_value = None
        async with client:
            resp = await client.post(
                "/api/v1/selection/apply",
                json={
                    "resume_id": "nope",
                    "selection": {"experiences": [], "projects": []},
                },
            )
        assert resp.status_code == 404
