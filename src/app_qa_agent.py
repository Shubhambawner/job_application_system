"""
Application Question Answering Agent (App QA Agent)

Answers subjective, behavioral, and screening questions tailored to the candidate's
verified ground-truth profile and dossier.
"""

from .narrative_copilot import (
    generate_narrative_answer,
    load_dossier,
    _call_external_qa_agent,
    main,
)

__all__ = [
    "generate_narrative_answer",
    "load_dossier",
    "_call_external_qa_agent",
    "main",
]

if __name__ == "__main__":
    main()
