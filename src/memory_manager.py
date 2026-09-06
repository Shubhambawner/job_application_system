"""
memory_manager.py — Reflexion Dual-Tier Agent Memory System

Architecture:
  - Tier 1: Active Distilled Playbook (`memory/portals/{portal}/playbook.md`)
            Clean, concise procedural guide injected into agent prompt at task launch.
  - Tier 2: Episodic Append Log (`memory/portals/{portal}/episodes.jsonl`)
            Append-only stream of obstacle resolutions and tested call patterns
            (both Playwright selectors and direct JS).
  - Tier 3: Company Tenant Notes (`memory/companies/{domain}.md`)
            Employer-specific quirks that do not generalize to the ATS platform.

Zero SQL DB dependencies. 100% agent-led:
  - Fast-path execution: Agent runs bulk-fill using active playbook.
  - Exception troubleshooting: Only when obstacles/errors are encountered does the agent
    navigate carefully and output a MEMORY_UPDATE.
  - Adaptive Thresholds: Distillation triggers when episodes reach portal-specific complexity thresholds.
"""

import json
import logging
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)

MEMORY_DIR = Path(__file__).resolve().parent.parent / "memory"
PORTALS_DIR = MEMORY_DIR / "portals"
COMPANIES_DIR = MEMORY_DIR / "companies"

# Adaptive thresholds by portal complexity:
# Clean/static portals need few episodes before locking in a playbook;
# Dynamic enterprise wizards with multiple requisition types need a larger buffer.
PORTAL_THRESHOLDS: Dict[str, Dict[str, int]] = {
    "ashby": {"max_episodes": 3, "max_bytes": 2048},
    "greenhouse": {"max_episodes": 3, "max_bytes": 2048},
    "lever": {"max_episodes": 3, "max_bytes": 2048},
    "rippling": {"max_episodes": 5, "max_bytes": 4096},
    "smartrecruiters": {"max_episodes": 5, "max_bytes": 4096},
    "taleo": {"max_episodes": 6, "max_bytes": 5120},
    "workday": {"max_episodes": 8, "max_bytes": 7168},
    "icims": {"max_episodes": 8, "max_bytes": 7168},
    "generic": {"max_episodes": 4, "max_bytes": 3072},
}

DEFAULT_THRESHOLD = {"max_episodes": 4, "max_bytes": 3072}


