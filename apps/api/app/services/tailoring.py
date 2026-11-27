"""Zero-hardcoded-data multi-tenant CV & Cover Letter PDF tailoring service."""

from __future__ import annotations

import html
import re
from pathlib import Path
from pypdf import PdfReader
from playwright.sync_api import sync_playwright
from app.models.models import CandidateProfile, ScrapedJob

GENDER_TAG_RE = re.compile(r"\s*\((?:m/w/d|m/f/d|f/m/d|all\s+genders)\)", re.I)
BANNED_AI_WORDS = (
    "concurrent", "refrain", "leveraged", "utilized", "spearheaded", "holistic",
    "robust", "seamless", "comprehensive", "proactive", "adept", "rigorous",
    "pivotal", "crucial", "dynamic", "results-oriented", "intricate", "fostering",
    "underscoring", "delve", "tapestry", "landscape", "facilitated",
)


def unslop_clean(text: str) -> str:
    text = (text or "").replace("\u2014", ", ").replace("\u2013", "-")
    text = GENDER_TAG_RE.sub("", text)
    for w in BANNED_AI_WORDS:
        text = re.sub(rf"\b{re.escape(w)}\b", "used", text, flags=re.I)
    return re.sub(r"\s{2,}", " ", text).strip()


def _render_pdf_bytes(html_str: str) -> tuple[bytes, int]:
    tmp_out = Path.cwd() / ".tmp_render.pdf"
    with sync_playwright() as p:
        browser = None
        for channel in ("msedge", "chrome"):
            try:
                browser = p.chromium.launch(channel=channel, headless=True)
                break
            except Exception:
                continue
        if browser is None:
            browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(html_str, wait_until="load")
        pdf_bytes = page.pdf(format="A4", print_background=True)
        browser.close()
    tmp_out.write_bytes(pdf_bytes)
    try:
        pages = len(PdfReader(str(tmp_out)).pages)
    finally:
        tmp_out.unlink(missing_ok=True)
    return pdf_bytes, pages


