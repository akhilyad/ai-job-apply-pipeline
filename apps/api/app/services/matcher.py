"""Multi-tenant job matcher & shortlisting engine driven by each user's CV and profile."""

from __future__ import annotations

import re

EXCLUDE_EMPLOYMENT_TERMS = (
    "intern ", "internship", "working student", "werkstudent",
    "part-time", "part time", "teilzeit", "apprentice", "ausbildung",
    "praktikum", "dual study", "duales studium",
)

HARD_GATE_PATTERNS = [
    ("Requires C1+/Native German", re.compile(r"(verhandlungssicher|muttersprache|\bc1\b|\bc2\b|native\s+german|fluent\s+german)", re.I)),
    ("Requires German Trade Cert", re.compile(r"elektrofachkraft", re.I)),
]


def score_job_against_profile(
    title: str,
    jd_text: str,
    profile_skills: list[str],
    target_keywords: list[str],
    base_cv_text: str = "",
) -> tuple[int, dict]:
    """Score a job 0-100 against a tenant's uploaded CV, skills, and target keywords."""
    title_l = (title or "").lower()
    jd_l = (jd_text or "").lower()
    cv_l = (base_cv_text or "").lower()

    if any(ex in title_l for ex in EXCLUDE_EMPLOYMENT_TERMS):
        return 0, {"matched_skills": [], "gate_warnings": ["Excluded non-full-time role"], "summary": "Excluded non-full-time title."}

    gate_warnings = [label for label, pat in HARD_GATE_PATTERNS if pat.search(jd_text or "")]

    candidate_terms = list(dict.fromkeys([t.strip() for t in (*target_keywords, *profile_skills) if t and len(t.strip()) >= 2]))
    if not candidate_terms and cv_l:
        tokens = re.findall(r"[A-Za-z][A-Za-z0-9+/.-]{2,}", base_cv_text)
        candidate_terms = list(dict.fromkeys(tokens[:30]))

    title_matches = [t for t in candidate_terms if t.lower() in title_l]
    jd_matches = [t for t in candidate_terms if t.lower() in jd_l]
    unique_matches = list(dict.fromkeys([*title_matches, *jd_matches]))

    raw_score = min(100, 20 + len(title_matches) * 18 + len(jd_matches) * 7) if unique_matches else 15
    if gate_warnings:
        raw_score = max(5, raw_score - 35)

    summary = (
        f"Matched {len(unique_matches)} skill/keyword(s): {', '.join(unique_matches[:6])}."
        if unique_matches
        else "Low keyword overlap with uploaded CV profile."
    )
    return raw_score, {
        "matched_skills": unique_matches[:12],
        "gate_warnings": gate_warnings,
        "summary": summary,
    }
