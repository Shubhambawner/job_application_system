"""
Semantic & Keyword-based Sub-type Matching Engine for Resume Tailoring.
Selects archetype and sub-type deterministically without requiring an LLM.
Uses smart token matching with word stemming and title weighting.
"""

import re
from typing import Tuple, Dict, Any, List
from .archetypes import classify_role_archetype
from .templates import RESUME_SUBTYPES


class SubtypeMatcher:
    """Matches a job title and description to the best resume archetype and sub-type."""

    @staticmethod
    def match(job_title: str, jrd_text: str) -> Tuple[str, str, float, Dict[str, int]]:
        """
        1. Classifies role archetype (GenAI, BE, FullStack).
        2. Scores all sub-types within that archetype using keyword overlap and title weighting.
        Returns: (archetype, subtype_key, confidence, all_scores)
        """
        # Step 1: Match Archetype
        archetype, arch_conf, _ = classify_role_archetype(job_title, jrd_text)

        # Step 2: Match Sub-type within Archetype
        text_lower = f"{job_title} {jrd_text}".lower()
        title_lower = job_title.lower()
        words = set(re.findall(r"\b[a-zA-Z0-9_-]+\b", text_lower))
        stemmed_words = {w.rstrip("s") for w in words}

        scores: Dict[str, int] = {}
        for key, template in RESUME_SUBTYPES.items():
            if template["archetype"] != archetype:
                continue

            score = 0
            for kw in template["keywords"]:
                kw_lower = kw.lower()
                kw_stem = kw_lower.rstrip("s")

                # Check multi-word phrase or token in text
                if kw_lower in text_lower or kw_stem in text_lower or kw_stem in stemmed_words:
                    # Matches in title get 4x weight
                    weight = 4 if (kw_lower in title_lower or kw_stem in title_lower) else 1
                    # Multi-word matches get higher score
                    phrase_mult = 2 if (" " in kw_lower or "-" in kw_lower) else 1
                    score += weight * phrase_mult

            scores[key] = score

        if not scores:
            default_sub = f"{archetype}-distributed-systems" if archetype == "BE" else (
                f"{archetype}-agentic-rag" if archetype == "GenAI" else f"{archetype}-component-systems"
            )
            return archetype, default_sub, 0.5, {}

        best_subtype = max(scores, key=scores.get)
        total_score = sum(scores.values()) or 1
        confidence = round(scores[best_subtype] / total_score, 2) if total_score > 0 else 0.5

        return archetype, best_subtype, confidence, scores
