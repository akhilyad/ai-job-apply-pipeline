"""Comprehensive multi-tenant isolation, AES-256 vault, billing/metering, and HITL API tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))
os.environ["DATABASE_URL"] = f"sqlite:///{(API_ROOT / 'test_onyx.db').as_posix()}"
os.environ["USE_LOCAL_WORKER"] = "true"
os.environ["LOCAL_STORAGE_DIR"] = str(API_ROOT / "test_object_storage")

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import decrypt_secret, encrypt_secret  # noqa: E402
from app.main import app  # noqa: E402
from app.models.models import Application, ScrapedJob, TailoredDocument  # noqa: E402
from app.services.metering import deduct_auto_apply_credit  # noqa: E402


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


client = TestClient(app)


def _signup(email: str, name: str) -> dict:
    r = client.post("/api/auth/signup", json={"email": email, "password": "Password123!", "full_name": name})
    assert r.status_code == 201, r.text
    return r.json()


def test_aes256_vault_aad_binding():
    ct = encrypt_secret("SuperSecretPass!", aad="tenant-a")
    assert ct.startswith("v1:")
    assert "SuperSecretPass" not in ct
    assert decrypt_secret(ct, aad="tenant-a") == "SuperSecretPass!"
    with pytest.raises(Exception):
        decrypt_secret(ct, aad="tenant-b")


def test_tenant_isolation_and_credential_masking():
    a = _signup("alice@example.com", "Alice Smith")
    b = _signup("bob@example.com", "Bob Jones")
    hdr_a = {"Authorization": f"Bearer {a['access_token']}"}
    hdr_b = {"Authorization": f"Bearer {b['access_token']}"}

    r = client.post(
        "/api/profile/credentials",
        headers=hdr_a,
        json={
            "portal_type": "workday",
            "portal_domain": "abb.wd3.myworkdayjobs.com",
            "email": "alice@example.com",
            "password": "MySecretPassword!",
        },
    )
    assert r.status_code == 201

    creds_a = client.get("/api/profile/credentials", headers=hdr_a).json()
    assert len(creds_a) == 1
    assert "MySecretPassword" not in str(creds_a)
    assert creds_a[0]["encryption"] == "AES-256-GCM"

    # Bob sees zero credentials belonging to Alice
    assert client.get("/api/profile/credentials", headers=hdr_b).json() == []


def test_paywall_metering_stripe_webhooks_and_tailoring():
    u = _signup("seeker@example.com", "Alex Tester")
    hdr = {"Authorization": f"Bearer {u['access_token']}"}
    tenant_id = u["user"]["tenant_id"]

    # Complete onboarding profile
    r_prof = client.put(
        "/api/profile",
        headers=hdr,
        json={
            "first_name": "Alex",
            "last_name": "Tester",
            "email": "seeker@example.com",
            "phone_number": "1761234567",
            "city": "Berlin",
            "country": "Germany",
            "skills": ["IEC 61131-3", "SCADA", "PLC", "ABB 800xA", "FAT", "SAT"],
            "target_keywords": ["Controls", "Automation", "SCADA"],
            "experience_entries": [
                {
                    "job_title": "Controls Engineer",
                    "company": "Alpha GmbH",
                    "location": "Berlin",
                    "from_date": "01/2023",
                    "to_date": "09/2025",
                    "bullets": ["Cut downtime by 25% by migrating PLC logic."] * 5,
                },
                {
                    "job_title": "Automation Engineer",
                    "company": "Beta Ltd",
                    "location": "Munich",
                    "from_date": "01/2020",
                    "to_date": "12/2022",
                    "bullets": ["Delivered 10 FATs with zero safety items."] * 5,
                },
            ],
            "education_entries": [{"degree": "M.Sc. Automation", "institution": "TU Berlin", "location": "Berlin"}],
        },
    )
    assert r_prof.status_code == 200
    assert r_prof.json()["onboarding_completed"] is True

    # Ingest 2 jobs
    r_ing = client.post(
        "/api/jobs/ingest",
        headers=hdr,
        json={
            "jobs": [
                {
                    "external_job_id": "JR1001",
                    "portal_type": "workday",
                    "portal_domain": "abb.wd3.myworkdayjobs.com",
                    "company": "ABB",
                    "title": "Controls Engineer",
                    "location": "Berlin, Germany",
                    "job_url": "https://abb.wd3.myworkdayjobs.com/job/JR1001",
                    "jd_text": "Looking for Controls Engineer with IEC 61131-3, SCADA, ABB 800xA, FAT and SAT experience.",
                },
                {
                    "external_job_id": "JR1002",
                    "portal_type": "tesla",
                    "portal_domain": "tesla.com",
                    "company": "Tesla",
                    "title": "Automation Engineer",
                    "location": "Berlin, Germany",
                    "job_url": "https://www.tesla.com/careers/search/job/automation-engineer-JR1002",
                    "jd_text": "PLC and SCADA engineer needed.",
                },
            ]
        },
    )
    assert r_ing.status_code == 200
    jobs = client.get("/api/jobs", headers=hdr).json()
    assert len(jobs) == 2
    assert jobs[0]["match_score"] > 30

    # Generate 1 tailored CV + Cover Letter (uses 1 of 3 Free trial credits)
    r_gen = client.post("/api/tailoring/generate", headers=hdr, json={"job_id": jobs[0]["id"]})
    assert r_gen.status_code == 200, r_gen.text
    doc = r_gen.json()
    assert doc["cv_pages"] >= 1

    # Verify PDF bytes downloadable
    pdf_resp = client.get(doc["cv_download_url"], headers=hdr)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    ent = client.get("/api/billing/entitlements", headers=hdr).json()
    assert ent["tailoring_credits_remaining"] == 2
    assert ent["auto_apply_credits_remaining"] == 0

    # Free tier Auto-Apply triggers 402 Paywall
    r_apply_free = client.post("/api/applications/queue", headers=hdr, json={"job_id": jobs[0]["id"], "tailored_doc_id": doc["id"]})
    assert r_apply_free.status_code == 402
    assert r_apply_free.json()["detail"]["code"] == "PAYWALL_AUTO_APPLY"

    # Upgrade to Pro via Stripe webhook (idempotent)
    wh_payload = {
        "id": "evt_pro_001",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "client_reference_id": tenant_id,
                "customer": "cus_123",
                "subscription": "sub_123",
                "metadata": {"tenant_id": tenant_id, "product_key": "pro"},
            }
        },
    }
    assert client.post("/api/billing/webhook", json=wh_payload).status_code == 200
    # Replaying same event ID is idempotent
    assert client.post("/api/billing/webhook", json=wh_payload).json()["status"] == "already_processed"

    ent_pro = client.get("/api/billing/entitlements", headers=hdr).json()
    assert ent_pro["tier"] == "pro"
    assert ent_pro["tailoring_credits_remaining"] == 75
    assert ent_pro["auto_apply_credits_remaining"] == 50

    # Top-up webhook (+50 tailoring, +40 auto-apply)
    topup_payload = {
        "id": "evt_topup_001",
        "type": "checkout.session.completed",
        "data": {"object": {"client_reference_id": tenant_id, "metadata": {"tenant_id": tenant_id, "product_key": "topup"}}},
    }
    assert client.post("/api/billing/webhook", json=topup_payload).status_code == 200
    ent_topup = client.get("/api/billing/entitlements", headers=hdr).json()
    assert ent_topup["tailoring_credits_remaining"] == 125
    assert ent_topup["auto_apply_credits_remaining"] == 90


def test_hitl_needs_input_resume_and_csv_export():
    u = _signup("hitl@example.com", "HITL User")
    hdr = {"Authorization": f"Bearer {u['access_token']}"}
    tenant_id = u["user"]["tenant_id"]

    # Upgrade to Max
    client.post(
        "/api/billing/webhook",
        json={
            "id": "evt_max_001",
            "type": "checkout.session.completed",
            "data": {"object": {"client_reference_id": tenant_id, "metadata": {"tenant_id": tenant_id, "product_key": "max"}}},
        },
    )

    db = SessionLocal()
    job = ScrapedJob(
        tenant_id=tenant_id,
        external_job_id="JR999",
        portal_type="workday",
        portal_domain="rollsroyce.wd3.myworkdayjobs.com",
        company="Rolls-Royce",
        title="Electrical Engineer",
        job_url="https://example.com/job/JR999",
    )
    db.add(job)
    db.flush()
    doc = TailoredDocument(tenant_id=tenant_id, job_id=job.id, cv_object_key=f"tenants/{tenant_id}/cv.pdf", cover_letter_object_key=f"tenants/{tenant_id}/cl.pdf")
    db.add(doc)
    db.flush()
    app_row = Application(
        tenant_id=tenant_id,
        job_id=job.id,
        tailored_doc_id=doc.id,
        external_job_id="JR999",
        company="Rolls-Royce",
        role="Electrical Engineer",
        portal="workday",
        status="Needs Input",
        queue_tier="max_priority",
        pending_question={
            "company_tenant": "rollsroyce",
            "normalized_key": "conflict_of_interest",
            "question_text": "Conflict of interest?",
            "field_type": "dropdown",
            "options": ["Yes", "No"],
        },
    )
    db.add(app_row)
    db.commit()
    app_id = app_row.id
    db.close()

    # Resume Needs Input (never deducts extra credit)
    r_res = client.post(f"/api/applications/{app_id}/resume", headers=hdr, json={"answer": "No", "save_scope": "company"})
    assert r_res.status_code == 200
    assert r_res.json()["saved_key"] == "conflict_of_interest"

    qa = client.get("/api/profile/qa", headers=hdr).json()
    assert any(q["normalized_key"] == "conflict_of_interest" and q["answer"] == "No" for q in qa)

    csv_resp = client.get("/api/applications/export/csv", headers=hdr)
    assert csv_resp.status_code == 200
    assert "JR999,Rolls-Royce,Electrical Engineer" in csv_resp.text


def test_upload_cv_parses_and_autofills_profile():
    u = _signup("cvparse@example.com", "Jane Doe")
    hdr = {"Authorization": f"Bearer {u['access_token']}"}
    sample_cv = (
        "JANE DOE\n"
        "+49 176 98765432 | jane.doe@example.com | Berlin, Germany\n"
        "https://www.linkedin.com/in/janedoe-eng\n"
        "Nationality: Indian\n"
        "Work Authorization: Permanent Residence (Niederlassungserlaubnis) valid until 12/2030\n"
        "Notice Period: Available immediately | Salary Expectation: 82,000 EUR | Willingness to travel: 100%\n\n"
        "SKILLS\n"
        "IEC 61131-3, SCADA, ABB 800xA, TIA Portal, Python, FAT, SAT\n\n"
        "EXPERIENCE\n"
        "Senior Controls Engineer | Alpha Grid GmbH 01/2022 - Present\n"
        "- Commissioned HVDC substations and Siemens S7 PLCs across Germany.\n\n"
        "EDUCATION\n"
        "M.Sc. Electrical Engineering | TU Berlin 2018 - 2020\n\n"
        "LANGUAGES\n"
        "English (Native), German (B2 Intermediate)\n"
    ).encode("utf-8")

    r_up = client.post(
        "/api/profile/cvs",
        headers=hdr,
        data={"label": "Engineering CV"},
        files={"file": ("Jane_Doe_CV.txt", sample_cv, "text/plain")},
    )
    assert r_up.status_code == 201, r_up.text
    body = r_up.json()
    parsed = body["parsed_profile"]
    assert body["extracted_chars"] > 100
    assert parsed["phone_country_code"] == "+49"
    assert parsed["city"] == "Berlin"
    assert parsed["country"] == "Germany"
    assert parsed["nationality"] == "Indian"
    assert "linkedin.com/in/janedoe-eng" in parsed["linkedin_url"]
    assert "Permanent Residence" in parsed["work_permit_status"]
    assert parsed["requires_sponsorship"] == "No"
    assert parsed["travel_percentage"] == "100%"
    assert "IEC 61131-3" in parsed["skills"]
    assert len(parsed["experience_entries"]) >= 1
    assert len(parsed["education_entries"]) >= 1

    # Profile DB should have empty fields auto-filled too
    prof = client.get("/api/profile", headers=hdr).json()["profile"]
    assert prof["city"] == "Berlin"
    assert prof["country"] == "Germany"
    assert prof["first_name"] == "Jane"
    assert prof["last_name"] == "Doe"


def test_linkedin_eliminated_and_pipeline_auto_drafts_cv_and_cover_letter(monkeypatch):
    u = _signup("pipeline@example.com", "Alex Grid")
    hdr = {"Authorization": f"Bearer {u['access_token']}"}
    client.put(
        "/api/profile",
        headers=hdr,
        json={
            "first_name": "Alex",
            "last_name": "Grid",
            "email": "pipeline@example.com",
            "city": "Berlin",
            "country": "Germany",
            "skills": ["IEC 61131-3", "SCADA", "PLC", "ABB 800xA", "FAT", "SAT"],
            "target_keywords": ["Controls", "Automation", "Electrical"],
            "experience_entries": [
                {
                    "job_title": "Controls Engineer",
                    "company": "GridCo",
                    "location": "Berlin",
                    "from_date": "01/2023",
                    "to_date": "Present",
                    "bullets": ["Commissioned IEC 61131-3 SCADA controls."],
                },
                {
                    "job_title": "Automation Engineer",
                    "company": "PowerCo",
                    "location": "Munich",
                    "from_date": "01/2021",
                    "to_date": "12/2022",
                    "bullets": ["Delivered FAT/SAT packages."],
                },
            ],
            "education_entries": [{"degree": "M.Sc.", "institution": "TU Berlin", "location": "Berlin"}],
        },
    )

    # 1. LinkedIn search/ingest must be eliminated
    r_li = client.post(
        "/api/jobs/run-pipeline",
        headers=hdr,
        json={"portal_url": "https://www.linkedin.com/jobs/", "portal_type": "linkedin"},
    )
    assert r_li.status_code == 200
    assert r_li.json()["skipped_linkedin"] == 1
    assert r_li.json()["scraped"] == 0

    r_ing = client.post(
        "/api/jobs/ingest",
        headers=hdr,
        json={
            "jobs": [
                {
                    "external_job_id": "LI99",
                    "portal_type": "linkedin",
                    "portal_domain": "linkedin.com",
                    "company": "SkipCo",
                    "title": "Controls Engineer",
                    "job_url": "https://www.linkedin.com/jobs/view/99",
                }
            ]
        },
    )
    assert r_ing.status_code == 200
    assert r_ing.json()["skipped_linkedin"] == 1
    assert r_ing.json()["ingested"] == 0

    # 2. Non-LinkedIn Workday scrape -> shortlist -> auto-draft BOTH CV + Cover Letter PDFs
    from app.routers import jobs as jobs_router

    def fake_scrape(**kwargs):
        return [
            {
                "external_job_id": "JR7701",
                "portal_type": "workday",
                "portal_domain": "abb.wd3.myworkdayjobs.com",
                "company": "ABB",
                "title": "Senior Controls Engineer",
                "location": "Berlin, Germany",
                "employment_type": "Full-time",
                "posted_label": "Posted Today",
                "job_url": "https://abb.wd3.myworkdayjobs.com/en-US/External_Career_Page/job/JR7701",
                "apply_url": "https://abb.wd3.myworkdayjobs.com/en-US/External_Career_Page/job/JR7701",
                "jd_text": "Controls Engineer with IEC 61131-3, SCADA, ABB 800xA, FAT, and SAT.",
            }
        ]

    monkeypatch.setattr(jobs_router, "scrape_non_linkedin_portal", fake_scrape)

    r_pipe = client.post(
        "/api/jobs/run-pipeline",
        headers=hdr,
        json={
            "portal_url": "https://abb.wd3.myworkdayjobs.com/en-US/External_Career_Page",
            "location": "Germany",
            "min_score": 40,
            "auto_draft": True,
        },
    )
    assert r_pipe.status_code == 200, r_pipe.text
    res = r_pipe.json()
    assert res["scraped"] == 1
    assert res["shortlisted"] == 1
    assert res["drafted"] == 1
    assert res["skipped_linkedin"] == 0

    # Verify BOTH tailored CV and Cover Letter PDFs exist in Tailoring Studio
    docs = client.get("/api/tailoring", headers=hdr).json()
    assert len(docs) == 1
    cv_pdf = client.get(docs[0]["cv_download_url"], headers=hdr)
    cl_pdf = client.get(docs[0]["cover_letter_download_url"], headers=hdr)
    assert cv_pdf.status_code == 200 and cv_pdf.content.startswith(b"%PDF")
    assert cl_pdf.status_code == 200 and cl_pdf.content.startswith(b"%PDF")