class MemoryManager:
    """Manages the Reflexion Dual-Tier memory files for portals and companies."""

    def __init__(self, memory_dir: Path = MEMORY_DIR):
        self.memory_dir = memory_dir
        self.portals_dir = memory_dir / "portals"
        self.companies_dir = memory_dir / "companies"
        self.portals_dir.mkdir(parents=True, exist_ok=True)
        self.companies_dir.mkdir(parents=True, exist_ok=True)

    def _get_portal_dir(self, portal_family: str) -> Path:
        portal = portal_family.lower().strip()
        pdir = self.portals_dir / portal
        pdir.mkdir(parents=True, exist_ok=True)
        return pdir

    def _resolve_playbook_file(self, portal_family: str) -> Optional[Path]:
        """Resolves active playbook file, automatically migrating flat {portal}.md if present."""
        portal = portal_family.lower().strip()
        pdir = self.portals_dir / portal
        active_playbook = pdir / "playbook.md"

        if active_playbook.exists():
            return active_playbook

        # Backward compatibility: check flat memory/portals/{portal}.md
        flat_file = self.portals_dir / f"{portal}.md"
        if flat_file.exists() and flat_file.is_file():
            # Seed/migrate flat file into the new directory structure
            pdir.mkdir(parents=True, exist_ok=True)
            active_playbook.write_text(flat_file.read_text(encoding="utf-8"), encoding="utf-8")
            logger.info("Migrated legacy %s to %s", flat_file, active_playbook)
            return active_playbook

        # Generic fallback
        generic_file = self.portals_dir / "generic" / "playbook.md"
        if generic_file.exists():
            return generic_file
        flat_generic = self.portals_dir / "generic.md"
        if flat_generic.exists():
            return flat_generic

        return None

    def get_playbook(self, portal_family: str, company: Optional[str] = None) -> str:
        """
        Retrieves the active procedural playbook for a portal family and appends
        company-specific tenant notes if applicable.
        """
        playbook_text = ""
        pb_file = self._resolve_playbook_file(portal_family)
        if pb_file and pb_file.exists():
            try:
                playbook_text += pb_file.read_text(encoding="utf-8").strip() + "\n\n"
            except Exception as e:
                logger.warning("Failed to read playbook %s: %s", pb_file, e)

        # Append company/tenant specific quirks
        if company:
            clean_company = company.lower().strip()
            candidates = [
                self.companies_dir / f"{clean_company}.md",
                self.companies_dir / f"{clean_company.split('.')[0]}.md"
            ]
            for c_file in candidates:
                if c_file.exists():
                    try:
                        tenant_text = c_file.read_text(encoding="utf-8").strip()
                        if tenant_text:
                            playbook_text += f"### Company Tenant Notes ({clean_company}):\n{tenant_text}\n\n"
                            break
                    except Exception as e:
                        logger.warning("Failed to read tenant file %s: %s", c_file, e)

        return playbook_text.strip()

    def ingest_run(
        self,
        portal_family: str,
        domain: str,
        memory_update_block: str,
        outcome: str,
        task_id: str,
        model: str = "",
        engine: str = "agy"
    ) -> None:
        """
        Ingests the end-of-run MEMORY_UPDATE block:
          1. Appends obstacle resolution entry to memory/portals/{portal}/episodes.jsonl.
          2. Appends company-specific quirks to memory/companies/{domain}.md.
          3. Checks adaptive threshold and triggers autonomous distillation if needed.
        """
        if not memory_update_block or not memory_update_block.strip():
            return

        cleaned_block = memory_update_block.strip()
        # If agent declared nothing new, exit early
        if cleaned_block.lower() in ("none", "no new learnings", "n/a", "none."):
            return

        portal = portal_family.lower().strip()
        portal_dir = self._get_portal_dir(portal)
        episodes_file = portal_dir / "episodes.jsonl"
        now = datetime.now(timezone.utc).isoformat()

        # Parse structured observations from the block
        portal_obs, company_obs = _parse_memory_update_sections(cleaned_block)

        # 1. Record portal episode if any observations or code was learned
        if portal_obs:
            episode_entry = {
                "timestamp": now,
                "task_id": task_id,
                "portal": portal,
                "domain": domain,
                "outcome": outcome,
                "model": model,
                "engine": engine,
                "observations": portal_obs
            }
            try:
                with open(episodes_file, "a", encoding="utf-8") as f:
                    f.write(json.dumps(episode_entry, ensure_ascii=False) + "\n")
                logger.info("[memory] Appended episode to %s for task %s", episodes_file, task_id)
            except Exception as e:
                logger.error("Failed to append episode to %s: %s", episodes_file, e)

        # 2. Record company tenant notes if present
        if company_obs and domain:
            company_file = self.companies_dir / f"{domain.lower().strip()}.md"
            formatted_notes = f"\n\n### Discovered Notes ({now[:10]}, Task: {task_id})\n" + "\n".join(f"- {o}" for o in company_obs)
            try:
                if company_file.exists():
                    existing = company_file.read_text(encoding="utf-8")
                    company_file.write_text(existing + formatted_notes, encoding="utf-8")
                else:
                    company_file.write_text(f"# Company Notes: {domain}\n{formatted_notes}", encoding="utf-8")
                logger.info("[memory] Updated company tenant notes in %s", company_file)
            except Exception as e:
                logger.warning("Failed to update company notes %s: %s", company_file, e)

        # 3. Check adaptive threshold and trigger distillation on successful runs
        if outcome in ("READY_FOR_REVIEW", "SUBMITTED"):
            self._check_and_trigger_distillation(portal)

    def _check_and_trigger_distillation(self, portal: str) -> None:
        """Evaluates whether the episodic buffer has reached the complexity threshold."""
        portal_dir = self._get_portal_dir(portal)
        episodes_file = portal_dir / "episodes.jsonl"
        if not episodes_file.exists():
            return

        threshold = PORTAL_THRESHOLDS.get(portal, DEFAULT_THRESHOLD)
        try:
            line_count = 0
            with open(episodes_file, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        line_count += 1
            file_size = episodes_file.stat().st_size

            if line_count >= threshold["max_episodes"] or file_size >= threshold["max_bytes"]:
                logger.info(
                    "[memory] Adaptive threshold triggered for %s (%d episodes, %d bytes vs %s). Starting distillation...",
                    portal, line_count, file_size, threshold
                )
                print(f"\n[memory] Adaptive threshold reached for {portal} ({line_count} episodes). Triggering autonomous reflection & distillation...")
                self.distill(portal)
        except Exception as e:
            logger.warning("Failed checking threshold for %s: %s", portal, e)

    def distill(self, portal: str, preferred_engine: str = "agy") -> Optional[str]:
        """
        Autonomous Distillation Hook:
        Synthesizes all accumulated episodes + current playbook into a fresh,
        deduplicated, high-precision technical guide. Overwrites playbook.md in-place.
        """
        portal = portal.lower().strip()
        portal_dir = self._get_portal_dir(portal)
        playbook_file = portal_dir / "playbook.md"
        episodes_file = portal_dir / "episodes.jsonl"
        archive_file = portal_dir / "episodes.archive.jsonl"

        if not episodes_file.exists():
            logger.info("No episodes file found for distillation of %s", portal)
            return None

        current_playbook = ""
        if playbook_file.exists():
            current_playbook = playbook_file.read_text(encoding="utf-8")

        episodes_text = ""
        try:
            with open(episodes_file, "r", encoding="utf-8") as f:
                raw_episodes = [json.loads(line) for line in f if line.strip()]
            episodes_text = "\n\n".join(
                f"- [Task: {e.get('task_id')} | Outcome: {e.get('outcome')} | Engine: {e.get('engine')}]\n  " +
                "\n  ".join(f"• {obs}" for obs in e.get("observations", []))
                for e in raw_episodes
            )
        except Exception as e:
            logger.error("Failed reading episodes for distillation: %s", e)
            return None

        prompt = f"""You are the Memory Distillation Agent for an autonomous browser application system.
Portal Family: {portal.upper()}

Your task is to synthesize the current procedural playbook and the recent exception observations into an updated, authoritative TECHNICAL GUIDE for future agents navigating {portal} forms.

## CURRENT PLAYBOOK:
\"\"\"
{current_playbook or "None recorded yet."}
\"\"\"

## RECENT EPISODIC OBSERVATIONS & SOLVED BARRIERS:
\"\"\"
{episodes_text}
\"\"\"

## DISTILLATION RULES:
1. Output a structured, technical Markdown guide under 800 words.
2. Group content into clear technical sections:
   - **Authentication & Access Flow** (login, registration, GDPR gates)
   - **Frame Hierarchy & Traversal** (exact iframe IDs/names, parent-child relationships)
   - **Form Structure & Multi-Page Wizards** (steps, pre-advance verification)
   - **Field-Specific Quirks & Tested Call Patterns** (exact selectors, Playwright fill strategies, and any required bare JS browser_evaluate snippets)
   - **Known Traps & What to Avoid**
3. Eliminate duplicate, redundant, or temporary errors.
4. Retain all exact, verified DOM selectors, IDs, and executable JS expressions that solved difficult obstacles.
5. Output ONLY the clean Markdown guide text with no conversational preamble or postscript.
"""

        # Choose execution engine
        new_guide = None
        if preferred_engine == "claude" and shutil.which("claude"):
            try:
                res = subprocess.run(
                    ["claude", "-p", "--model", "haiku", "--effort", "low", "--output-format", "json", "--no-session-persistence"],
                    input=prompt, capture_output=True, text=True, timeout=120, encoding="utf-8"
                )
                if res.returncode == 0:
                    data = json.loads(res.stdout.strip())
                    new_guide = data.get("result") or data.get("response")
            except Exception as e:
                logger.warning("Claude distillation failed, falling back to agy: %s", e)

        if not new_guide and shutil.which("agy"):
            try:
                res = subprocess.run(
                    ["agy", "--model", "gemini-3.6-flash-low", "--output-format", "json", "--dangerously-skip-permissions"],
                    input=prompt, capture_output=True, text=True, timeout=120, encoding="utf-8"
                )
                if res.returncode == 0:
                    data = json.loads(res.stdout.strip())
                    new_guide = data.get("response") or data.get("result")
            except Exception as e:
                logger.error("agy distillation failed: %s", e)

        if new_guide and len(new_guide.strip()) > 100:
            clean_guide = new_guide.strip()
            # Overwrite active playbook
            playbook_file.write_text(clean_guide, encoding="utf-8")
            # Archive episodes and reset active episodes.jsonl
            try:
                with open(archive_file, "a", encoding="utf-8") as af, open(episodes_file, "r", encoding="utf-8") as ef:
                    af.write(ef.read())
                episodes_file.write_text("", encoding="utf-8")
            except Exception as e:
                logger.warning("Failed archiving episodes for %s: %s", portal, e)

            logger.info("[memory] Distillation complete for %s. Active playbook updated (%d chars).", portal, len(clean_guide))
            print(f"\n[memory] Distillation successful for {portal}! Active playbook refreshed and episodic buffer rotated.")
            return clean_guide

        logger.warning("[memory] Distillation yielded no usable output for %s. Keeping current playbook.", portal)
        return None

    # ── Inspection & API Helpers ──────────────────────────────────────────────

    def list_portals(self) -> List[Dict[str, Any]]:
        """Returns metadata for all portals with stored playbooks or episodes."""
        results = []
        portal_names = set()

        # Check subdirectories
        for pdir in self.portals_dir.iterdir():
            if pdir.is_dir():
                portal_names.add(pdir.name.lower())

        # Check flat files
        for f in self.portals_dir.glob("*.md"):
            portal_names.add(f.stem.lower())

        for p in sorted(portal_names):
            pdir = self.portals_dir / p
            pb_file = pdir / "playbook.md" if pdir.exists() else None
            flat_file = self.portals_dir / f"{p}.md"

            has_pb = bool((pb_file and pb_file.exists()) or flat_file.exists())
            ep_file = pdir / "episodes.jsonl" if pdir.exists() else None

            ep_count = 0
            ep_bytes = 0
            if ep_file and ep_file.exists():
                try:
                    with open(ep_file, "r", encoding="utf-8") as ef:
                        ep_count = sum(1 for line in ef if line.strip())
                    ep_bytes = ep_file.stat().st_size
                except Exception:
                    pass

            threshold = PORTAL_THRESHOLDS.get(p, DEFAULT_THRESHOLD)
            results.append({
                "portal": p,
                "has_playbook": has_pb,
                "episode_count": ep_count,
                "episode_bytes": ep_bytes,
                "threshold_episodes": threshold["max_episodes"],
                "threshold_bytes": threshold["max_bytes"],
            })

        return results

    def get_portal_details(self, portal_family: str) -> Dict[str, Any]:
        """Returns the active playbook and recent episodes for a portal."""
        portal = portal_family.lower().strip()
        pb_text = self.get_playbook(portal)
        pdir = self.portals_dir / portal
        ep_file = pdir / "episodes.jsonl"

        recent_episodes = []
        if ep_file.exists():
            try:
                with open(ep_file, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.strip():
                            recent_episodes.append(json.loads(line))
            except Exception as e:
                logger.warning("Error reading episodes for %s: %s", portal, e)

        return {
            "portal": portal,
            "playbook": pb_text,
            "episodes": recent_episodes[-20:],
            "total_episodes": len(recent_episodes)
        }

    # ── Legacy Shim ──────────────────────────────────────────────────────────

    def append_learnings(
        self,
        portal_family: str,
        learnings: str,
        company: Optional[str] = None
    ) -> None:
        """Backward-compatible shim for legacy callers."""
        self.ingest_run(
            portal_family=portal_family,
            domain=company or "",
            memory_update_block=learnings,
            outcome="READY_FOR_REVIEW",
            task_id="legacy"
        )


def _parse_memory_update_sections(block: str) -> tuple[List[str], List[str]]:
    """Parses portal_observations and company_observations from MEMORY_UPDATE block."""
    portal_obs: List[str] = []
    company_obs: List[str] = []

    portal_section = re.search(
        r"portal_observations\s*:\s*\n((?:\s*-\s*.+\n?)*)",
        block, re.IGNORECASE
    )
    company_section = re.search(
        r"company_observations\s*:\s*\n((?:\s*-\s*.+\n?)*)",
        block, re.IGNORECASE
    )

    if portal_section:
        for line in portal_section.group(1).splitlines():
            item = re.sub(r"^\s*-\s*", "", line).strip()
            if item and len(item) > 8:
                portal_obs.append(item)

    if company_section:
        for line in company_section.group(1).splitlines():
            item = re.sub(r"^\s*-\s*", "", line).strip()
            if item and len(item) > 8:
                company_obs.append(item)

    # Fallback: if no structured sections found, treat bullet points as portal observations
    if not portal_obs and not company_obs:
        for line in block.splitlines():
            clean = line.strip().lstrip("-•*").strip()
            if clean and len(clean) > 10 and not clean.startswith("#"):
                portal_obs.append(clean)

    return portal_obs, company_obs


