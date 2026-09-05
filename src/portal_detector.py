from urllib.parse import urlparse


def detect_portal(url: str) -> str:
    """Classify a job application URL into a known portal family or 'generic'."""
    parsed = urlparse(url)
    domain = parsed.netloc.lower()

    if "myworkdayjobs.com" in domain or "workday.com" in domain:
        return "workday"
    elif "ashbyhq.com" in domain:
        return "ashby"
    elif "greenhouse.io" in domain:
        return "greenhouse"
    elif "lever.co" in domain:
        return "lever"
    elif "rippling.com" in domain:
        return "rippling"
    elif "taleo.net" in domain:
        return "taleo"
    elif "smartrecruiters.com" in domain:
        return "smartrecruiters"
    elif "zappyhire.com" in domain:
        return "zappyhire"
    else:
        return "generic"
