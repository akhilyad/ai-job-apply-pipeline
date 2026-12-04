"""Multi-tenant ATS submission worker supporting Workday and Direct Career portals (LinkedIn eliminated)."""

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
    dismiss_workday_cookies,
    human_pause,
    human_type,
    isolated_human_context,
    safe_workday_click,
    wait_for_workday_ready,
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


def _is_workday_portal(portal: str, url: str) -> bool:
    return portal.lower() == "workday" or "myworkdayjobs.com" in url.lower() or "myworkdaysite.com" in url.lower()


def _authenticate_workday(page, portal_email: str, portal_password: str, db, app_row: Application) -> None:
    """Handle Workday Sign In / Create Account toggle, click_filter overlay, and spinner settling."""
    wait_for_workday_ready(page, timeout_ms=20000)
    dismiss_workday_cookies(page)

    signed_in = page.locator(
        "[data-automation-id='utilityButtonSignedIn'], "
        "[data-automation-id='accountSettingsButton'], "
        "[data-automation-id='userProfile'], "
        "a:has-text('Candidate Home'), "
        "a:has-text('My Applications'), "
        "h1:has-text('Welcome,')"
    )
    if "/userhome" in (page.url or "").lower():
        return
    if signed_in.count() > 0:
        try:
            if signed_in.first.is_visible():
                return
        except Exception:
            pass

    # If landed on Create Account (verifyPassword visible), click "Already have an account? Sign In"
    verify_pwd = page.locator("[data-automation-id='verifyPassword']").first
    sign_in_link = page.locator(
        "[data-automation-id='signInLink'], "
        "button:has-text('Sign In'):visible, "
        "a:has-text('Sign In'):visible"
    ).first
    if (
        (verify_pwd.count() > 0 and verify_pwd.is_visible())
        or page.locator("[data-automation-id='createAccountSubmitButton']").count() > 0
    ) and sign_in_link.count() > 0:
        _log_step(db, app_row, "Switching Workday Create Account screen -> Sign In")
        safe_workday_click(page, sign_in_link)
        wait_for_workday_ready(page, timeout_ms=15000)

    scope = page.locator("div[data-behavior-click-outside-close='topmost']").last
    root = scope if (scope.count() > 0 and scope.is_visible()) else page

    em_inp = root.locator("[data-automation-id='email']:visible, input[type='email']:visible").last
    pw_inp = root.locator("[data-automation-id='password']:visible, input[type='password']:visible").last
    if (em_inp.count() == 0 or not em_inp.is_visible()) and page.locator("[data-automation-id='utilityButtonSignIn']").count() > 0:
        safe_workday_click(page, page.locator("[data-automation-id='utilityButtonSignIn']").first)
        wait_for_workday_ready(page, timeout_ms=15000)
        scope = page.locator("div[data-behavior-click-outside-close='topmost']").last
        root = scope if (scope.count() > 0 and scope.is_visible()) else page
        em_inp = root.locator("[data-automation-id='email']:visible, input[type='email']:visible").last
        pw_inp = root.locator("[data-automation-id='password']:visible, input[type='password']:visible").last

    if pw_inp.count() > 0 and pw_inp.is_visible():
        if not portal_password:
            raise RuntimeError("Workday login required, but no portal password saved in Credential Vault.")
        if em_inp.count() > 0 and em_inp.is_visible():
            human_type(page, em_inp, portal_email, allow_typo=False)
        human_type(page, pw_inp, portal_password, allow_typo=False)
        sub_btn = root.locator("[data-automation-id='click_filter'][aria-label='Sign In']:visible").last
        if sub_btn.count() == 0:
            sub_btn = root.locator("[data-automation-id='noCaptchaWrapper'] [data-automation-id='click_filter']:visible").last
        if sub_btn.count() == 0:
            sub_btn = root.locator("[data-automation-id='signInSubmitButton']:visible, button[type='submit']:visible").last
        if sub_btn.count() > 0:
            try:
                sub_btn.scroll_into_view_if_needed(timeout=4000)
                sub_btn.hover(timeout=4000)
                page.wait_for_timeout(180)
            except Exception:
                pass
            sub_btn.click(timeout=8000)
            try:
                page.locator("[data-automation-id='signInFormo']").first.wait_for(state="detached", timeout=18000)
            except Exception:
                if page.locator("[data-automation-id='signInFormo']").count() > 0:
                    try:
                        pw_inp.press("Enter")
                        page.locator("[data-automation-id='signInFormo']").first.wait_for(state="detached", timeout=12000)
                    except Exception:
                        pass
            wait_for_workday_ready(page, timeout_ms=20000)
        err_loc = page.locator("[data-automation-id='errorMessage'], [role='alert']").first
        if err_loc.count() > 0 and err_loc.is_visible():
            err_txt = (err_loc.inner_text() or "").strip()
            if err_txt:
                raise RuntimeError(f"Workday authentication rejected: {err_txt}")
        _log_step(db, app_row, "Authenticated into Workday portal")


