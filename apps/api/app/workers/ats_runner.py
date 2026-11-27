"""Multi-tenant ATS submission worker supporting Workday, LinkedIn, and direct portals."""

from __future__ import annotations

import json
import re
import tempfile
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from app.core.config import get_settings
from app.core.database import SessionLocal, set_tenant_rls_context
from app.core.security import decrypt_secret, encrypt_secret
from app.models.models import (
    Application,
    CandidateProfile,
    PortalCredential,
    ScrapedJob,
    ScreeningQA,
    Subscription,
    TailoredDocument,
)
from app.services.metering import deduct_auto_apply_credit
from app.services.storage import storage_service
from app.workers.human_playwright import (
    human_move_and_click,
    human_pause,
    human_type,
    isolated_human_context,
)


def normalize_q_key(label: str) -> str:
    text = re.sub(r"[\*\?\!\:\(\)\[\]\.,;\"'`]+", " ", (label or "").lower().strip())
    return re.sub(r"\s+", " ", text).strip().replace(" ", "_")


def lookup_screening_answer(qa_rows: list[ScreeningQA], company_tenant: str, label_text: str) -> str | None:
    norm = normalize_q_key(label_text)
    for scope in (company_tenant.lower(), "global"):
        scoped = {r.normalized_key: r.answer for r in qa_rows if r.company_tenant.lower() == scope}
        if norm in scoped:
            return scoped[norm]
        best_key, best_ratio = None, 0.0
        for k in scoped:
            ratio = SequenceMatcher(None, norm, k).ratio()
            if ratio > best_ratio:
                best_key, best_ratio = k, ratio
        if best_key and best_ratio >= 0.82:
            return scoped[best_key]
    return None


def _log_step(db, app_row: Application, msg: str) -> None:
    logs = list(app_row.step_logs or [])
    logs.append({"ts": datetime.now(timezone.utc).isoformat(), "msg": msg})
    app_row.step_logs = logs
    db.commit()