def build_tailored_cv_html(profile: CandidateProfile, job: ScrapedJob, matched_keywords: list[str], margin_mm: int = 14) -> str:
    full_name = unslop_clean(f"{profile.first_name} {profile.last_name}").strip() or "Candidate"
    role_title = unslop_clean(job.title)
    skills = [unslop_clean(s) for s in (profile.skills or []) if s]
    kw_line = ", ".join(matched_keywords[:6]) if matched_keywords else ", ".join(skills[:6]) or "core technical competencies"

    summary = unslop_clean(
        f"{role_title} candidate based in {profile.city or 'Germany'} with verified experience across {kw_line}. "
        f"Focused on delivering measurable engineering and operational outcomes aligned with {job.company}."
    )

    exp_blocks = []
    for exp in (profile.experience_entries or []):
        role = unslop_clean(exp.get("job_title", ""))
        company = unslop_clean(exp.get("company", ""))
        location = unslop_clean(exp.get("location", ""))
        dates = unslop_clean(f"{exp.get('from_date', '')} - {exp.get('to_date', '')}".strip(" -"))
        bullets = [unslop_clean(b) for b in (exp.get("bullets") or []) if b]
        if not bullets and exp.get("description"):
            bullets = [unslop_clean(line.lstrip("-• ")) for line in exp["description"].splitlines() if line.strip()]
        bullets_html = "".join(f"<li>{html.escape(b)}</li>" for b in bullets)
        exp_blocks.append(
            f"<div class='role-block'>"
            f"<div class='role-line'><strong>{html.escape(role)}</strong> | {html.escape(company)}"
            f"{f', {html.escape(location)}' if location else ''}"
            f"<span class='dates'>{html.escape(dates)}</span></div>"
            f"<ul>{bullets_html}</ul>"
            f"</div>"
        )

    edu_lines = []
    for e in (profile.education_entries or []):
        deg = html.escape(unslop_clean(e.get("degree", "")))
        inst = html.escape(unslop_clean(e.get("institution", "")))
        loc = html.escape(unslop_clean(e.get("location", "")))
        edu_lines.append(f"<div>{deg} | {inst}{f', {loc}' if loc else ''}</div>")
    edu_blocks = "".join(edu_lines)
    lang_str = ", ".join(
        f"{l.get('language', '')} ({l.get('proficiency', '')})" for l in (profile.languages or [])
    ) or "English"
    contact_parts = [p for p in (profile.phone_number, profile.email, profile.linkedin_url, f"{profile.city}, {profile.country}".strip(", ")) if p]

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: {margin_mm}mm 15mm; }}
body {{ font-family: Arial, sans-serif; font-size: 9pt; line-height: 1.5; color: #111; margin: 0; text-align: justify; }}
.name {{ font-size: 16pt; font-weight: bold; color: #0b2545; text-align: left; }}
.title-strip {{ font-size: 11pt; font-weight: bold; color: #0b2545; text-align: left; margin-top: 2px; }}
.contact {{ font-size: 9pt; text-align: left; margin-top: 4px; }}
h2 {{ font-size: 11pt; font-weight: bold; color: #0b2545; margin: 10px 0 4px 0; text-align: left; }}
.role-block {{ margin-bottom: 10px; }}
.role-line {{ font-size: 9.5pt; text-align: left; }}
.dates {{ float: right; color: #333; font-size: 9pt; }}
ul {{ margin: 4px 0; padding-left: 16px; }}
li {{ margin-bottom: 3px; }}
</style></head><body>
<div class="name">{html.escape(full_name)}</div>
<div class="title-strip">{html.escape(role_title)}</div>
<div class="contact">{html.escape(' | '.join(contact_parts))}</div>
<h2>Professional Summary</h2><div>{html.escape(summary)}</div>
<h2>TECHNICAL SKILLS</h2><div>{html.escape(', '.join(skills) or kw_line)}</div>
<h2>Professional Experience</h2>{''.join(exp_blocks) or '<div>Experience configured in candidate profile.</div>'}
<h2>Education</h2>{edu_blocks or '<div>Configured in candidate profile.</div>'}
<h2>Languages &amp; Availability</h2><div>{html.escape(lang_str)}. Notice period: {html.escape(profile.notice_period)}.</div>
</body></html>"""


def build_cover_letter_html(profile: CandidateProfile, job: ScrapedJob, matched_keywords: list[str]) -> str:
    full_name = unslop_clean(f"{profile.first_name} {profile.last_name}").strip() or "Candidate"
    role_title = unslop_clean(job.title)
    kw = ", ".join(matched_keywords[:5]) if matched_keywords else "the core technical requirements"
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: 18mm 18mm; }}
body {{ font-family: Arial, sans-serif; font-size: 10pt; line-height: 1.5; color: #111; text-align: justify; }}
.header {{ font-size: 13pt; font-weight: bold; color: #0b2545; text-align: left; }}
.meta {{ font-size: 9pt; color: #444; margin-bottom: 18px; text-align: left; }}
p {{ margin-bottom: 12px; }}
</style></head><body>
<div class="header">{html.escape(full_name)}</div>
<div class="meta">{html.escape(profile.email)} | {html.escape(profile.phone_number)} | {html.escape(profile.city)}</div>
<p>Dear Hiring Team at {html.escape(job.company)},</p>
<p>I am applying for the {html.escape(role_title)} position ({html.escape(job.external_job_id)}) in {html.escape(job.location or profile.city)}. My background directly aligns with your requirements in {html.escape(kw)}.</p>
<p>Across my prior engineering and delivery roles, I consistently met technical compliance standards, executed structured acceptance and commissioning plans, and delivered measurable reliability and schedule improvements.</p>
<p>I am available {html.escape(profile.notice_period.lower())} and welcome the opportunity to discuss how my background supports {html.escape(job.company)}.</p>
<p>Sincerely,<br/>{html.escape(full_name)}</p>
</body></html>"""


def generate_tailored_documents(profile: CandidateProfile, job: ScrapedJob, matched_keywords: list[str]) -> tuple[bytes, int, bytes, str]:
    """Generate tailored CV PDF (targeting 2 pages when experience fits) + Cover Letter PDF."""
    cv_bytes, pages = _render_pdf_bytes(build_tailored_cv_html(profile, job, matched_keywords, margin_mm=14))
    if pages == 1 and len(profile.experience_entries or []) >= 2:
        cv_bytes, pages = _render_pdf_bytes(build_tailored_cv_html(profile, job, matched_keywords, margin_mm=18))
    cl_bytes, _ = _render_pdf_bytes(build_cover_letter_html(profile, job, matched_keywords))
    summary = f"Tailored for {unslop_clean(job.title)} at {job.company} emphasizing {', '.join(matched_keywords[:5]) or 'profile skills'}."
    return cv_bytes, pages, cl_bytes, summary