NEXT_BTN_SELECTOR = (
    "button[data-automation-id='pageFooterNextButton'], "
    "button[data-automation-id='bottom-navigation-next-button'], "
    "button:has-text('Save and Continue'):visible, "
    "button:has-text('Continue'):visible, "
    "button:has-text('Submit'):visible"
)


def _wait_and_upload_workday_file(page, file_path: Path) -> bool:
    inp = page.locator("input[data-automation-id='file-upload-input-ref'], input[type='file']").first
    try:
        inp.wait_for(state="attached", timeout=15000)
    except Exception:
        return False
    if page.get_by_text(file_path.name).count() > 0:
        return True
    inp.set_input_files(str(file_path))
    for _ in range(40):
        page.wait_for_timeout(500)
        uploaded = (
            page.get_by_text(file_path.name).count() > 0
            or page.get_by_text(re.compile(r"Successfully Uploaded", re.I)).count() > 0
        )
        next_btn = page.locator(NEXT_BTN_SELECTOR).first
        next_ready = next_btn.count() == 0 or (
            next_btn.is_enabled() and next_btn.get_attribute("aria-disabled") != "true"
        )
        if uploaded and next_ready:
            return True
    return page.get_by_text(file_path.name).count() > 0


def _step_signature(page) -> str:
    try:
        hs = [h.strip() for h in page.locator("h1, h2, h3").all_inner_texts() if h.strip()]
        return f"{page.url}|{'|'.join(hs[:4])}"
    except Exception:
        return page.url


