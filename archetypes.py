"""
Role Archetype Classifier for Resume Bracket Tailoring.
Classifies Job Descriptions into GenAI, BE, or FullStack archetypes.
"""

from typing import Tuple, List

GENAI_SIGNALS = [
    "multi-agent", "agentic", "llm", "rag", "langchain", "llamaindex", "orchestration",
    "ai-native", "generative ai", "genai", "prompt engineering", "embeddings", "vector database",
    "fine-tuning", "inference", "evals", "vlm", "solutions engineer", "forward deployed"
]

BE_SIGNALS = [
    "scalable apis", "event-driven", "distributed systems", "microservices", "reliability",
    "kafka", "rabbitmq", "fastapi", "spring boot", "redis", "postgresql", "oracle",
    "backend", "platform engineer", "data engineering", "airflow", "etl", "ingestion", "high throughput"
]

FULLSTACK_SIGNALS = [
    "frontend", "components", "react", "angular", "stenciljs", "vue", "nextjs",
    "ui/ux", "full stack", "fullstack", "typescript", "tailwind", "client-side"
]


def classify_role_archetype(title: str, jrd_text: str) -> Tuple[str, float, List[str]]:
    """
    Evaluates role title and JD text against archetype signals.
    Returns: (archetype_name, confidence, matching_signals)
    """
    combined = (f"{title} {jrd_text}").lower()

    genai_matches = [s for s in GENAI_SIGNALS if s in combined]
    be_matches = [s for s in BE_SIGNALS if s in combined]
    fs_matches = [s for s in FULLSTACK_SIGNALS if s in combined]

    # Title carries heavy weight
    title_lower = title.lower()
    if any(k in title_lower for k in ["genai", "ai ", "agent", "llm", "machine learning"]):
        return "GenAI", 0.95, genai_matches
    if any(k in title_lower for k in ["full stack", "fullstack", "frontend"]):
        return "FullStack", 0.90, fs_matches
    if any(k in title_lower for k in ["backend", "platform", "systems", "data engineer"]):
        return "BE", 0.90, be_matches

    scores = {
        "GenAI": len(genai_matches) * 1.3,
        "BE": len(be_matches) * 1.0,
        "FullStack": len(fs_matches) * 1.1
    }

    best_archetype = max(scores, key=scores.get)
    if scores[best_archetype] == 0:
        return "BE", 0.5, []  # Default archetype

    total = sum(scores.values())
    confidence = round(scores[best_archetype] / total, 2)
    matches = genai_matches if best_archetype == "GenAI" else (be_matches if best_archetype == "BE" else fs_matches)

    return best_archetype, confidence, matches
