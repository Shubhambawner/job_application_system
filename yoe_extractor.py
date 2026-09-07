import re
from typing import Tuple, Optional


# Highly senior title patterns that unequivocally exceed junior/mid-level range (0-3 YOE)
SENIOR_TITLE_PATTERN = re.compile(
    r"\b("
    r"staff\b|"
    r"principal\b|"
    r"director\b|"
    r"vp\b|"
    r"vice\s+president\b|"
    r"head\s+of\b|"
    r"chief\b|"
    r"architect\b|"
    r"engineering\s+manager\b|"
    r"senior\s+manager\b|"
    r"lead\s+architect\b"
    r")",
    re.IGNORECASE
)

# Regex patterns to detect years of experience requirements in JD
YOE_PATTERNS = [
    # "3-5 years of experience", "2 to 4 years experience"
    re.compile(r"\b([0-9]+)\s*(?:-|to)\s*([0-9]+)\s*(?:years?|yrs?)(?:\s+of)?(?:\s+(?:relevant|hands-on|industry|professional|work))?\s+experience\b", re.IGNORECASE),
    # "3+ years of experience", "4+ years experience"
    re.compile(r"\b([0-9]+)\s*\+\s*(?:years?|yrs?)(?:\s+of)?(?:\s+(?:relevant|hands-on|industry|professional|work))?\s+experience\b", re.IGNORECASE),
    # "minimum 4 years of experience", "min 3 years"
    re.compile(r"\bmin(?:imum)?\s*(?:of\s*)?([0-9]+)\s*(?:years?|yrs?)(?:\s+of)?(?:\s+(?:relevant|hands-on|industry|professional|work))?\s+experience\b", re.IGNORECASE),
    # "at least 4 years of experience"
    re.compile(r"\bat\s+least\s*([0-9]+)\s*(?:years?|yrs?)(?:\s+of)?(?:\s+(?:relevant|hands-on|industry|professional|work))?\s+experience\b", re.IGNORECASE),
    # "requires 4 years of experience"
    re.compile(r"\brequires?\s*(?:a\s+minimum\s+of\s*)?([0-9]+)\s*(?:years?|yrs?)(?:\s+of)?(?:\s+(?:relevant|hands-on|industry|professional|work))?\s+experience\b", re.IGNORECASE),
    # Generic "X years of experience"
    re.compile(r"\b([0-9]+)\s*(?:years?|yrs?)\s+of\s+experience\b", re.IGNORECASE),
    # "X+ years in Java/Python/AI"
    re.compile(r"\b([0-9]+)\s*\+\s*(?:years?|yrs?)\s+(?:in|with|using)\b", re.IGNORECASE),
]


class YOEExtractor:
    """
    Deterministic rule and regex-based seniority and experience extractor.
    Enforces the candidate constraint:
    - Target: 0 to 3 years experience (SDE 1, SDE 2, Early Career, Mid-level).
    - Rejects jobs where required minimum YOE > 3 years.
    - Rejects overly senior leadership/staff titles.
    - Optimistically passes if YOE is unspecified.
    """

    def __init__(self, max_yoe: float = 3.0):
        self.max_yoe = max_yoe

    def check_seniority_title(self, title: str) -> Tuple[bool, Optional[str]]:
        """
        Returns (is_acceptable, rejection_reason).
        """
        if not title:
            return True, None

        match = SENIOR_TITLE_PATTERN.search(title)
        if match:
            senior_role = match.group(0).strip()
            return False, f"Title indicates leadership/senior role: '{senior_role}'"

        return True, None

    def extract_min_yoe(self, text: str) -> Optional[float]:
        """
        Scans job description text and extracts the minimum required years of experience.
        Returns float (e.g. 2.0, 5.0) or None if not found.
        """
        if not text:
            return None

        # Clean text
        text_clean = text.replace("\n", " ").replace("\r", " ")
        detected_yoes = []

        for pattern in YOE_PATTERNS:
            for match in pattern.finditer(text_clean):
                groups = match.groups()
                try:
                    val = float(groups[0])
                    # Filter out implausible values (years like 2024 or single digits used for versions)
                    if 0.5 <= val <= 25.0:
                        detected_yoes.append(val)
                except (ValueError, TypeError, IndexError):
                    continue

        if not detected_yoes:
            return None

        # Take the lowest required YOE mentioned for entry threshold
        return min(detected_yoes)

    def evaluate_job_experience(self, title: str, jrd_text: Optional[str] = None) -> Tuple[bool, Optional[float], str]:
        """
        Complete evaluation returning: (is_acceptable, extracted_yoe, explanation)
        """
        # 1. Title Seniority Check
        title_ok, title_reason = self.check_seniority_title(title)
        if not title_ok:
            return False, None, title_reason

        # 2. JRD Experience Extraction
        min_yoe = self.extract_min_yoe(jrd_text or "")
        if min_yoe is not None:
            if min_yoe > self.max_yoe:
                return False, min_yoe, f"Required minimum YOE ({min_yoe} yrs) exceeds max threshold ({self.max_yoe} yrs)"
            return True, min_yoe, f"Required minimum YOE ({min_yoe} yrs) within candidate range (<= {self.max_yoe} yrs)"

        # 3. Optimistic pass if not mentioned
        return True, None, "Experience not explicitly mentioned in JRD (optimistic pass)"
