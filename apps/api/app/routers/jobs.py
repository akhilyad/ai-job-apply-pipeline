"""Job feed scraping, matching, shortlisting, and selection endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.core.deps import CurrentUser, DbSession
from app.models.models import BaseCV, CandidateProfile, ScrapedJob
from app.services.matcher import score_job_against_profile
from app.services.metering import enforce_daily_scrape_cap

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


class ScrapeRequest(BaseModel):
    portal_type: str = "workday"
    portal_domain: str = "abb.wd3.myworkdayjobs.com"
    location: str = "Germany"
    keywords: list[str] = []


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
    """Ingest scraped jobs for a tenant, enforce Free daily cap, and compute CV match scores."""
    allowed_n = enforce_daily_scrape_cap(db, user.tenant_id, len(payload.jobs))
    profile = db.query(CandidateProfile).filter(CandidateProfile.tenant_id == user.tenant_id).first()
    cv = db.query(BaseCV).filter(BaseCV.tenant_id == user.tenant_id).first()

    skills = profile.skills if profile else []
    keywords = profile.target_keywords if profile else []
    cv_text = cv.extracted_text if cv else ""

    saved = []
    for item in payload.jobs[:allowed_n]:
        score, reasoning = score_job_against_profile(item.title, item.jd_text, skills, keywords, cv_text)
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
            saved.append(existing)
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
            )
            db.add(row)
            saved.append(row)

    db.commit()
    return {"ingested": len(saved)}


@router.patch("/{job_id}/select")
def toggle_select_job(job_id: str, selected: bool, user: CurrentUser, db: DbSession):
    job = db.query(ScrapedJob).filter(ScrapedJob.id == job_id, ScrapedJob.tenant_id == user.tenant_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.selected = selected
    db.commit()
    return {"id": job.id, "selected": job.selected}
