import os
import sys
from pathlib import Path

# Add project root to sys.path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from shared.blocked_companies import (
    BlockedCompaniesManager,
    evaluate_company_policy,
    is_hard_blocked_company,
    is_current_employer_company,
    clean_company_name,
    get_blocked_companies_config,
    save_blocked_companies_config,
)
from shared.application_skip_rules import evaluate_skip


class TestBlockedCompaniesEngine:
    def setup_method(self):
        # Fresh isolated manager instance
        self.mgr = BlockedCompaniesManager()
        self.mgr.save_config(
            current_employers=["CurrentCo Inc", "Secret Employer LLC"],
            blacklisted_companies=["EvilCorp", "Spam Staffing Solutions"],
            skip_companies=["Google", "Meta", "Amazon"],
        )

    def test_clean_company_name(self):
        assert clean_company_name("Google, Inc.") == "alphabet"  # alias to alphabet
        assert clean_company_name("Acme Corp LLC") == "acme"  # stripped corp and llc
        assert clean_company_name("  Test   Company  ") == "test company"

    def test_current_employer_hard_block(self):
        is_blocked, cat, reason = self.mgr.evaluate_company("CurrentCo")
        assert is_blocked is True
        assert cat == "CURRENT_EMPLOYER"
        assert "current employer" in reason.lower()
        assert self.mgr.is_hard_blocked("CurrentCo") is True
        assert self.mgr.is_current_employer("CurrentCo Inc") is True

    def test_blacklist_rejection(self):
        is_blocked, cat, reason = self.mgr.evaluate_company("EvilCorp")
        assert is_blocked is True
        assert cat == "BLACKLIST"
        assert "blacklist" in reason.lower()
        assert self.mgr.is_hard_blocked("EvilCorp") is True
        assert self.mgr.is_current_employer("EvilCorp") is False

    def test_manual_apply_only(self):
        is_blocked, cat, reason = self.mgr.evaluate_company("Meta")
        assert is_blocked is True
        assert cat == "MANUAL_APPLY_ONLY"
        assert "manual-apply" in reason.lower()
        # Manual apply is NOT hard blocked from search/filter/resume/cold mail, only skipped from CDP apply
        assert self.mgr.is_hard_blocked("Meta") is False
        assert self.mgr.is_current_employer("Meta") is False

    def test_allowed_company(self):
        is_blocked, cat, reason = self.mgr.evaluate_company("Awesome Startup Inc")
        assert is_blocked is False
        assert cat == "ALLOWED"
        assert reason == ""
        assert self.mgr.is_hard_blocked("Awesome Startup Inc") is False

    def test_global_helper_functions(self):
        with patch.object(BlockedCompaniesManager, "get_instance", return_value=self.mgr):
            with patch("shared.blocked_companies._manager", self.mgr):
                is_blocked, cat, reason = evaluate_company_policy("Secret Employer")
                assert is_blocked is True
                assert cat == "CURRENT_EMPLOYER"
                assert is_hard_blocked_company("EvilCorp") is True
                assert is_current_employer_company("CurrentCo") is True
                assert is_hard_blocked_company("Awesome Startup") is False

    def test_update_and_get_config(self):
        self.mgr.save_config(
            current_employers=["NewCo"],
            blacklisted_companies=["BadRecruiter"],
            skip_companies=["Netflix", "Apple"],
        )
        cfg = self.mgr.get_config()
        assert "newco" in cfg["current_employers"]
        assert "badrecruiter" in cfg["blacklisted_companies"]
        assert "netflix" in cfg["skip_companies"]


