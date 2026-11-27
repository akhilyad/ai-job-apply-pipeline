"""Tailoring Studio: generate, preview, and download tailored CV & Cover Letter PDFs."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from app.core.deps import CurrentUser, DbSession
from app.models.models import BaseCV, CandidateProfile, ScrapedJob, TailoredDocument
from app.services.metering import deduct_tailoring_credit, require_tailoring_credit
from app.services.storage import storage_service
from app.services.tailoring import generate_tailored_documents

router = APIRouter(prefix="/api/tailoring", tags=["tailoring"])


class TailorRequest(BaseModel):
    job_id: str
    base_cv_id: str | None = None


@router.get("")
def list_tailored_docs(user: CurrentUser, db: DbSession):
    rows = db.query(TailoredDocument).filter(TailoredDocument.tenant_id == user.tenant_id).order_by(TailoredDocument.created_at.desc()).all()
    jobs = {j.id: j for j in db.query(ScrapedJob).filter(ScrapedJob.tenant_id == user.tenant_id).all()}
    return [
        {
            "id": d.id,
            "job_id": d.job_id,
            "external_job_id": jobs[d.job_id].external_job_id if d.job_id in jobs else "",
            "company": jobs[d.job_id].company if d.job_id in jobs else "",
            "role": jobs[d.job_id].title if d.job_id in jobs else "",
            "cv_pages": d.cv_pages,
            "tailored_summary": d.tailored_summary,
            "keywords_matched": d.keywords_matched,
            "cv_download_url": f"/api/tailoring/{d.id}/download/cv",
            "cover_letter_download_url": f"/api/tailoring/{d.id}/download/cover_letter",
            "created_at": d.created_at.isoformat(),
        }
        for d in rows
    ]


@router.post("/generate")
def generate_tailored(payload: TailorRequest, user: CurrentUser, db: DbSession):
    require_tailoring_credit(db, user.tenant_id)

    job = db.query(ScrapedJob).filter(ScrapedJob.id == payload.job_id, ScrapedJob.tenant_id == user.tenant_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    profile = db.query(CandidateProfile).filter(CandidateProfile.tenant_id == user.tenant_id).first()
    if not profile:
        raise HTTPException(status_code=400, detail="Complete candidate profile onboarding first")

    base_cv = (
        db.query(BaseCV).filter(BaseCV.id == payload.base_cv_id, BaseCV.tenant_id == user.tenant_id).first()
        if payload.base_cv_id
        else db.query(BaseCV).filter(BaseCV.tenant_id == user.tenant_id).first()
    )

    matched_kw = (job.match_reasoning or {}).get("matched_skills", []) or (profile.skills or [])[:6]
    cv_bytes, cv_pages, cl_bytes, summary = generate_tailored_documents(profile, job, matched_kw)

    cv_key = storage_service.put_bytes(user.tenant_id, f"tailored/{job.external_job_id}/cv.pdf", cv_bytes)
    cl_key = storage_service.put_bytes(user.tenant_id, f"tailored/{job.external_job_id}/cover_letter.pdf", cl_bytes)

    doc = TailoredDocument(
        tenant_id=user.tenant_id,
        job_id=job.id,
        base_cv_id=base_cv.id if base_cv else None,
        cv_object_key=cv_key,
        cover_letter_object_key=cl_key,
        cv_pages=cv_pages,
        tailored_summary=summary,
        keywords_matched=matched_kw,
    )
    db.add(doc)
    # Deduct 1 credit ONLY after PDFs are generated and stored
    deduct_tailoring_credit(db, user.tenant_id)
    db.commit()
    db.refresh(doc)

    return {
        "id": doc.id,
        "job_id": doc.job_id,
        "cv_pages": doc.cv_pages,
        "tailored_summary": doc.tailored_summary,
        "keywords_matched": doc.keywords_matched,
        "cv_download_url": f"/api/tailoring/{doc.id}/download/cv",
        "cover_letter_download_url": f"/api/tailoring/{doc.id}/download/cover_letter",
    }


@router.get("/{doc_id}/download/{doc_type}")
def download_tailored_pdf(doc_id: str, doc_type: str, user: CurrentUser, db: DbSession):
    doc = db.query(TailoredDocument).filter(TailoredDocument.id == doc_id, TailoredDocument.tenant_id == user.tenant_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Tailored document not found")
    key = doc.cv_object_key if doc_type == "cv" else doc.cover_letter_object_key
    pdf_bytes = storage_service.get_bytes(user.tenant_id, key)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{doc_type}_{doc_id}.pdf"'},
    )
