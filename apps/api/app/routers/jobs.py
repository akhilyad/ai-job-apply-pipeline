"""Job feed scraping, matching, shortlisting, LinkedIn elimination, and automatic CV/Cover Letter drafting."""

from __future__ import annotations

from urllib.parse import urlparse
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.core.deps import CurrentUser, DbSession
from app.models.models import (
    Application,
    BaseCV,
    CandidateProfile,
    PortalCredential,
    ScrapedJob,
    TailoredDocument,
)
from app.services.matcher import score_job_against_profile
from app.services.metering import (
    deduct_tailoring_credit,
    enforce_daily_scrape_cap,
    require_tailoring_credit,
)
from app.services.scraper import scrape_non_linkedin_portal
from app.services.storage import storage_service
from app.services.tailoring import generate_tailored_documents

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class JobIngestItem(BaseModel):
    external_job_id: str
    portal_type: str = "workday"
    portal_domain: str
    company: str
    title: str
    location: str = "Germany"
    employment_type: str = "Full-time"
    posted_label: str = "Posted Today"
    job_url: str
    apply_url: str = ""
    jd_text: str = ""


class JobIngestRequest(BaseModel):
    jobs: list[JobIngestItem]
    auto_draft: bool = False
    min_score: int = 40


class PipelineRunRequest(BaseModel):
    portal_url: str = ""
    portal_type: str = "auto"  # auto | workday | tesla
    location: str = ""
    min_score: int = 40
    limit: int = 10
    auto_draft: bool = True


class DraftShortlistedRequest(BaseModel):
    min_score: int = 40
    limit: int = 10


def _is_linkedin_source(portal_type: str, portal_domain: str, job_url: str) -> bool:
    return (
        (portal_type or "").lower().strip() == "linkedin"
        or "linkedin.com" in (portal_domain or "").lower()
        or "linkedin.com" in (job_url or "").lower()
    )


def _auto_draft_shortlisted(
    db: DbSession,
    tenant_id: str,
    profile: CandidateProfile | None,
    base_cv: BaseCV | None,
    candidate_jobs: list[ScrapedJob],
) -> tuple[list[str], bool, str]:
    """Automatically generate CV + Cover Letter PDFs for shortlisted jobs until credits run out."""
    if profile is None or not candidate_jobs:
        return [], False, ""

    drafted_ids: list[str] = []
    paywall_triggered = False
    paywall_message = ""

    for job in candidate_jobs:
        existing_doc = (
            db.query(TailoredDocument)
            .filter(TailoredDocument.tenant_id == tenant_id, TailoredDocument.job_id == job.id)
            .first()
        )
        if existing_doc is not None:
            continue

        try:
            require_tailoring_credit(db, tenant_id)
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {}
            paywall_triggered = True
            paywall_message = detail.get("message", "No tailoring credits remaining.")
            break

        matched_kw = (job.match_reasoning or {}).get("matched_skills", []) or (profile.skills or [])[:6]
        cv_bytes, cv_pages, cl_bytes, summary = generate_tailored_documents(profile, job, matched_kw)

        cv_key = storage_service.put_bytes(tenant_id, f"tailored/{job.external_job_id}/cv.pdf", cv_bytes)
        cl_key = storage_service.put_bytes(tenant_id, f"tailored/{job.external_job_id}/cover_letter.pdf", cl_bytes)

        doc = TailoredDocument(
            tenant_id=tenant_id,
            job_id=job.id,
            base_cv_id=base_cv.id if base_cv else None,
            cv_object_key=cv_key,
            cover_letter_object_key=cl_key,
            cv_pages=cv_pages,
            tailored_summary=summary,
            keywords_matched=matched_kw,
        )
        db.add(doc)
        deduct_tailoring_credit(db, tenant_id)
        db.flush()
        drafted_ids.append(doc.id)

    db.commit()
    return drafted_ids, paywall_triggered, paywall_message