class TestApplicationSkipRules:
    def test_skip_rules_integration(self):
        mock_mgr = BlockedCompaniesManager()
        mock_mgr.save_config(
            current_employers=["MyEmployer"],
            blacklisted_companies=["BlacklistedCo"],
            skip_companies=["BigTech"],
        )
        with patch("shared.blocked_companies._manager", mock_mgr):
            # 1. Current employer skipped
            should_skip, reason = evaluate_skip(
                apply_url="https://jobs.lever.co/myemployer/123",
                apply_type="",
                company_name="MyEmployer"
            )
            assert should_skip is True
            assert "current employer" in reason.lower()

            # 2. Blacklisted company skipped
            should_skip, reason = evaluate_skip(
                apply_url="https://jobs.lever.co/black/123",
                apply_type="",
                company_name="BlacklistedCo"
            )
            assert should_skip is True
            assert "blacklist" in reason.lower()

            # 3. Manual apply / Big tech skipped
            should_skip, reason = evaluate_skip(
                apply_url="https://careers.google.com/jobs/123",
                apply_type="",
                company_name="BigTech"
            )
            assert should_skip is True
            assert "manual" in reason.lower()

            # 4. Easy apply pattern skipped
            should_skip, reason = evaluate_skip(
                apply_url="https://www.linkedin.com/jobs/view/123?easyApply=true",
                apply_type="easy_apply",
                company_name="GoodCompany"
            )
            assert should_skip is True
            assert "easy apply" in reason.lower()

            # 5. Normal company not skipped
            should_skip, reason = evaluate_skip(
                apply_url="https://jobs.lever.co/goodco/123",
                apply_type="",
                company_name="GoodCompany"
            )
            assert should_skip is False


