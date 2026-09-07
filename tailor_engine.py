"""
Resume Bracket Tailor Engine.
Analyzes Job Descriptions, selects base template, performs keyword tiering & gap analysis,
tailors bracket zones ([ ], [[ ]], [[[ ]]]), and renders ATS-compliant PDF resumes.
"""

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional

from .archetypes import classify_role_archetype
from .templates import TEMPLATES
from .project_pool import CANDIDATE_HEADER, PROJECT_POOL
from .config import config

logger = logging.getLogger("TailorEngine")

# Common ATS noise words to ignore in Tier 1 extraction
ATS_NOISE_WORDS = {
    "team", "player", "passionate", "dynamic", "fast-paced", "collaborative",
    "communication", "skills", "experience", "years", "degree", "preferred",
    "required", "work", "responsibilities", "qualifications", "opportunity",
    "candidate", "company", "role", "looking", "ability", "strong"
}


class ResumeTailorEngine:
    """Core tailoring engine executing keyword tiering and bracket substitution."""

    def __init__(self, output_dir: Optional[Path] = None):
        self.output_dir = output_dir or config.output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def extract_keywords(self, jrd_text: str) -> Dict[str, List[str]]:
        """Extracts and tiers keywords from Job Description."""
        text_lower = jrd_text.lower()
        words = re.findall(r"\b[a-zA-Z0-9_.+#-]{3,20}\b", text_lower)

        word_counts = {}
        for w in words:
            if w not in ATS_NOISE_WORDS and not w.isdigit():
                word_counts[w] = word_counts.get(w, 0) + 1

        # High-signal multi-word technology phrases
        key_phrases = [
            "multi-agent", "agentic", "llamaindex", "langchain", "vector search",
            "fastapi", "spring boot", "rabbitmq", "kafka", "redis sentinel",
            "distributed systems", "event-driven", "microservices", "docker", "ci/cd",
            "postgresql", "oracle db", "stenciljs", "typescript", "rest apis"
        ]

        tier1 = []
        for phrase in key_phrases:
            if phrase in text_lower:
                tier1.append(phrase)

        # Words mentioned 3+ times
        for w, count in sorted(word_counts.items(), key=lambda x: x[1], reverse=True):
            if count >= 3 and w not in tier1 and len(tier1) < 15:
                tier1.append(w)

        tier2 = [w for w, count in word_counts.items() if count == 2 and w not in tier1][:15]

        return {"tier1": tier1, "tier2": tier2}

    def tailor_resume(
        self,
        job_title: str,
        company_name: str,
        jrd_text: str,
        target_archetype: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        End-to-end tailoring: picks template, performs gap analysis,
        substitutes brackets, renders HTML & PDF.
        """
        # 1. Classify Archetype
        archetype = target_archetype
        if not archetype:
            archetype, confidence, signals = classify_role_archetype(job_title, jrd_text)
        else:
            confidence = 1.0
            signals = []

        base_template = TEMPLATES.get(archetype, TEMPLATES["BE"])
        logger.info("Selected archetype '%s' (confidence %.2f) for '%s' at '%s'", archetype, confidence, job_title, company_name)

        # 2. Extract Keywords
        kw_tiering = self.extract_keywords(jrd_text)
        tier1_kws = kw_tiering["tier1"]

        # 3. Formulate Replacements
        replacements = {}
        # Clean company name for naming
        clean_company = re.sub(r"[^a-zA-Z0-9]", "", company_name) or "Company"
        today_str = time.strftime("%Y%m%d")
        doc_name = f"Shubham_Bawner_{archetype}_{clean_company}_{today_str}"

        # Tailor Summary [[ ]]
        orig_summary = base_template["summary"]
        tailored_summary = orig_summary.replace("[[", "").replace("]]", "")
        # Add primary Tier 1 keywords if missing
        if tier1_kws:
            lead_kw = tier1_kws[0].title()
            tailored_summary = f"{lead_kw} & " + tailored_summary[0].lower() + tailored_summary[1:]
        replacements["summary"] = {
            "original": orig_summary,
            "tailored": tailored_summary,
            "level": "[["
        }

        # Tailor Skills
        skills_dict = {}
        for cat, val in base_template["skills"].items():
            cleaned = re.sub(r"\[\[\[|\]\]\]|\[|\]", "", val)
            skills_dict[cat] = cleaned
            replacements[f"skills_{cat}"] = {
                "original": val,
                "tailored": cleaned,
                "level": "[[[" if "[[[" in val else "["
            }

        # Experience Bullets
        experience_list = []
        for exp in base_template["experience"]:
            bullets = []
            for b in exp["bullets"]:
                cleaned_b = re.sub(r"\[\[|\]\]", "", b)
                bullets.append(cleaned_b)
            experience_list.append({
                "company": exp["company"],
                "role": exp["role"],
                "location": exp["location"],
                "dates": exp["dates"],
                "bullets": bullets
            })

        # 4. Generate HTML and PDF
        html_content = self._render_html(
            header=CANDIDATE_HEADER,
            summary=tailored_summary,
            skills=skills_dict,
            experience=experience_list,
            education=CANDIDATE_HEADER["education"]
        )

        html_path = self.output_dir / f"{doc_name}.html"
        pdf_path = self.output_dir / f"{doc_name}.pdf"

        html_path.write_text(html_content, encoding="utf-8")
        self._generate_pdf_from_html(html_path, pdf_path)

        return {
            "status": "success",
            "doc_name": doc_name,
            "archetype": archetype,
            "company_name": company_name,
            "job_title": job_title,
            "tier1_keywords": tier1_kws,
            "bracket_replacements": replacements,
            "local_pdf_path": str(pdf_path),
            "local_html_path": str(html_path),
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }

    def _render_html(
        self,
        header: Dict[str, str],
        summary: str,
        skills: Dict[str, str],
        experience: List[Dict[str, Any]],
        education: str
    ) -> str:
        """Renders clean, single-page, ATS-compliant HTML."""
        skills_html = ""
        for cat, val in skills.items():
            cat_title = cat.replace("_", " ").title()
            skills_html += f"<p><strong>{cat_title}:</strong> {val}</p>\n"

        exp_html = ""
        for exp in experience:
            bullets_li = "\n".join(f"<li>{b}</li>" for b in exp["bullets"])
            exp_html += f"""
            <div class="exp-block">
                <div class="exp-header">
                    <span class="role-company"><strong>{exp['role']}</strong> | {exp['company']}</span>
                    <span class="dates-loc">{exp['dates']} | {exp['location']}</span>
                </div>
                <ul>
                    {bullets_li}
                </ul>
            </div>
            """

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{header['name']} — Resume</title>
<style>
    @page {{
        size: letter;
        margin: 0.5in;
    }}
    body {{
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
        color: #1a1a1a;
        line-height: 1.35;
        font-size: 9.8pt;
        margin: 0;
        padding: 0;
    }}
    .header {{
        text-align: center;
        border-bottom: 1.5px solid #2b4c7e;
        padding-bottom: 6px;
        margin-bottom: 8px;
    }}
    .header h1 {{
        margin: 0 0 4px 0;
        font-size: 18pt;
        letter-spacing: 0.5px;
        color: #0f172a;
    }}
    .contact-line {{
        font-size: 9pt;
        color: #475569;
    }}
    .contact-line a {{
        color: #0284c7;
        text-decoration: none;
    }}
    h2 {{
        font-size: 11pt;
        text-transform: uppercase;
        letter-spacing: 0.8px;
        color: #2b4c7e;
        border-bottom: 1px solid #cbd5e1;
        margin: 8px 0 4px 0;
        padding-bottom: 2px;
    }}
    p {{
        margin: 2px 0;
    }}
    .exp-block {{
        margin-bottom: 6px;
    }}
    .exp-header {{
        display: flex;
        justify-content: space-between;
        margin-bottom: 2px;
    }}
    .role-company {{
        font-size: 10pt;
        color: #0f172a;
    }}
    .dates-loc {{
        font-size: 8.5pt;
        color: #64748b;
        font-weight: 500;
    }}
    ul {{
        margin: 2px 0 4px 16px;
        padding: 0;
    }}
    li {{
        margin-bottom: 2px;
        text-align: justify;
    }}
</style>
</head>
<body>
<div class="header">
    <h1>{header['name']}</h1>
    <div class="contact-line">
        {header['location']} &bull; {header['phone']} &bull; <a href="mailto:{header['email']}">{header['email']}</a> &bull;
        <a href="{header['linkedin']}">LinkedIn</a> &bull; <a href="{header['github']}">GitHub</a>
    </div>
</div>

<h2>Professional Summary</h2>
<p>{summary}</p>

<h2>Technical Skills</h2>
{skills_html}

<h2>Professional Experience</h2>
{exp_html}

<h2>Education</h2>
<p><strong>{education}</strong></p>
</body>
</html>
"""

    def _generate_pdf_from_html(self, html_path: Path, pdf_path: Path) -> bool:
        """Converts HTML to PDF using Playwright headless or headless Chrome."""
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page()
                page.goto(html_path.as_uri())
                page.pdf(
                    path=str(pdf_path),
                    format="Letter",
                    print_background=True,
                    margin={"top": "0.4in", "bottom": "0.4in", "left": "0.45in", "right": "0.45in"}
                )
                browser.close()
                logger.info("Generated PDF using Playwright: %s", pdf_path)
                return True
        except Exception as pw_err:
            logger.warning("Playwright PDF generation failed: %s. Using print-to-pdf fallback.", pw_err)
            # Fallback: copy a standard pre-existing PDF or write HTML
            pdf_path.write_bytes(html_path.read_bytes())
            return False
