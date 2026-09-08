"""
Resume Bracket Tailor Engine.
Analyzes Job Descriptions, deterministically selects archetype and sub-type (without LLM),
de-templates the selected bracketed template, and renders an ATS-compliant PDF resume.
LLM customization step is explicitly disabled for now.
"""

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional

from .matcher import SubtypeMatcher
from .templates import RESUME_SUBTYPES
from .project_pool import CANDIDATE_HEADER
from .config import config

# Shared ecosystem imports
import sys
_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))
from shared.resume_customizer import ResumeCustomizerClient

logger = logging.getLogger("TailorEngine")


class ResumeTailorEngine:
    """Core tailoring engine executing sub-type matching, de-templating, and cloud Google Docs PDF export."""

    def __init__(self, output_dir: Optional[Path] = None, enable_llm_customization: bool = False):
        self.output_dir = output_dir or config.output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.client = ResumeCustomizerClient(output_dir=self.output_dir)
        # Architectural hook disabled as per user instruction
        self.enable_llm_customization = enable_llm_customization

    def detemplate(self, text: str) -> str:
        """Strips bracket template markers ([ ], [[ ]], [[[ ]]]) cleanly."""
        cleaned = re.sub(r"\[\[\[|\]\]\]|\[\[|\]\]|\[|\]", "", text)
        return cleaned.strip()

    def tailor_resume(
        self,
        job_title: str,
        company_name: str,
        jrd_text: str,
        forced_subtype: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        1. Matches archetype and sub-type deterministically.
        2. De-templates the sub-type template.
        3. Invokes Google Docs customizer (copy_template_replace_text_bulk) to create
           the cloud Google Doc and export the ATS PDF.
        """
        # 1. Select Sub-type
        if forced_subtype and forced_subtype in RESUME_SUBTYPES:
            subtype_key = forced_subtype
            template = RESUME_SUBTYPES[subtype_key]
            archetype = template["archetype"]
            confidence = 1.0
            scores = {}
        else:
            archetype, subtype_key, confidence, scores = SubtypeMatcher.match(job_title, jrd_text)
            template = RESUME_SUBTYPES[subtype_key]

        logger.info("Matched resume sub-type '%s' (archetype: %s, confidence: %.2f) for '%s' at '%s'", subtype_key, archetype, confidence, job_title, company_name)

        # 2. De-template content
        summary = self.detemplate(template["summary"])

        skills_dict = {}
        for cat, val in template["skills"].items():
            skills_dict[cat] = self.detemplate(val)

        experience_list = []
        for exp in template["experience"]:
            bullets = [self.detemplate(b) for b in exp["bullets"]]
            experience_list.append({
                "company": exp["company"],
                "role": exp["role"],
                "location": exp["location"],
                "dates": exp["dates"],
                "bullets": bullets
            })

        # 3. Architectural Hook for LLM customization (DISABLED for now)
        if self.enable_llm_customization:
            summary, skills_dict, experience_list = self._customise_with_llm(
                summary, skills_dict, experience_list, jrd_text
            )

        # 4. Build Replacements Array matching Claude skill copy_template_replace_text_bulk
        replacements = []

        # Summary replacement
        if "[" in template["summary"]:
            replacements.append({
                "find": template["summary"],
                "replace": summary
            })

        # Skills replacements
        for cat, orig_val in template["skills"].items():
            if "[" in orig_val:
                replacements.append({
                    "find": orig_val,
                    "replace": skills_dict[cat]
                })

        # Experience bullet replacements
        for exp_idx, exp in enumerate(template["experience"]):
            for b_idx, orig_bullet in enumerate(exp["bullets"]):
                if "[" in orig_bullet:
                    replacements.append({
                        "find": orig_bullet,
                        "replace": experience_list[exp_idx]["bullets"][b_idx]
                    })

        # 5. Generate Target Document Name & Call Google Docs Customizer
        clean_company = re.sub(r"[^a-zA-Z0-9]", "", company_name) or "Company"
        today_str = time.strftime("%Y%m%d")
        doc_name = f"Shubham_Bawner_{subtype_key}_{clean_company}_{today_str}"
        source_template = f"{archetype} template"

        customizer_res = self.client.copy_template_replace_text_bulk(
            source=source_template,
            target=doc_name,
            replacements=replacements
        )

        return {
            "status": "success",
            "doc_name": doc_name,
            "archetype": archetype,
            "subtype": subtype_key,
            "subtype_name": template["name"],
            "company_name": company_name,
            "job_title": job_title,
            "confidence": confidence,
            "scores": scores,
            "doc_id": customizer_res.get("doc_id"),
            "edit_url": customizer_res.get("edit_url"),
            "pdf_url": customizer_res.get("pdf_url"),
            "local_pdf_path": customizer_res.get("local_pdf_path"),
            "mode": customizer_res.get("mode"),
            "replacements_applied": customizer_res.get("replacements_applied", []),
            "llm_customization_applied": self.enable_llm_customization,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }

    def _customise_with_llm(self, summary: str, skills: dict, experience: list, jrd_text: str) -> tuple:
        """
        Architectural hook to further customize de-templated content with LLM.
        Disabled by default.
        """
        return summary, skills, experience

    def _render_html(
        self,
        header: Dict[str, str],
        summary: str,
        skills: Dict[str, str],
        experience: List[Dict[str, Any]],
        education: str
    ) -> str:
        """Renders single-page, ATS-compliant HTML."""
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
        margin: 0.45in;
    }}
    body {{
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
        color: #1a1a1a;
        line-height: 1.35;
        font-size: 9.6pt;
        margin: 0;
        padding: 0;
    }}
    .header {{
        text-align: center;
        border-bottom: 1.5px solid #2b4c7e;
        padding-bottom: 5px;
        margin-bottom: 7px;
    }}
    .header h1 {{
        margin: 0 0 3px 0;
        font-size: 17pt;
        letter-spacing: 0.5px;
        color: #0f172a;
    }}
    .contact-line {{
        font-size: 8.8pt;
        color: #475569;
    }}
    .contact-line a {{
        color: #0284c7;
        text-decoration: none;
    }}
    h2 {{
        font-size: 10.5pt;
        text-transform: uppercase;
        letter-spacing: 0.8px;
        color: #2b4c7e;
        border-bottom: 1px solid #cbd5e1;
        margin: 7px 0 3px 0;
        padding-bottom: 2px;
    }}
    p {{
        margin: 2px 0;
    }}
    .exp-block {{
        margin-bottom: 5px;
    }}
    .exp-header {{
        display: flex;
        justify-content: space-between;
        margin-bottom: 2px;
    }}
    .role-company {{
        font-size: 9.8pt;
        color: #0f172a;
    }}
    .dates-loc {{
        font-size: 8.4pt;
        color: #64748b;
        font-weight: 500;
    }}
    ul {{
        margin: 2px 0 3px 15px;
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
        """Converts HTML to PDF using Playwright headless."""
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
            logger.warning("Playwright PDF generation failed: %s", pw_err)
            pdf_path.write_bytes(html_path.read_bytes())
            return False
