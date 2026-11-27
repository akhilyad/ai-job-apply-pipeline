"""Auto-Apply Queue, Human-in-the-Loop Resume, and Application Tracker / CSV Export."""

from __future__ import annotations

import csv
import io
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from app.core.deps import CurrentUser, DbSession
from app.models.models import Application, ScrapedJob, ScreeningQA, TailoredDocument
from app.services.metering import require_auto_apply_credit
from app.workers.dispatcher import enqueue_auto_apply

router = APIRouter(prefix="/api/applications", tags=["applications"])


class QueueApplyRequest(BaseModel):
    job_id: str
    tailored_doc_id: str


class ResumeInputRequest(BaseModel):
    answer: str
    save_scope: str = "company"  # company | global


@router.get("")
def list_applications(user: CurrentUser, db: DbSession, status: str | None = None):
    q = db.query(Application).filter(Application.tenant_id == user.tenant_id)
    if status:
        q = q.filter(Application.status == status)
    rows = q.order_by(Application.created_at.desc()).all()
    return [
        {
            "id": a.id,
            "job_id": a.job_id,
            "tailored_doc_id": a.tailored_doc_id,
            "external_job_id": a.external_job_id,
            "company": a.company,
            "role": a.role,
            "portal": a.portal,
            "status": a.status,
            "queue_tier": a.queue_tier,
            "step_logs": a.step_logs,
            "pending_question": a.pending_question,
            "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
            "created_at": a.created_at.isoformat(),
            "cv_url": f"/api/tailoring/{a.tailored_doc_id}/download/cv" if a.tailored_doc_id else None,
            "cover_letter_url": f"/api/tailoring/{a.tailored_doc_id}/download/cover_letter" if a.tailored_doc_id else None,
        }
        for a in rows
    ]


@router.post("/queue")
def queue_application(payload: QueueApplyRequest, user: CurrentUser, db: DbSession):
    cfg = require_auto_apply_credit(db, user.tenant_id)
    job = db.query(ScrapedJob).filter(ScrapedJob.id == payload.job_id, ScrapedJob.tenant_id == user.tenant_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    doc = db.query(TailoredDocument).filter(TailoredDocument.id == payload.tailored_doc_id, TailoredDocument.tenant_id == user.tenant_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Tailored document not found")

    queue_tier = "max_priority" if cfg["priority_queue"] else "standard"
    app_row = Application(
        tenant_id=user.tenant_id,
        job_id=job.id,
        tailored_doc_id=doc.id,
        external_job_id=job.external_job_id,
        company=job.company,
        role=job.title,
        portal=job.portal_type,
        status="Queued",
        queue_tier=queue_tier,
        step_logs=[],
    )
    db.add(app_row)
    db.commit()
    db.refresh(app_row)

    enqueue_auto_apply(app_row.id, user.tenant_id, priority=cfg["priority_queue"])
    return {"id": app_row.id, "status": app_row.status, "queue_tier": queue_tier}


@router.post("/{app_id}/resume")
def resume_needs_input(app_id: str, payload: ResumeInputRequest, user: CurrentUser, db: DbSession):
    """Save user's answer for an unmapped question into ScreeningQA and re-queue the job."""
    cfg = require_auto_apply_credit(db, user.tenant_id)
    app_row = db.query(Application).filter(Application.id == app_id, Application.tenant_id == user.tenant_id).first()
    if not app_row:
        raise HTTPException(status_code=404, detail="Application not found")
    if app_row.status != "Needs Input" or not app_row.pending_question:
        raise HTTPException(status_code=400, detail="Application is not awaiting input")

    pq = app_row.pending_question
    scope = "global" if payload.save_scope == "global" else pq.get("company_tenant", "global")
    nk = pq["normalized_key"]

    existing = (
        db.query(ScreeningQA)
        .filter(ScreeningQA.tenant_id == user.tenant_id, ScreeningQA.company_tenant == scope, ScreeningQA.normalized_key == nk)
        .first()
    )
    if existing:
        existing.answer = payload.answer
    else:
        db.add(
            ScreeningQA(
                tenant_id=user.tenant_id,
                company_tenant=scope,
                normalized_key=nk,
                question_text=pq["question_text"],
                answer=payload.answer,
                field_type=pq.get("field_type", "text"),
                required_only=True,
            )
        )

    app_row.status = "Queued"
    app_row.pending_question = None
    db.commit()

    enqueue_auto_apply(app_row.id, user.tenant_id, priority=cfg["priority_queue"])
    return {"id": app_row.id, "status": "Queued", "saved_key": nk, "scope": scope}


@router.get("/export/csv")
def export_tracker_csv(user: CurrentUser, db: DbSession):
    rows = db.query(Application).filter(Application.tenant_id == user.tenant_id).order_by(Application.created_at.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Job ID", "Company", "Role", "Portal", "Status", "Submitted At", "CV Link", "Cover Letter Link"])
    for a in rows:
        writer.writerow([
            a.external_job_id,
            a.company,
            a.role,
            a.portal,
            a.status,
            a.submitted_at.isoformat() if a.submitted_at else "",
            f"/api/tailoring/{a.tailored_doc_id}/download/cv" if a.tailored_doc_id else "",
            f"/api/tailoring/{a.tailored_doc_id}/download/cover_letter" if a.tailored_doc_id else "",
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="applications_tracker.csv"'},
    )
