from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime


@dataclass
class CompanyData:
    name: str
    url: Optional[str] = None
    domain: Optional[str] = None
    logo_url: Optional[str] = None
    description: Optional[str] = None


@dataclass
class HiringAgencyData:
    name: str
    url: Optional[str] = None
    domain: Optional[str] = None
    logo_url: Optional[str] = None


@dataclass
class ContactData:
    name: str
    linkedin_url: Optional[str] = None
    headline: Optional[str] = None
    avatar_url: Optional[str] = None
    contact_type: str = "in_house_hr"  # "in_house_hr", "agency_recruiter", "other"
    company_name: Optional[str] = None
    agency_name: Optional[str] = None
    role_in_job: str = "job_poster"  # "job_poster", "people_to_reach_out", "hiring_team"
    email: Optional[str] = None


@dataclass
class ScrapedJobSummary:
    job_id: str
    title: str
    company_name: str
    location: Optional[str] = None
    posted_relative: Optional[str] = None
    easy_apply: bool = False
    verified: bool = False
    logo_url: Optional[str] = None
    raw_data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ScrapedJobDetail:
    job_id: str
    title: str
    company: CompanyData
    agency: Optional[HiringAgencyData] = None
    location: Optional[str] = None
    workplace_type: str = "Unknown"  # "On-site", "Hybrid", "Remote"
    employment_type: Optional[str] = None
    posted_time_raw: Optional[str] = None
    applicant_count: Optional[str] = None
    easy_apply: bool = False
    apply_url: str = ""
    raw_apply_url: Optional[str] = None
    jrd_text: Optional[str] = None
    contacts: List[ContactData] = field(default_factory=list)
    similar_jobs: List[Dict[str, Any]] = field(default_factory=list)
    source: str = "linkedin"
    extracted_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)
