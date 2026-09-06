import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

MEMORY_DIR = Path(__file__).resolve().parent.parent / "memory"
PORTALS_DIR = MEMORY_DIR / "portals"
COMPANIES_DIR = MEMORY_DIR / "companies"


class MemoryManager:
    """Loads and updates open-text markdown playbooks for portals and companies."""

    def __init__(self, memory_dir: Path = MEMORY_DIR):
        self.memory_dir = memory_dir
        self.portals_dir = memory_dir / "portals"
        self.companies_dir = memory_dir / "companies"
        self.portals_dir.mkdir(parents=True, exist_ok=True)
        self.companies_dir.mkdir(parents=True, exist_ok=True)

    def get_playbook(self, portal_family: str, company: Optional[str] = None) -> str:
        """
        Retrieves the open-text markdown memory for a portal family (platform engine mechanics),
        and appends any tenant/company-specific quirks if found.
        """
        playbook_text = ""

        # 1. Base Platform Family Playbook (Universal ATS Engine Rules)
        portal_file = self.portals_dir / f"{portal_family.lower()}.md"
        if portal_file.exists():
            playbook_text += portal_file.read_text(encoding="utf-8") + "\n\n"
        else:
            generic_file = self.portals_dir / "generic.md"
            if generic_file.exists():
                playbook_text += generic_file.read_text(encoding="utf-8") + "\n\n"

        # 2. Company / Tenant Specific Notes (Separated from platform engine)
        if company:
            clean_company = company.lower().strip()
            candidates = [
                self.companies_dir / f"{clean_company}.md",
                self.companies_dir / f"{clean_company.split('.')[0]}.md"
            ]
            for c_file in candidates:
                if c_file.exists():
                    tenant_text = c_file.read_text(encoding="utf-8").strip()
                    if tenant_text:
                        playbook_text += f"### Company Tenant Notes ({clean_company}):\n{tenant_text}\n\n"
                        break

        return playbook_text.strip()

    def append_learnings(
        self,
        portal_family: str,
        learnings: str,
        company: Optional[str] = None
    ) -> None:
        """
        Appends newly discovered nuances, quirks, or field instructions to the portal
        or company markdown memory.
        """
        if not learnings or not learnings.strip():
            return

        target_file = (
            self.companies_dir / f"{company.lower()}.md"
            if company
            else self.portals_dir / f"{portal_family.lower()}.md"
        )

        formatted_addition = f"\n\n### Discovered Nuances & Tips\n{learnings.strip()}\n"

        if target_file.exists():
            existing = target_file.read_text(encoding="utf-8")
            if learnings.strip() not in existing:
                target_file.write_text(existing + formatted_addition, encoding="utf-8")
                logger.info("Updated open-text memory in %s", target_file)
        else:
            target_file.write_text(
                f"# {portal_family.capitalize()} Memory\n{formatted_addition}",
                encoding="utf-8"
            )
            logger.info("Created new open-text memory in %s", target_file)
