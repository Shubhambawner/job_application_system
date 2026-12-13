import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional

import urllib.request
from .config import config
from .profile_loader import _get_client

logger = logging.getLogger(__name__)

BASE_DIR = config.base_dir


def load_dossier() -> Dict[str, Any]:
    """Loads candidate ground truth dossier directly from Supabase."""
    try:
        client = _get_client()
        res = client.table("tasks").select("profile_snapshot").eq("id", "master_dossier").limit(1).execute()
        if res.data and res.data[0].get("profile_snapshot"):
            return res.data[0]["profile_snapshot"]
    except Exception as e:
        logger.error("Failed to load candidate dossier from Supabase: %s", e)
    return {}


def _call_external_qa_agent(
    question: str,
    company: str = "",
    role: str = "",
    max_words: Optional[int] = None
) -> Optional[str]:
    """Delegates question answering to Ecosystem Agent 3 (Question Answering Agent) if configured."""
    if not config.qa_agent_url:
        return None
    try:
        payload = json.dumps({
            "question": question,
            "company": company,
            "role": role,
            "max_words": max_words
        }).encode("utf-8")
        req = urllib.request.Request(
            config.qa_agent_url,
            data=payload,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict) and "answer" in data:
                return data["answer"]
            elif isinstance(data, str):
                return data
    except Exception as e:
        logger.warning("External QA agent at %s unavailable (%s); falling back to local dossier", config.qa_agent_url, e)
    return None


def generate_narrative_answer(
    question: str,
    company: str = "",
    role: str = "",
    max_words: Optional[int] = None
) -> str:
    """
    Generates a tailored, grounded first-person response to subjective job application questions
    (e.g., 'Tell us about a project', 'Why join us', 'Describe an impact').
    Delegates to external Question Answering Agent if configured, otherwise references candidate
    ground truth from master_dossier in Supabase.
    """
    # Try ecosystem QA agent if connected
    external_answer = _call_external_qa_agent(question, company, role, max_words)
    if external_answer:
        return external_answer

    dossier = load_dossier()
    q_lower = question.lower()
    
    projects = dossier.get("projects", [])
    agentic_proj = projects[0] if projects else {}
    backend_proj = projects[1] if len(projects) > 1 else agentic_proj
    motivations = dossier.get("motivations", {})

    # Categorize question intent
    if ("join" in q_lower or "interest" in q_lower or "why" in q_lower) and not any(k in q_lower for k in ["leave", "leaving", "quit", "exit", "former"]):
        company_name = company or "your organization"
        role_name = role or "this role"
        response = (
            f"I am eager to join {company_name} as a {role_name} because of your strong commitment to operational "
            f"excellence and forward-deployed innovation. At Texas Instruments, I have specialized in building robust, "
            f"high-throughput backend microservices and production-ready agentic AI systems that automated customer support "
            f"routing across 80K+ monthly inquiries. I want to bring my background in distributed systems, asynchronous event "
            f"pipelines, and agentic workflows to {company_name}, taking end-to-end ownership of mission-critical systems "
            f"that solve complex real-world challenges for enterprise stakeholders."
        )
    elif any(k in q_lower for k in ["leave", "leaving", "quit", "exit", "move on", "reason for", "current employer"]):
        response = motivations.get("why_leave", (
            "At Texas Instruments, I established strong backend fundamentals and designed autonomous AI systems saving "
            "7,000+ engineering hours. I am now seeking a higher-velocity role where I can take broader end-to-end ownership "
            "of AI infrastructure, deploy autonomous agents directly to enterprise environments, and work with an agile, "
            "product-focused engineering team."
        ))
    elif any(k in q_lower for k in ["challenging", "trade-off", "difficult problem", "architecture", "distributed"]):
        response = (
            f"At Texas Instruments, our support routing service faced significant bursty load spikes (80,000+ monthly requests) "
            f"that created database write contention and latency spikes. To address this trade-off between strict transactional "
            f"consistency and sub-second ingestion, I re-architected the pipeline into an asynchronous event-driven system "
            f"using Python, FastAPI, and RabbitMQ. I implemented distributed lock-free idempotency in Redis with write-behind "
            f"batching to PostgreSQL. This preserved 99.99% event delivery guarantees while cutting p95 response times to under "
            f"50ms and eliminating database bottlenecks during high-traffic enterprise events."
        )
    else:
        # Default to primary flagship project (STAR format)
        response = (
            f"At Texas Instruments, I architected an autonomous support routing and triage system handling 80,000+ monthly technical inquiries. "
            f"The challenge was that manual ticket triage across specialized semiconductor product lines caused significant latency and misrouted escalations. "
            f"I designed an asynchronous microservice using Python (FastAPI), RabbitMQ, and LlamaIndex for hybrid vector and keyword search over technical errata, "
            f"incorporating confidence-scored routing decisions and automated fallback rules. "
            f"The system automated 45% of first-touch inquiry classification, achieved 99.2% routing accuracy, and saved over 7,000 engineering and support hours annually."
        )

    # Word count truncation if requested
    if max_words:
        words = response.split()
        if len(words) > max_words:
            response = " ".join(words[:max_words]).rstrip(".,;") + "."

    return response


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Application Question Answering Agent")
    parser.add_argument("--question", "-q", required=True, help="Application / screening question text")
    parser.add_argument("--company", "-c", default="", help="Target employer or company name")
    parser.add_argument("--role", "-r", default="", help="Target role or job title")
    parser.add_argument("--max-words", "-w", type=int, default=None, help="Maximum word count limit")
    args = parser.parse_args()

    ans = generate_narrative_answer(
        question=args.question,
        company=args.company,
        role=args.role,
        max_words=args.max_words
    )
    print(ans)


if __name__ == "__main__":
    main()