def execute_application_run(application_id: str, tenant_id: str) -> None:
    """Execute one isolated auto-apply job run inside tenant boundaries."""
    settings = get_settings()
    db = SessionLocal()
    try:
        set_tenant_rls_context(db, tenant_id)
        app_row = db.query(Application).filter(Application.id == application_id, Application.tenant_id == tenant_id).first()
        if app_row is None:
            return

        app_row.status = "Running"
        app_row.pending_question = None
        _log_step(db, app_row, f"Worker started for {app_row.company} ({app_row.portal})")

        job = db.query(ScrapedJob).filter(ScrapedJob.id == app_row.job_id, ScrapedJob.tenant_id == tenant_id).first()
        profile = db.query(CandidateProfile).filter(CandidateProfile.tenant_id == tenant_id).first()
        qa_rows = db.query(ScreeningQA).filter(ScreeningQA.tenant_id == tenant_id).all()
        sub = db.query(Subscription).filter(Subscription.tenant_id == tenant_id).first()
        doc = (
            db.query(TailoredDocument).filter(TailoredDocument.id == app_row.tailored_doc_id, TailoredDocument.tenant_id == tenant_id).first()
            if app_row.tailored_doc_id
            else None
        )
        cred = (
            db.query(PortalCredential)
            .filter(
                PortalCredential.tenant_id == tenant_id,
                PortalCredential.portal_type == app_row.portal,
                PortalCredential.portal_domain == (job.portal_domain if job else ""),
            )
            .first()
        )

        if job is None or profile is None or doc is None:
            app_row.status = "Failed"
            _log_step(db, app_row, "Missing job, candidate profile, or tailored CV document.")
            return

        proxy_url = settings.max_tier_proxy_url if (sub and sub.tier == "max" and settings.max_tier_proxy_url) else None
        cookies_json = decrypt_secret(cred.encrypted_cookies, aad=tenant_id) if (cred and cred.encrypted_cookies) else None
        portal_email = decrypt_secret(cred.encrypted_email, aad=tenant_id) if cred else profile.email
        portal_password = decrypt_secret(cred.encrypted_password, aad=tenant_id) if cred else ""

        cv_bytes = storage_service.get_bytes(tenant_id, doc.cv_object_key)
        supporting_bytes = (
            storage_service.get_bytes(tenant_id, profile.supporting_doc_key)
            if profile.supporting_doc_key
            else None
        )

        with tempfile.TemporaryDirectory(prefix="ap_docs_") as doc_dir, isolated_human_context(
            cookies_json=cookies_json,
            proxy_url=proxy_url,
            headless=True,
            browser_ws_endpoint=settings.browser_ws_endpoint or None,
        ) as ctx:
            cv_file = Path(doc_dir) / f"CV_{job.external_job_id}.pdf"
            cv_file.write_bytes(cv_bytes)
            supp_file = None
            if supporting_bytes:
                supp_file = Path(doc_dir) / "supporting_document.pdf"
                supp_file.write_bytes(supporting_bytes)

            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            target_url = job.apply_url or job.job_url
            _log_step(db, app_row, f"Navigating to {target_url}")
            page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
            human_pause(page, 1.5, 2.5)

            # Authenticate if portal shows login inputs
            pw_inp = page.locator("input[type='password']").first
            if pw_inp.count() > 0 and pw_inp.is_visible() and portal_password:
                em_inp = page.locator("input[type='email'], input[data-automation-id='email'], input#username").first
                if em_inp.count() > 0:
                    human_type(page, em_inp, portal_email, allow_typo=False)
                human_type(page, pw_inp, portal_password, allow_typo=False)
                sub_btn = page.locator("button[type='submit'], button[data-automation-id='signInSubmitButton']").first
                if sub_btn.count() > 0:
                    human_move_and_click(page, sub_btn)
                    human_pause(page, 2.5, 4.0)
                _log_step(db, app_row, "Authenticated into portal")

            # Scan visible required (*) questions and check QA coverage
            company_key = re.sub(r"[^a-z0-9]+", "", job.company.lower()) or "global"
            groups = page.locator("[data-automation-id='formField'], fieldset, div.fb-dash-form-element").all()
            for grp in groups:
                if not grp.is_visible():
                    continue
                lbl = grp.locator("label, legend").first
                if lbl.count() == 0:
                    continue
                q_text = (lbl.inner_text() or "").strip()
                is_req = "*" in q_text or grp.locator("[required], [aria-required='true']").count() > 0
                if not q_text or not is_req:
                    continue

                ans = lookup_screening_answer(qa_rows, company_key, q_text)
                if ans is None:
                    opts = [o.strip() for o in grp.locator("option").all_inner_texts() if o.strip()]
                    app_row.status = "Needs Input"
                    app_row.pending_question = {
                        "company_tenant": company_key,
                        "normalized_key": normalize_q_key(q_text),
                        "question_text": q_text,
                        "field_type": "dropdown" if opts else "text",
                        "options": opts,
                    }
                    _log_step(db, app_row, f"Paused for human input: {q_text}")
                    return

            # Upload CV PDF if file input exists
            f_inp = page.locator("input[type='file']").first
            if f_inp.count() > 0:
                f_inp.set_input_files(str(cv_file))
                human_pause(page, 1.5, 2.5)
                _log_step(db, app_row, f"Attached CV ({cv_file.name})")

            if supp_file and page.locator("input[type='file']").count() > 1:
                page.locator("input[type='file']").nth(1).set_input_files(str(supp_file))
                human_pause(page, 1.0, 2.0)
                _log_step(db, app_row, "Attached supporting document")

            # Persist updated session cookies encrypted back to vault
            if cred is not None:
                cred.encrypted_cookies = encrypt_secret(json.dumps(ctx.cookies()), aad=tenant_id)

            shot_bytes = page.screenshot(full_page=True)
            shot_key = storage_service.put_bytes(
                tenant_id,
                f"confirmations/{app_row.id}.png",
                shot_bytes,
                content_type="image/png",
            )
            app_row.confirmation_screenshot_key = shot_key
            app_row.status = "Submitted"
            app_row.submitted_at = datetime.now(timezone.utc)
            deduct_auto_apply_credit(db, tenant_id)
            _log_step(db, app_row, "Submission confirmed and 1 Auto-Apply credit metered.")
            db.commit()
    except Exception as exc:
        db.rollback()
        app_row = db.query(Application).filter(Application.id == application_id, Application.tenant_id == tenant_id).first()
        if app_row:
            app_row.status = "Failed"
            _log_step(db, app_row, f"Worker error (no credit deducted): {exc}")
    finally:
        db.close()