class TestDashboardMiddleStageEndpoints:
    @pytest.fixture
    def client(self):
        from jobs_dashboard.server import app
        return TestClient(app)

    def test_get_and_post_blocked_companies(self, client):
        # 1. GET current config
        res = client.get("/api/blocked-companies")
        assert res.status_code == 200
        data = res.json()
        assert "current_employers" in data
        assert "current_employer" in data
        assert "blacklisted_companies" in data
        assert "skip_companies" in data

        # 2. POST updated config
        payload = {
            "current_employer": ["TestCurrentEmployer Ltd"],
            "blacklisted_companies": ["SpamRecruiting Corp"],
            "skip_companies": ["Google", "Amazon", "Microsoft"],
        }
        post_res = client.post("/api/blocked-companies", json=payload)
        assert post_res.status_code == 200
        assert post_res.json()["status"] == "success"

        # Verify reflected in GET
        verify_res = client.get("/api/blocked-companies")
        assert "testcurrentemployer ltd" in [c.lower() for c in verify_res.json()["current_employer"]]

    def test_get_skip_rules(self, client):
        res = client.get("/api/skip-rules")
        assert res.status_code == 200
        data = res.json()
        assert "skip_companies" in data
        assert "current_employers" in data
        assert "blacklisted_companies" in data
        assert "easy_apply_patterns" in data

    def test_manual_create_job_blocked_employer(self, client):
        # Setting a blocked company should be rejected
        with patch("shared.blocked_companies.evaluate_company_policy", return_value=(True, "CURRENT_EMPLOYER", "Current employer rule")):
            payload = {
                "company_name": "TestCurrentEmployer Ltd",
                "title": "Senior Engineer",
                "target_stage": "filter",
            }
            res = client.post("/api/jobs/manual-create", json=payload)
            assert res.status_code == 400
            assert "blocked" in res.json()["detail"].lower()

    @patch("shared.supabase_client.SupabaseManager.get_client")
    def test_manual_create_job_success(self, mock_sb, client):
        mock_client = MagicMock()
        mock_client.table.return_value.upsert.return_value.execute.return_value.data = [{"id": "comp-1"}]
        mock_client.table.return_value.insert.return_value.execute.return_value.data = [{"id": "test-job-uuid-123"}]
        mock_sb.return_value = mock_client

        with patch("shared.blocked_companies.evaluate_company_policy", return_value=(False, "ALLOWED", "")):
            payload = {
                "company_name": "Innovative Labs",
                "title": "Software Engineer",
                "apply_url": "https://jobs.lever.co/innovative/123",
                "location": "Remote",
                "jrd_text": "Python, FastAPI, AWS experience required.",
                "target_stage": "ingest",
                "force": False,
            }
            res = client.post("/api/jobs/manual-create", json=payload)
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "success"
            assert data["job_id"] == "test-job-uuid-123"

    @patch("shared.supabase_client.SupabaseManager.get_client")
    @patch("shared.queue_manager.ResilientQueueManager.enqueue_application_task")
    def test_direct_application_enqueue(self, mock_enqueue, mock_sb, client):
        mock_client = MagicMock()
        mock_client.table.return_value.upsert.return_value.execute.return_value.data = [{"id": "comp-1"}]
        mock_client.table.return_value.insert.return_value.execute.return_value.data = [{"id": "job-123"}]
        mock_sb.return_value = mock_client
        mock_enqueue.return_value = {"task_id": "app_task_999", "status": "queued"}

        with patch("shared.blocked_companies.evaluate_company_policy", return_value=(False, "ALLOWED", "")):
            payload = {
                "portal_url": "https://boards.greenhouse.io/test/jobs/12345",
                "company_name": "Direct Apply Co",
                "job_title": "Backend Engineer",
                "resume_url": "https://my-bucket/resume.pdf",
                "mode": "review",
            }
            res = client.post("/api/application/enqueue-direct", json=payload)
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "success"
            assert data["task_id"] == "app_task_999"
            assert mock_enqueue.called

    @patch("shared.supabase_client.SupabaseManager.get_client")
    def test_override_filter(self, mock_sb, client):
        mock_client = MagicMock()
        mock_client.table.return_value.select.return_value.limit.return_value.eq.return_value.execute.return_value.data = [
            {"id": "mock-job-id-1", "title": "Developer", "company_name": "Tech Corp"}
        ]
        mock_client.table.return_value.update.return_value.eq.return_value.execute.return_value = MagicMock()
        mock_sb.return_value = mock_client

        payload = {
            "decision": "YES",
            "tier": "Tier 1 (High Priority)",
            "reason": "Strong personal recommendation",
        }
        res = client.post("/api/jobs/mock-job-id-1/override-filter", json=payload)
        assert res.status_code == 200
        assert res.json()["status"] == "success"
        assert res.json()["decision"] == "YES"

    @patch("shared.supabase_client.SupabaseManager.get_client")
    def test_manual_contact_entry(self, mock_sb, client):
        mock_client = MagicMock()
        mock_client.table.return_value.select.return_value.limit.return_value.eq.return_value.execute.return_value.data = [
            {"id": "mock-job-id-1", "company_id": "comp-1", "title": "Developer", "company_name": "Tech Corp"}
        ]
        mock_client.table.return_value.insert.return_value.execute.return_value.data = [{"id": "contact-uuid-1"}]
        mock_client.table.return_value.upsert.return_value.execute.return_value = MagicMock()
        mock_client.table.return_value.update.return_value.eq.return_value.execute.return_value = MagicMock()
        mock_sb.return_value = mock_client

        payload = {
            "name": "Jane Recruiter",
            "email": "jane@tech.io",
            "role_in_job": "Lead Talent Partner",
            "linkedin_url": "https://linkedin.com/in/janerecruiter",
        }
        res = client.post("/api/jobs/mock-job-id-1/manual-contact", json=payload)
        assert res.status_code == 200
        assert res.json()["status"] == "success"

    @patch("shared.supabase_client.SupabaseManager.get_client")
    def test_attach_resume(self, mock_sb, client):
        mock_client = MagicMock()
        mock_client.table.return_value.select.return_value.limit.return_value.eq.return_value.execute.return_value.data = [
            {"id": "mock-job-id-1", "title": "Developer", "company_name": "Tech Corp"}
        ]
        mock_client.table.return_value.insert.return_value.execute.return_value = MagicMock()
        mock_sb.return_value = mock_client

        payload = {
            "resume_url": "https://storage.googleapis.com/resumes/custom_v2.pdf",
            "template_name": "Distributed Systems Specialist",
        }
        res = client.post("/api/jobs/mock-job-id-1/attach-resume", json=payload)
        assert res.status_code == 200
        assert res.json()["status"] == "success"
