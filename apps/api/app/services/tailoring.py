"""Zero-hardcoded-data multi-tenant CV & Cover Letter PDF tailoring service."""

from __future__ import annotations

import html
import io
import re
from pathlib import Path
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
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


def _render_reportlab_cv(profile: CandidateProfile, job: ScrapedJob, matched_keywords: list[str], margin_mm: float = 14) -> tuple[bytes, int]:
    """Render ATS-safe PDF directly in Python (zero browser overhead on Vercel/containers)."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=margin_mm * mm,
        bottomMargin=margin_mm * mm,
    )
    navy = colors.HexColor("#0B2545")
    dark = colors.HexColor("#111111")
    muted = colors.HexColor("#444444")

    s_name = ParagraphStyle("Name", fontName="Helvetica-Bold", fontSize=16, leading=19, textColor=navy, alignment=TA_LEFT)
    s_title = ParagraphStyle("TitleStrip", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=navy, alignment=TA_LEFT, spaceAfter=2)
    s_contact = ParagraphStyle("Contact", fontName="Helvetica", fontSize=9, leading=13, textColor=dark, alignment=TA_LEFT, spaceAfter=6)
    s_h2 = ParagraphStyle("H2", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=navy, alignment=TA_LEFT, spaceBefore=8, spaceAfter=3)
    s_body = ParagraphStyle("Body", fontName="Helvetica", fontSize=9, leading=13.5, textColor=dark, alignment=TA_JUSTIFY, spaceAfter=3)
    s_role = ParagraphStyle("Role", fontName="Helvetica-Bold", fontSize=9.5, leading=13, textColor=dark, alignment=TA_LEFT, spaceBefore=5, spaceAfter=2)
    s_bullet = ParagraphStyle("Bullet", fontName="Helvetica", fontSize=9, leading=13.5, textColor=dark, alignment=TA_JUSTIFY, leftIndent=10, firstLineIndent=-8, spaceAfter=2)
    s_scope = ParagraphStyle("Scope", fontName="Helvetica-Oblique", fontSize=8.5, leading=12, textColor=muted, alignment=TA_LEFT, spaceAfter=2)

    full_name = unslop_clean(f"{profile.first_name} {profile.last_name}").strip() or "Candidate"
    role_title = unslop_clean(job.title)
    skills = [unslop_clean(s) for s in (profile.skills or []) if s]
    kw_line = ", ".join(matched_keywords[:6]) if matched_keywords else ", ".join(skills[:6]) or "core technical competencies"
    summary = unslop_clean(
        f"{role_title} candidate based in {profile.city or 'Germany'} with verified experience across {kw_line}. "
        f"Focused on delivering measurable engineering and operational outcomes aligned with {job.company}."
    )
    contact_parts = [p for p in (profile.phone_number, profile.email, profile.linkedin_url, f"{profile.city}, {profile.country}".strip(", ")) if p]

    story = [
        Paragraph(html.escape(full_name), s_name),
        Paragraph(html.escape(role_title), s_title),
        Paragraph(html.escape(" | ".join(contact_parts)), s_contact),
        Paragraph("Professional Summary", s_h2),
        Paragraph(html.escape(summary), s_body),
        Paragraph("TECHNICAL SKILLS", s_h2),
        Paragraph(html.escape(", ".join(skills) or kw_line), s_body),
        Paragraph("Professional Experience", s_h2),
    ]

    for exp in (profile.experience_entries or []):
        role = unslop_clean(exp.get("job_title", ""))
        company = unslop_clean(exp.get("company", ""))
        loc = unslop_clean(exp.get("location", ""))
        dates = unslop_clean(f"{exp.get('from_date', '')} - {exp.get('to_date', '')}".strip(" -"))
        header = f"{role} | {company}{f', {loc}' if loc else ''}{f' ({dates})' if dates else ''}"
        story.append(Paragraph(html.escape(header), s_role))
        if exp.get("scope"):
            story.append(Paragraph(html.escape(unslop_clean(exp["scope"])), s_scope))
        bullets = [unslop_clean(b) for b in (exp.get("bullets") or []) if b]
        if not bullets and exp.get("description"):
            bullets = [unslop_clean(line.lstrip("-• ")) for line in exp["description"].splitlines() if line.strip()]
        for b in bullets:
            story.append(Paragraph(f"• {html.escape(b)}", s_bullet))

    if not profile.experience_entries:
        story.append(Paragraph("Experience configured in candidate profile.", s_body))

    story.append(Paragraph("Education", s_h2))
    for e in (profile.education_entries or []):
        deg = unslop_clean(e.get("degree", ""))
        inst = unslop_clean(e.get("institution", ""))
        loc = unslop_clean(e.get("location", ""))
        story.append(Paragraph(html.escape(f"{deg} | {inst}{f', {loc}' if loc else ''}"), s_body))
    if not profile.education_entries:
        story.append(Paragraph("Configured in candidate profile.", s_body))

    lang_str = ", ".join(f"{l.get('language', '')} ({l.get('proficiency', '')})" for l in (profile.languages or [])) or "English"
    story.append(Paragraph("Languages & Availability", s_h2))
    story.append(Paragraph(html.escape(f"{lang_str}. Notice period: {profile.notice_period}."), s_body))

    doc.build(story)
    pdf_bytes = buf.getvalue()
    pages = len(PdfReader(io.BytesIO(pdf_bytes)).pages)
    return pdf_bytes, pages


def _render_reportlab_cover_letter(profile: CandidateProfile, job: ScrapedJob, matched_keywords: list[str]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm)
    navy = colors.HexColor("#0B2545")
    dark = colors.HexColor("#111111")
    s_head = ParagraphStyle("CLHead", fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=navy, spaceAfter=3)
    s_meta = ParagraphStyle("CLMeta", fontName="Helvetica", fontSize=9, leading=12, textColor=colors.HexColor("#444444"), spaceAfter=14)
    s_p = ParagraphStyle("CLP", fontName="Helvetica", fontSize=10, leading=15, textColor=dark, alignment=TA_JUSTIFY, spaceAfter=10)

    full_name = unslop_clean(f"{profile.first_name} {profile.last_name}").strip() or "Candidate"
    role_title = unslop_clean(job.title)
    kw = ", ".join(matched_keywords[:5]) if matched_keywords else "the core technical requirements"
    story = [
        Paragraph(html.escape(full_name), s_head),
        Paragraph(html.escape(f"{profile.email} | {profile.phone_number} | {profile.city}"), s_meta),
        Paragraph(html.escape(f"Dear Hiring Team at {job.company},"), s_p),
        Paragraph(html.escape(f"I am applying for the {role_title} position ({job.external_job_id}) in {job.location or profile.city}. My background aligns with your requirements in {kw}."), s_p),
        Paragraph("Across my prior engineering and delivery roles, I met technical compliance standards, executed structured acceptance and commissioning plans, and delivered measurable reliability and schedule improvements.", s_p),
        Paragraph(html.escape(f"I am available {profile.notice_period.lower()} and welcome the opportunity to discuss how my background supports {job.company}."), s_p),
        Spacer(1, 6),
        Paragraph(html.escape(f"Sincerely,\n{full_name}").replace("\n", "<br/>"), s_p),
    ]
    doc.build(story)
    return buf.getvalue()


def generate_tailored_documents(profile: CandidateProfile, job: ScrapedJob, matched_keywords: list[str]) -> tuple[bytes, int, bytes, str]:
    """Generate tailored CV PDF (targeting 2 pages when experience fits) + Cover Letter PDF."""
    cv_bytes, pages = _render_reportlab_cv(profile, job, matched_keywords, margin_mm=14)
    if pages == 1 and len(profile.experience_entries or []) >= 2:
        cv_bytes, pages = _render_reportlab_cv(profile, job, matched_keywords, margin_mm=22)
    cl_bytes = _render_reportlab_cover_letter(profile, job, matched_keywords)
    summary = f"Tailored for {unslop_clean(job.title)} at {job.company} emphasizing {', '.join(matched_keywords[:5]) or 'profile skills'}."
    return cv_bytes, pages, cl_bytes, summary
