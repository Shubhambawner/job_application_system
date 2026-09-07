from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from .models import ScrapedJobSummary, ScrapedJobDetail


class BaseJobSource(ABC):
    """
    Abstract interface for all job search and scraping sources
    (LinkedIn, Indeed, Wellfound, Glassdoor, etc.).
    """

    source_name: str

    @abstractmethod
    async def poll_search_feed(
        self,
        search_query_url: str,
        max_pages: int = 1,
        page_delay_range: tuple = (3.0, 7.0)
    ) -> List[ScrapedJobSummary]:
        """
        Stage 1: Polls the search results / listing feed and extracts light card details.
        """
        pass

    @abstractmethod
    async def enrich_job_detail(
        self,
        job_id: str,
        job_url: Optional[str] = None
    ) -> Optional[ScrapedJobDetail]:
        """
        Stage 2: Visits the job detail page and extracts full details:
        company, hiring team contacts, agencies, clean apply URL, and JRD.
        """
        pass
