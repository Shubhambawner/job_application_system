import json
import logging
import os
import time
from pathlib import Path
from typing import Dict, Any, List, Optional

from .config import config
from .models import FilterDecision
from .company_matcher import CompanyMatcher
from .yoe_extractor import YOEExtractor
from .compensation_finder import CompensationFinder

# Shared ecosystem imports
import sys
_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))
from shared.queue_manager import ResilientQueueManager
from shared.system_mode import get_global_system_mode

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("JobFilterAgent")


class JobFilterService:
    """
    Core engine of the Job Filter Agent.
    Evaluates scraped job listings against:
    1. Seniority and YOE constraints (<= 3.0 years).
    2. Denylist check ('bad' companies, consultancies, body shops).
    3. Tier 1 High-Paying Allowlist (>= 35 LPA TC upper bound).
    4. Startup Allowlist (Crunchbase 3M+).
    5. Fallback online compensation research.
    """

    def __init__(self):
        self.matcher = CompanyMatcher()
        self.yoe_extractor = YOEExtractor(max_yoe=config.max_yoe)
        self.comp_finder = CompensationFinder(min_lpa=config.min_compensation_lpa)

        # Supabase Client
        self.supabase = None
        if config.supabase_url and config.supabase_key:
            try:
                from supabase import create_client
                self.supabase = create_client(config.supabase_url, config.supabase_key)
            except Exception as e:
                logger.warning("Supabase client init failed in FilterService: %s", e)

    def evaluate_job(self, job: Dict[str, Any]) -> FilterDecision:
        """
        Pure decision function: returns FilterDecision (YES or NO) with detailed reasoning.
        """
        title = job.get("title", "")
        company_name = job.get("company_name", "")
        jrd_text = job.get("jrd_text", "")

        # 0. System-Wide Blocked Companies Policy (Current Employer & User Blacklist)
        try:
            from shared.blocked_companies import evaluate_company_policy
            is_blocked, policy_cat, block_reason = evaluate_company_policy(company_name)
            if is_blocked and policy_cat == "CURRENT_EMPLOYER":
                return FilterDecision(
                    decision="NO",
                    reason="CURRENT_EMPLOYER",
                    explanation=block_reason,
                    matched_company=company_name,
                    company_tier="Current Employer (Excluded)",
                    confidence=1.0,
                    details={"blocked_policy": "CURRENT_EMPLOYER"}
                )
            if is_blocked and policy_cat == "BLACKLIST":
                return FilterDecision(
                    decision="NO",
                    reason="USER_BLACKLIST",
                    explanation=block_reason,
                    matched_company=company_name,
                    company_tier="User Blacklisted",
                    confidence=1.0,
                    details={"blocked_policy": "BLACKLIST"}
                )
        except Exception as e:
            logger.debug("Blocked companies check skipped: %s", e)

        # 1. Seniority & YOE Rule
        yoe_ok, extracted_yoe, yoe_reason = self.yoe_extractor.evaluate_job_experience(title, jrd_text)
        if not yoe_ok:
            return FilterDecision(
                decision="NO",
                reason="EXCEEDS_MAX_YOE" if extracted_yoe else "SENIOR_TITLE",
                explanation=yoe_reason,
                extracted_yoe=extracted_yoe,
                matched_company=company_name,
                company_tier="Unknown",
                confidence=0.95
            )

        # 2. Company Classification (Bad companies, Tier 1, Startups)
        category, matched_name, details = self.matcher.classify_company(company_name)

        if category == "DENYLIST":
            bad_reason = (details or {}).get("reason", "Company in blacklist")
            return FilterDecision(
                decision="NO",
                reason="DENYLIST",
                explanation=f"Rejected: company '{company_name}' is in denylist ({bad_reason})",
                extracted_yoe=extracted_yoe,
                matched_company=matched_name,
                company_tier="Denylisted",
                confidence=1.0,
                details=details or {}
            )

        if category == "TIER1":
            tc_str = (details or {}).get("tc_lpa", "35+ LPA")
            return FilterDecision(
                decision="YES",
                reason="TIER1_ALLOWLIST",
                explanation=f"Approved: '{company_name}' matched Tier 1 allowlist ('{matched_name}', TC: {tc_str})",
                extracted_yoe=extracted_yoe,
                matched_company=matched_name,
                company_tier="Tier 1 MNC",
                estimated_tc_lpa=tc_str,
                confidence=1.0,
                details=details or {}
            )

        if category == "STARTUP":
            funding = (details or {}).get("funding_usd", "Funded")
            return FilterDecision(
                decision="YES",
                reason="STARTUP_ALLOWLIST",
                explanation=f"Approved: '{company_name}' matched high-growth tech startup allowlist ('{matched_name}')",
                extracted_yoe=extracted_yoe,
                matched_company=matched_name,
                company_tier="Funded Startup",
                confidence=0.95,
                details=details or {}
            )

        # 3. Fallback: Compensation Finder
        comp_approved, comp_band, comp_reason = self.comp_finder.search_company_compensation(company_name, title)
        if comp_approved:
            return FilterDecision(
                decision="YES",
                reason="COMP_FOUND_PASS",
                explanation=f"Approved: {comp_reason}",
                extracted_yoe=extracted_yoe,
                matched_company=company_name,
                company_tier="Discovered Company",
                estimated_tc_lpa=comp_band,
                confidence=0.85
            )
        else:
            return FilterDecision(
                decision="NO",
                reason="COMP_BELOW_THRESHOLD",
                explanation=f"Rejected: {comp_reason}",
                extracted_yoe=extracted_yoe,
                matched_company=company_name,
                company_tier="Discovered Company",
                estimated_tc_lpa=comp_band,
                confidence=0.85
            )

    def filter_and_record_job(self, job_key: str, job: Dict[str, Any]) -> FilterDecision:
        """
        Evaluates a job and persists the status to both local storage and Supabase.
        If decision is YES, enqueues the job into Supabase task_queue for Application Agent!
        """
        decision = self.evaluate_job(job)

        new_status = "READY_FOR_APPLICATION" if decision.decision == "YES" else "FILTER_REJECTED"
        logger.info(
            "Filter result for job %s ('%s' at '%s'): %s [%s] -> %s",
            job.get("source_job_id"),
            job.get("title"),
            job.get("company_name"),
            decision.decision,
            decision.reason,
            decision.explanation
        )

        # 1. Update Supabase job_postings with decision tracking fields
        if self.supabase:
            try:
                self.supabase.table("job_postings").update({
                    "status": new_status,
                    "decision": decision.decision,
                    "decision_reason": decision.reason,
                    "decision_explanation": decision.explanation,
                    "matched_tier": decision.company_tier,
                    "extracted_yoe": decision.extracted_yoe,
                    "metadata": {
                        **(job.get("metadata") or {}),
                        "filter_decision": decision.to_dict()
                    }
                }).eq("source", job.get("source", "linkedin")).eq("source_job_id", str(job.get("source_job_id"))).execute()
            except Exception as e:
                logger.error("Supabase job_postings update error: %s", e)

        # 2. If YES, enqueue into Supabase task_queue via ResilientQueueManager
        if decision.decision == "YES" and self.supabase:
            apply_url = job.get("apply_url")
            if apply_url:
                try:
                    queue_mgr = ResilientQueueManager()
                    queue_mgr.enqueue_application_task(
                        job_url=apply_url,
                        priority=2 if decision.reason == "TIER1_ALLOWLIST" else 1
                    )
                    logger.info("Enqueued approved job to Supabase task_queue: URL=%s", apply_url)
                except Exception as e:
                    logger.error("Failed to enqueue into task_queue: %s", e)

        return decision

    def process_all_pending_jobs(self, limit: int = 50) -> Dict[str, Any]:
        """
        Processes all jobs in Supabase with decision is null and status in ['SCRAPED', 'INDEXED'].
        """
        stats = {"total": 0, "approved_yes": 0, "rejected_no": 0, "decisions": []}
        if not self.supabase:
            logger.warning("Supabase client not initialized in FilterService.")
            return stats

        try:
            res = (
                self.supabase.table("job_postings")
                .select("*, companies(*)")
                .is_("decision", "null")
                .limit(limit)
                .execute()
            )
            sb_jobs = res.data or []
            logger.info("Processing %d pending jobs in filter agent from Supabase...", len(sb_jobs))

            for j in sb_jobs:
                comp_name = (
                    j.get("companies", {}).get("name")
                    if isinstance(j.get("companies"), dict)
                    else j.get("company_name", "")
                )
                job_dict = {
                    "source": j.get("source", "linkedin"),
                    "source_job_id": j.get("source_job_id") or str(j.get("id")),
                    "title": j.get("title", ""),
                    "company_name": comp_name,
                    "jrd_text": j.get("jrd_text", ""),
                    "apply_url": j.get("apply_url"),
                    "metadata": j.get("metadata") or {}
                }
                decision = self.filter_and_record_job(str(j.get("id")), job_dict)
                if decision.decision == "YES":
                    stats["approved_yes"] += 1
                else:
                    stats["rejected_no"] += 1
                stats["total"] += 1
                stats["decisions"].append({
                    "job_id": job_dict["source_job_id"],
                    "title": job_dict["title"],
                    "company": job_dict["company_name"],
                    "decision": decision.decision,
                    "reason": decision.reason,
                    "tier": decision.company_tier
                })
        except Exception as e:
            logger.error("Error in process_all_pending_jobs: %s", e)

        logger.info("Filter pass complete: %d Approved, %d Rejected", stats["approved_yes"], stats["rejected_no"])
        return stats

    def start_daemon(self, poll_interval_seconds: int = 15):
        """
        Runs continuous pull-based daemon monitoring for newly scraped jobs needing filtering.
        """
        logger.info("Starting Job Filter Agent pull-daemon (poll_interval=%ds)...", poll_interval_seconds)
        while True:
            try:
                stats = self.process_all_pending_jobs(limit=25)
                if stats.get("total", 0) > 0:
                    logger.info("Filter daemon processed %d jobs (%d YES, %d NO)", stats["total"], stats["approved_yes"], stats["rejected_no"])
            except KeyboardInterrupt:
                logger.info("Filter daemon interrupted. Exiting.")
                break
            except Exception as e:
                logger.error("Error in filter daemon loop: %s", e)
            time.sleep(poll_interval_seconds)