def execute_application_run(application_id: str, tenant_id: str) -> None:
    """Execute one isolated auto-apply job run inside tenant boundaries."""
    settings = get_settings()
    db = SessionLocal()
    try:
        set_tenant_rls_context(db, tenant_id)
        app_row = db.query(Application).filter(Application.id == application_id, Application.tenant_id == tenant_id).first()
        if app_row is None:
            return

        if app_row.portal.lower() == "linkedin":
            app_row.status = "Failed"
            _log_step(db, app_row, "LinkedIn search/apply is disabled in ONYX pipeline (0 credits deducted).")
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
        cl_bytes = storage_service.get_bytes(tenant_id, doc.cover_letter_object_key) if doc.cover_letter_object_key else None
        supporting_bytes = (
            storage_service.get_bytes(tenant_id, profile.supporting_doc_key)
            if profile.supporting_doc_key
            else None
        )

        with tempfile.TemporaryDirectory(prefix="onyx_docs_") as doc_dir, isolated_human_context(
            cookies_json=cookies_json,
            proxy_url=proxy_url,
            headless=True,
            browser_ws_endpoint=settings.browser_ws_endpoint or None,
        ) as ctx:
            cv_file = Path(doc_dir) / f"CV_{job.external_job_id}.pdf"
            cv_file.write_bytes(cv_bytes)
            cl_file = None
            if cl_bytes:
                cl_file = Path(doc_dir) / f"CoverLetter_{job.external_job_id}.pdf"
                cl_file.write_bytes(cl_bytes)
            supp_file = None
            if supporting_bytes:
                supp_file = Path(doc_dir) / "supporting_document.pdf"
                supp_file.write_bytes(supporting_bytes)

            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            target_url = job.apply_url or job.job_url
            is_workday = _is_workday_portal(app_row.portal, target_url)
            _log_step(db, app_row, f"Navigating to {target_url}")
            page.goto(target_url, wait_until="domcontentloaded", timeout=35000)

            if is_workday:
                wait_for_workday_ready(page, timeout_ms=25000)
                dismiss_workday_cookies(page)

                if "you have already applied" in (page.locator("body").inner_text(timeout=3000) or "").lower():
                    app_row.status = "Submitted"
                    app_row.submitted_at = datetime.now(timezone.utc)
                    _log_step(db, app_row, "Workday confirms application was already submitted previously (0 extra credits charged).")
                    db.commit()
                    return

                apply_btn = page.locator("a[data-automation-id='adventureButton'], button:has-text('Apply'):visible").first
                if apply_btn.count() > 0:
                    safe_workday_click(page, apply_btn)
                    wait_for_workday_ready(page, timeout_ms=20000)

                autofill_btn = page.locator("[data-automation-id='autofillWithResume']").first
                if autofill_btn.count() > 0 and autofill_btn.is_visible():
                    safe_workday_click(page, autofill_btn)
                    wait_for_workday_ready(page, timeout_ms=20000)

                confirmed = False
                for step_num in range(1, 13):
                    wait_for_workday_ready(page, timeout_ms=20000)
                    if (
                        page.locator("[data-automation-id='signInSubmitButton']").count() > 0
                        or page.locator("[data-automation-id='createAccountSubmitButton']").count() > 0
                        or page.locator("[data-automation-id='signInLink']").count() > 0
                    ):
                        _authenticate_workday(page, portal_email, portal_password, db, app_row)
                        continue

                    headings = " | ".join(page.locator("h1, h2, h3").all_inner_texts()).lower()
                    if page.locator("input[data-automation-id='file-upload-input-ref'], input[type='file']").count() > 0 and "application questions" not in headings:
                        if _wait_and_upload_workday_file(page, cv_file):
                            _log_step(db, app_row, f"Attached CV ({cv_file.name})")

                    if ("application questions" in headings or page.locator("[data-automation-id='attachmentsSection']").count() > 0):
                        for extra_file in (cl_file, supp_file):
                            if extra_file and page.get_by_text(extra_file.name).count() == 0:
                                extra_inps = page.locator("[data-automation-id='attachmentsSection'] input[type='file'], input[type='file']").all()
                                if extra_inps:
                                    extra_inps[-1].set_input_files(str(extra_file))
                                    human_pause(page, 1.0, 2.0)
                                    _log_step(db, app_row, f"Attached {extra_file.name}")

                    # Scan visible required (*) questions
                    company_key = re.sub(r"[^a-z0-9]+", "", job.company.lower()) or "global"
                    groups = page.locator("[data-automation-id='formField'], fieldset").all()
                    for grp in groups:
                        if not grp.is_visible():
                            continue
                        lbl = grp.locator("label, legend").first
                        if lbl.count() == 0:
                            continue
                        q_text = (lbl.inner_text() or "").strip()
                        is_req = "*" in q_text or grp.locator("[required], [aria-required='true']").count() > 0
                        if not q_text or not is_req or any(t in q_text.lower() for t in ("email address", "password", "verify new password")):
                            continue
                        ans = lookup_screening_answer(qa_rows, company_key, q_text)
                        if ans is None:
                            opts = [o.strip() for o in grp.locator("option, [role='option']").all_inner_texts() if o.strip()]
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
                        txt = grp.locator("input[type='text']:not([data-automation-id='beecatcher']), textarea").first
                        if txt.count() > 0 and txt.is_visible() and not (txt.input_value() or "").strip():
                            human_type(page, txt, ans, allow_typo=True)

                    next_btn = page.locator(NEXT_BTN_SELECTOR).first
                    if next_btn.count() == 0:
                        body_low = (page.locator("body").inner_text(timeout=3000) or "").lower()
                        if any(k in body_low for k in ("thank you", "application submitted", "you have applied")):
                            confirmed = True
                            break
                        raise RuntimeError(f"Workday wizard stalled at step {step_num}: {headings[:60]}")

                    for _ in range(25):
                        if next_btn.is_enabled() and next_btn.get_attribute("aria-disabled") != "true":
                            break
                        page.wait_for_timeout(400)

                    btn_label = (next_btn.inner_text() or "").strip().lower()
                    before_sig = _step_signature(page)
                    safe_workday_click(page, next_btn)
                    for _ in range(20):
                        page.wait_for_timeout(500)
                        if _step_signature(page) != before_sig:
                            break
                        if page.locator("[data-automation-id='errorMessage'], [role='alert']").count() > 0:
                            break
                    wait_for_workday_ready(page, timeout_ms=12000)
                    if _step_signature(page) == before_sig and next_btn.count() > 0 and next_btn.is_visible() and next_btn.is_enabled():
                        for force_flag in (False, True):
                            try:
                                next_btn.click(force=force_flag, timeout=4000)
                                for _ in range(16):
                                    page.wait_for_timeout(500)
                                    if _step_signature(page) != before_sig:
                                        break
                                wait_for_workday_ready(page, timeout_ms=12000)
                                if _step_signature(page) != before_sig:
                                    break
                            except Exception:
                                pass

                    if "submit" in btn_label:
                        after_low = (page.locator("body").inner_text(timeout=4000) or "").lower()
                        if _step_signature(page) != before_sig or any(k in after_low for k in ("thank you", "application submitted", "you have applied")):
                            confirmed = True
                        break
                    elif _step_signature(page) == before_sig:
                        err = page.locator("[data-automation-id='errorMessage'], [role='alert']").first
                        msg = (err.inner_text() or "").strip() if err.count() > 0 else "Validation blocked Continue"
                        raise RuntimeError(f"Workday step {step_num} blocked: {msg}")

                if not confirmed:
                    raise RuntimeError("Workday submission did not reach confirmation screen; no credit deducted.")
            else:
                human_pause(page, 1.5, 2.5)
                f_inp = page.locator("input[type='file']").first
                if f_inp.count() > 0:
                    f_inp.set_input_files(str(cv_file))
                    human_pause(page, 1.5, 2.5)
                    _log_step(db, app_row, f"Attached CV ({cv_file.name})")
                if cl_file and page.locator("input[type='file']").count() > 1:
                    page.locator("input[type='file']").nth(1).set_input_files(str(cl_file))
                    human_pause(page, 1.0, 2.0)
                    _log_step(db, app_row, f"Attached Cover Letter ({cl_file.name})")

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