@router.get("")
def list_jobs(user: CurrentUser, db: DbSession, min_score: int = 0):
    rows = (
        db.query(ScrapedJob)
        .filter(ScrapedJob.tenant_id == user.tenant_id, ScrapedJob.match_score >= min_score)
        .order_by(ScrapedJob.match_score.desc(), ScrapedJob.created_at.desc())
        .all()
    )
    return [
        {
            "id": j.id,
            "external_job_id": j.external_job_id,
            "portal_type": j.portal_type,
            "portal_domain": j.portal_domain,
            "company": j.company,
            "title": j.title,
            "location": j.location,
            "employment_type": j.employment_type,
            "posted_label": j.posted_label,
            "job_url": j.job_url,
            "apply_url": j.apply_url,
            "match_score": j.match_score,
            "match_reasoning": j.match_reasoning,
            "selected": j.selected,
        }
        for j in rows
    ]


@router.post("/ingest")
def ingest_and_score_jobs(payload: JobIngestRequest, user: CurrentUser, db: DbSession):
    """Ingest non-LinkedIn jobs, score/shortlist them, and optionally auto-draft CVs + Cover Letters."""
    filtered_items: list[JobIngestItem] = []
    skipped_linkedin = 0
    for item in payload.jobs:
        if _is_linkedin_source(item.portal_type, item.portal_domain, item.job_url):
            skipped_linkedin += 1
            continue
        filtered_items.append(item)

    if not filtered_items:
        return {
            "ingested": 0,
            "shortlisted": 0,
            "drafted": 0,
            "drafted_doc_ids": [],
            "skipped_linkedin": skipped_linkedin,
            "paywall_triggered": False,
            "paywall_message": "",
        }

    allowed_n = enforce_daily_scrape_cap(db, user.tenant_id, len(filtered_items))
    profile = db.query(CandidateProfile).filter(CandidateProfile.tenant_id == user.tenant_id).first()
    cv = db.query(BaseCV).filter(BaseCV.tenant_id == user.tenant_id).first()

    skills = profile.skills if profile else []
    keywords = profile.target_keywords if profile else []
    cv_text = cv.extracted_text if cv else ""

    saved: list[ScrapedJob] = []
    shortlisted: list[ScrapedJob] = []
    for item in filtered_items[:allowed_n]:
        score, reasoning = score_job_against_profile(item.title, item.jd_text, skills, keywords, cv_text)
        is_shortlisted = score >= payload.min_score and not reasoning.get("gate_warnings")
        existing = (
            db.query(ScrapedJob)
            .filter(
                ScrapedJob.tenant_id == user.tenant_id,
                ScrapedJob.portal_domain == item.portal_domain,
                ScrapedJob.external_job_id == item.external_job_id,
            )
            .first()
        )
        if existing:
            existing.match_score = score
            existing.match_reasoning = reasoning
            existing.jd_text = item.jd_text or existing.jd_text
            if is_shortlisted:
                existing.selected = True
            row = existing
        else:
            row = ScrapedJob(
                tenant_id=user.tenant_id,
                external_job_id=item.external_job_id,
                portal_type=item.portal_type,
                portal_domain=item.portal_domain,
                company=item.company,
                title=item.title,
                location=item.location,
                employment_type=item.employment_type,
                posted_label=item.posted_label,
                job_url=item.job_url,
                apply_url=item.apply_url or item.job_url,
                jd_text=item.jd_text,
                match_score=score,
                match_reasoning=reasoning,
                selected=is_shortlisted,
            )
            db.add(row)
        saved.append(row)
        if is_shortlisted:
            shortlisted.append(row)

    db.commit()
    for row in saved:
        db.refresh(row)

    drafted_ids: list[str] = []
    paywall_triggered = False
    paywall_message = ""
    if payload.auto_draft and shortlisted:
        drafted_ids, paywall_triggered, paywall_message = _auto_draft_shortlisted(
            db, user.tenant_id, profile, cv, shortlisted
        )

    return {
        "ingested": len(saved),
        "shortlisted": len(shortlisted),
        "drafted": len(drafted_ids),
        "drafted_doc_ids": drafted_ids,
        "skipped_linkedin": skipped_linkedin,
        "paywall_triggered": paywall_triggered,
        "paywall_message": paywall_message,
    }


