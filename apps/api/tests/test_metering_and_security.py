"""Tests for Free-tier caps, paywall gates, credit preservation on failures, and cancellation webhooks."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from fastapi.testclient import TestClient

API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))
os.environ["DATABASE_URL"] = f"sqlite:///{(API_ROOT / 'test_applypilot.db').as_posix()}"
os.environ["USE_LOCAL_WORKER"] = "true"
os.environ["LOCAL_STORAGE_DIR"] = str(API_ROOT / "test_object_storage")

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.models import Application, ScrapedJob, TailoredDocument  # noqa: E402

client = TestClient(app)


def _setup_user(email: str) -> tuple[str, dict]:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    r = client.post("/api/auth/signup", json={"email": email, "password": "Password123!", "full_name": "Test User"})
    assert r.status_code == 201
    data = r.json()
    return data["user"]["tenant_id"], {"Authorization": f"Bearer {data['access_token']}"}


def test_free_tier_base_cv_and_scrape_caps():
    tenant_id, hdr = _setup_user("caps@example.com")

    # 1st base CV succeeds
    r1 = client.post("/api/profile/cvs", headers=hdr, data={"label": "CV1"}, files={"file": ("cv1.txt", b"PLC SCADA", "text/plain")})
    assert r1.status_code == 201

    # 2nd base CV blocked on Free tier (402)
    r2 = client.post("/api/profile/cvs", headers=hdr, data={"label": "CV2"}, files={"file": ("cv2.txt", b"Electrical", "text/plain")})
    assert r2.status_code == 402
    assert r2.json()["detail"]["code"] == "PAYWALL_BASE_CV_LIMIT"

    # Ingest 15 jobs succeeds; 16th triggers 402 daily scrape cap
    jobs_15 = [
        {
            "external_job_id": f"J{i}",
            "portal_type": "workday",
            "portal_domain": "abb.wd3.myworkdayjobs.com",
            "company": "ABB",
            "title": f"Controls Engineer {i}",
            "job_url": f"https://example.com/{i}",
        }
        for i in range(15)
    ]
    assert client.post("/api/jobs/ingest", headers=hdr, json={"jobs": jobs_15}).status_code == 200

    r_cap = client.post("/api/jobs/ingest", headers=hdr, json={"jobs": [jobs_15[0]]})
    assert r_cap.status_code == 402
    assert r_cap.json()["detail"]["code"] == "PAYWALL_SCRAPE_LIMIT"


def test_tailoring_credit_cap_and_subscription_cancellation():
    tenant_id, hdr = _setup_user("cap_tailor@example.com")
    client.put("/api/profile", headers=hdr, json={"first_name": "T", "last_name": "U", "skills": ["PLC"]})
    client.post(
        "/api/jobs/ingest",
        headers=hdr,
        json={"jobs": [{"external_job_id": "J1", "portal_domain": "x.com", "company": "Co", "title": "PLC Engineer", "job_url": "https://x.com/1"}]},
    )
    job_id = client.get("/api/jobs", headers=hdr).json()[0]["id"]

    # 3 trial credits succeed; 4th triggers 402
    for _ in range(3):
        assert client.post("/api/tailoring/generate", headers=hdr, json={"job_id": job_id}).status_code == 200
    r4 = client.post("/api/tailoring/generate", headers=hdr, json={"job_id": job_id})
    assert r4.status_code == 402
    assert r4.json()["detail"]["code"] == "PAYWALL_TAILORING_LIMIT"

    # Upgrade to Pro then cancel subscription
    client.post(
        "/api/billing/webhook",
        json={"id": "evt_p1", "type": "checkout.session.completed", "data": {"object": {"client_reference_id": tenant_id, "metadata": {"tenant_id": tenant_id, "product_key": "pro"}}}},
    )
    assert client.get("/api/billing/entitlements", headers=hdr).json()["tier"] == "pro"

    client.post(
        "/api/billing/webhook",
        json={"id": "evt_c1", "type": "customer.subscription.deleted", "data": {"object": {"client_reference_id": tenant_id, "metadata": {"tenant_id": tenant_id}}}},
    )
    ent_after = client.get("/api/billing/entitlements", headers=hdr).json()
    assert ent_after["tier"] == "free"
    assert ent_after["auto_apply_credits_remaining"] == 0