@router.post("/run-pipeline")
def run_scrape_shortlist_and_draft_pipeline(payload: PipelineRunRequest, user: CurrentUser, db: DbSession):
    """Eliminate LinkedIn, scrape Workday & Direct portals, shortlist, and automatically draft CVs + cover letters."""
    if _is_linkedin_source(payload.portal_type, payload.portal_url, payload.portal_url):
        return {
            "scraped": 0,
            "shortlisted": 0,
            "drafted": 0,
            "drafted_doc_ids": [],
            "skipped_linkedin": 1,
            "portal_errors": ["LinkedIn search has been eliminated from the pipeline."],
            "paywall_triggered": False,
            "paywall_message": "",
        }

    profile = db.query(CandidateProfile).filter(CandidateProfile.tenant_id == user.tenant_id).first()
    cv = db.query(BaseCV).filter(BaseCV.tenant_id == user.tenant_id).first()
    creds = db.query(PortalCredential).filter(PortalCredential.tenant_id == user.tenant_id).all()

    location_filter = (payload.location or (profile.country if profile else "") or "Germany").strip()
    skills = profile.skills if profile else []
    keywords = profile.target_keywords if profile else []
    cv_text = cv.extracted_text if cv else ""

    submitted_ext_ids = {
        row[0]
        for row in db.query(Application.external_job_id)
        .filter(Application.tenant_id == user.tenant_id, Application.status == "Submitted")
        .all()
    }

    sources: list[dict] = []
    skipped_linkedin = 0
    if payload.portal_url.strip():
        raw_url = payload.portal_url.strip()
        if not raw_url.startswith("http"):
            raw_url = f"https://{raw_url}"
        domain = urlparse(raw_url).netloc
        ptype = payload.portal_type
        if ptype == "auto":
            ptype = "tesla" if "tesla.com" in domain.lower() else "workday"
        sources.append({"portal_type": ptype, "portal_domain": domain, "search_url": raw_url})
    else:
        for cred in creds:
            if _is_linkedin_source(cred.portal_type, cred.portal_domain, cred.search_url):
                skipped_linkedin += 1
                continue
            sources.append(
                {
                    "portal_type": cred.portal_type,
                    "portal_domain": cred.portal_domain,
                    "search_url": cred.search_url,
                }
            )
        if not sources:
            sources.append(
                {
                    "portal_type": "workday",
                    "portal_domain": "abb.wd3.myworkdayjobs.com",
                    "search_url": "https://abb.wd3.myworkdayjobs.com/en-US/External_Career_Page",
                }
            )

    raw_jobs: list[dict] = []
    portal_errors: list[str] = []
    for src in sources:
        try:
            fetched = scrape_non_linkedin_portal(
                portal_type=src["portal_type"],
                portal_domain=src["portal_domain"],
                search_url=src["search_url"],
                location_filter=location_filter,
                keywords=keywords or skills[:3],
                limit=max(payload.limit * 2, 15),
            )
            raw_jobs.extend(fetched)
        except Exception as exc:
            portal_errors.append(f"{src['portal_domain']}: {exc}")

    # Deduplicate against already submitted jobs and batch duplicates
    seen_keys: set[tuple[str, str]] = set()
    fresh_jobs: list[dict] = []
    for item in raw_jobs:
        ext_id = item.get("external_job_id", "")
        dom = item.get("portal_domain", "")
        if not ext_id or ext_id in submitted_ext_ids or (dom, ext_id) in seen_keys:
            continue
        seen_keys.add((dom, ext_id))
        fresh_jobs.append(item)

    if not fresh_jobs:
        return {
            "scraped": 0,
            "shortlisted": 0,
            "drafted": 0,
            "drafted_doc_ids": [],
            "skipped_linkedin": skipped_linkedin,
            "portal_errors": portal_errors,
            "paywall_triggered": False,
            "paywall_message": "",
        }

    allowed_n = enforce_daily_scrape_cap(db, user.tenant_id, len(fresh_jobs))
    saved: list[ScrapedJob] = []
    shortlisted: list[ScrapedJob] = []

    for item in fresh_jobs[:allowed_n]:
        score, reasoning = score_job_against_profile(
            item["title"], item.get("jd_text", ""), skills, keywords, cv_text
        )
        is_shortlisted = (
            score >= payload.min_score
            and not reasoning.get("gate_warnings")
            and len(shortlisted) < payload.limit
        )
        existing = (
            db.query(ScrapedJob)
            .filter(
                ScrapedJob.tenant_id == user.tenant_id,
                ScrapedJob.portal_domain == item["portal_domain"],
                ScrapedJob.external_job_id == item["external_job_id"],
            )
            .first()
        )
        if existing:
            existing.match_score = score
            existing.match_reasoning = reasoning
            existing.jd_text = item.get("jd_text") or existing.jd_text
            if is_shortlisted:
                existing.selected = True
            row = existing
        else:
            row = ScrapedJob(
                tenant_id=user.tenant_id,
                external_job_id=item["external_job_id"],
                portal_type=item["portal_type"],
                portal_domain=item["portal_domain"],
                company=item["company"],
                title=item["title"],
                location=item.get("location", location_filter),
                employment_type=item.get("employment_type", "Full-time"),
                posted_label=item.get("posted_label", ""),
                job_url=item["job_url"],
                apply_url=item.get("apply_url") or item["job_url"],
                jd_text=item.get("jd_text", ""),
                match_score=score,
                match_reasoning=reasoning,
                selected=is_shortlisted,
            )
            db.add(row)
        saved.append(row)
        if is_shortlisted:
            shortlisted.append(row)

    db.commit()
    for row in saved:
        db.refresh(row)

    drafted_ids: list[str] = []
    paywall_triggered = False
    paywall_message = ""
    if payload.auto_draft and shortlisted:
        drafted_ids, paywall_triggered, paywall_message = _auto_draft_shortlisted(
            db, user.tenant_id, profile, cv, shortlisted
        )

    return {
        "scraped": len(saved),
        "shortlisted": len(shortlisted),
        "drafted": len(drafted_ids),
        "drafted_doc_ids": drafted_ids,
        "skipped_linkedin": skipped_linkedin,
        "portal_errors": portal_errors,
        "paywall_triggered": paywall_triggered,
        "paywall_message": paywall_message,
    }


@router.post("/draft-shortlisted")
def draft_all_shortlisted(payload: DraftShortlistedRequest, user: CurrentUser, db: DbSession):
    """Draft CV + Cover Letter PDFs automatically for all shortlisted/selected non-LinkedIn roles."""
    profile = db.query(CandidateProfile).filter(CandidateProfile.tenant_id == user.tenant_id).first()
    cv = db.query(BaseCV).filter(BaseCV.tenant_id == user.tenant_id).first()
    rows = (
        db.query(ScrapedJob)
        .filter(
            ScrapedJob.tenant_id == user.tenant_id,
            ScrapedJob.portal_type != "linkedin",
            ScrapedJob.match_score >= payload.min_score,
        )
        .order_by(ScrapedJob.match_score.desc(), ScrapedJob.created_at.desc())
        .limit(payload.limit)
        .all()
    )
    for r in rows:
        r.selected = True
    drafted_ids, paywall_triggered, paywall_message = _auto_draft_shortlisted(
        db, user.tenant_id, profile, cv, rows
    )
    return {
        "shortlisted": len(rows),
        "drafted": len(drafted_ids),
        "drafted_doc_ids": drafted_ids,
        "paywall_triggered": paywall_triggered,
        "paywall_message": paywall_message,
    }


@router.patch("/{job_id}/select")
def toggle_select_job(job_id: str, selected: bool, user: CurrentUser, db: DbSession):
    job = db.query(ScrapedJob).filter(ScrapedJob.id == job_id, ScrapedJob.tenant_id == user.tenant_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.selected = selected
    db.commit()
    return {"id": job.id, "selected": job.selected}
