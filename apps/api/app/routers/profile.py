"""Onboarding, ATS Screening Profile, Base CVs, and AES-256 Credential Vault endpoints."""

from __future__ import annotations

import io
import re
from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from pypdf import PdfReader
from app.core.deps import CurrentUser, DbSession
from app.core.security import encrypt_secret
from app.models.models import BaseCV, CandidateProfile, PortalCredential, ScreeningQA
from app.services.cv_parser import parse_cv_text
from app.services.metering import enforce_base_cv_limit
from app.services.storage import storage_service

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _normalize_key(label: str) -> str:
    txt = re.sub(r"[\*\?\!\:\(\)\[\]\.,;\"'`]+", " ", (label or "").lower().strip())
    return re.sub(r"\s+", " ", txt).strip().replace(" ", "_")


class ProfileUpdate(BaseModel):
    first_name: str = ""
    last_name: str = ""
    salutation: str = ""
    email: str = ""
    phone_country_code: str = ""
    phone_number: str = ""
    phone_device_type: str = "Mobile"
    street: str = ""
    postal_code: str = ""
    city: str = ""
    country: str = ""
    linkedin_url: str = ""
    portfolio_url: str = ""
    nationality: str = ""
    work_permit_status: str = ""
    work_permit_end_date: str = ""
    requires_sponsorship: str = "No"
    notice_period: str = "Immediately"
    salary_expectation: str = ""
    willing_to_relocate: str = "Yes"
    travel_percentage: str = "100%"
    education_entries: list = []
    experience_entries: list = []
    languages: list = []
    skills: list = []
    former_employers: dict = {}
    eeo_disclosures: dict = {}
    target_keywords: list = []
    mark_onboarding_complete: bool = True


class QAUpsert(BaseModel):
    company_tenant: str = "global"
    question_text: str
    answer: str
    field_type: str = "text"
    required_only: bool = True


class CredentialUpsert(BaseModel):
    portal_type: str  # workday | linkedin | tesla
    portal_domain: str
    search_url: str = ""
    login_url: str = ""
    email: str
    password: str


@router.get("")
def get_profile(user: CurrentUser, db: DbSession):
    profile = db.query(CandidateProfile).filter(CandidateProfile.tenant_id == user.tenant_id).first()
    if profile is None:
        profile = CandidateProfile(tenant_id=user.tenant_id, email=user.email)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return {
        "onboarding_completed": user.onboarding_completed,
        "profile": {
            "first_name": profile.first_name,
            "last_name": profile.last_name,
            "salutation": profile.salutation,
            "email": profile.email,
            "phone_country_code": profile.phone_country_code,
            "phone_number": profile.phone_number,
            "phone_device_type": profile.phone_device_type,
            "street": profile.street,
            "postal_code": profile.postal_code,
            "city": profile.city,
            "country": profile.country,
            "linkedin_url": profile.linkedin_url,
            "portfolio_url": profile.portfolio_url,
            "nationality": profile.nationality,
            "work_permit_status": profile.work_permit_status,
            "work_permit_end_date": profile.work_permit_end_date,
            "requires_sponsorship": profile.requires_sponsorship,
            "notice_period": profile.notice_period,
            "salary_expectation": profile.salary_expectation,
            "willing_to_relocate": profile.willing_to_relocate,
            "travel_percentage": profile.travel_percentage,
            "education_entries": profile.education_entries,
            "experience_entries": profile.experience_entries,
            "languages": profile.languages,
            "skills": profile.skills,
            "former_employers": profile.former_employers,
            "eeo_disclosures": profile.eeo_disclosures,
            "target_keywords": profile.target_keywords,
            "has_supporting_doc": bool(profile.supporting_doc_key),
        },
    }


@router.put("")
def update_profile(payload: ProfileUpdate, user: CurrentUser, db: DbSession):
    profile = db.query(CandidateProfile).filter(CandidateProfile.tenant_id == user.tenant_id).first()
    if profile is None:
        profile = CandidateProfile(tenant_id=user.tenant_id)
        db.add(profile)

    data = payload.model_dump(exclude={"mark_onboarding_complete"})
    for field, val in data.items():
        setattr(profile, field, val)

    # Sync core answers into global ScreeningQA automatically
    auto_qa = {
        "Are you legally authorized to work in the country for which you are applying?": "Yes" if payload.work_permit_status else "",
        "Do you have a valid residence authorisation and work permit?": payload.work_permit_status,
        "Permit end date": payload.work_permit_end_date,
        "Please state your nationalities": payload.nationality,
        "Will you now, or in the future, require sponsorship for an employment visa?": payload.requires_sponsorship,
        "Availability or Notice Period": payload.notice_period,
        "Please state your annual salary expectation": payload.salary_expectation,
        "Availability to travel": payload.travel_percentage,
        "Willing to relocate": payload.willing_to_relocate,
    }
    for key_lbl, ans in auto_qa.items():
        if not ans:
            continue
        nk = _normalize_key(key_lbl)
        row = (
            db.query(ScreeningQA)
            .filter(ScreeningQA.tenant_id == user.tenant_id, ScreeningQA.company_tenant == "global", ScreeningQA.normalized_key == nk)
            .first()
        )
        if row:
            row.answer = ans
        else:
            db.add(ScreeningQA(tenant_id=user.tenant_id, company_tenant="global", normalized_key=nk, question_text=key_lbl, answer=ans))

    for k, v in (payload.eeo_disclosures or {}).items():
        if v:
            nk = _normalize_key(k)
            row = (
                db.query(ScreeningQA)
                .filter(ScreeningQA.tenant_id == user.tenant_id, ScreeningQA.company_tenant == "global", ScreeningQA.normalized_key == nk)
                .first()
            )
            if row:
                row.answer = str(v)
            else:
                db.add(ScreeningQA(tenant_id=user.tenant_id, company_tenant="global", normalized_key=nk, question_text=k, answer=str(v)))

    if payload.mark_onboarding_complete:
        user.onboarding_completed = True

    db.commit()
    return {"status": "saved", "onboarding_completed": user.onboarding_completed}


@router.get("/qa")
def list_qa(user: CurrentUser, db: DbSession):
    rows = db.query(ScreeningQA).filter(ScreeningQA.tenant_id == user.tenant_id).order_by(ScreeningQA.company_tenant, ScreeningQA.normalized_key).all()
    return [
        {
            "id": r.id,
            "company_tenant": r.company_tenant,
            "normalized_key": r.normalized_key,
            "question_text": r.question_text,
            "answer": r.answer,
            "field_type": r.field_type,
            "required_only": r.required_only,
        }
        for r in rows
    ]


@router.post("/qa", status_code=status.HTTP_201_CREATED)
def upsert_qa(payload: QAUpsert, user: CurrentUser, db: DbSession):
    nk = _normalize_key(payload.question_text)
    scope = payload.company_tenant.lower().strip() or "global"
    existing = (
        db.query(ScreeningQA)
        .filter(ScreeningQA.tenant_id == user.tenant_id, ScreeningQA.company_tenant == scope, ScreeningQA.normalized_key == nk)
        .first()
    )
    if existing:
        existing.answer = payload.answer
        existing.question_text = payload.question_text
        existing.field_type = payload.field_type
        existing.required_only = payload.required_only
        db.commit()
        return {"id": existing.id, "normalized_key": nk, "status": "updated"}

    row = ScreeningQA(
        tenant_id=user.tenant_id,
        company_tenant=scope,
        normalized_key=nk,
        question_text=payload.question_text,
        answer=payload.answer,
        field_type=payload.field_type,
        required_only=payload.required_only,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "normalized_key": nk, "status": "created"}


@router.delete("/qa/{qa_id}")
def delete_qa(qa_id: str, user: CurrentUser, db: DbSession):
    row = db.query(ScreeningQA).filter(ScreeningQA.id == qa_id, ScreeningQA.tenant_id == user.tenant_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Q&A entry not found")
    db.delete(row)
    db.commit()
    return {"status": "deleted"}


@router.get("/cvs")
def list_base_cvs(user: CurrentUser, db: DbSession):
    rows = db.query(BaseCV).filter(BaseCV.tenant_id == user.tenant_id).order_by(BaseCV.created_at.desc()).all()
    return [{"id": r.id, "label": r.label, "filename": r.filename, "created_at": r.created_at.isoformat()} for r in rows]


@router.post("/cvs", status_code=status.HTTP_201_CREATED)
async def upload_base_cv(
    user: CurrentUser,
    db: DbSession,
    label: str = Form("Primary CV"),
    file: UploadFile = File(...),
):
    enforce_base_cv_limit(db, user.tenant_id)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    extracted = ""
    if file.filename and file.filename.lower().endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(raw))
            extracted = "\n".join(p.extract_text() or "" for p in reader.pages)
        except Exception:
            extracted = ""
    else:
        extracted = raw.decode("utf-8", errors="ignore")

    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", file.filename or "cv.pdf")
    obj_key = storage_service.put_bytes(user.tenant_id, f"base_cvs/{safe_name}", raw)

    cv = BaseCV(
        tenant_id=user.tenant_id,
        label=label,
        filename=safe_name,
        object_key=obj_key,
        extracted_text=extracted,
    )
    db.add(cv)

    parsed_profile = parse_cv_text(extracted, safe_name)
    profile = db.query(CandidateProfile).filter(CandidateProfile.tenant_id == user.tenant_id).first()
    if profile is None:
        profile = CandidateProfile(tenant_id=user.tenant_id, email=user.email)
        db.add(profile)

    for key, val in parsed_profile.items():
        if not hasattr(profile, key) or not val:
            continue
        cur = getattr(profile, key)
        if not cur:
            setattr(profile, key, val)

    db.commit()
    db.refresh(cv)
    return {
        "id": cv.id,
        "label": cv.label,
        "filename": cv.filename,
        "extracted_chars": len(extracted.strip()),
        "parsed_profile": parsed_profile,
    }


@router.post("/supporting-doc")
async def upload_supporting_doc(user: CurrentUser, db: DbSession, file: UploadFile = File(...)):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty supporting document")
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", file.filename or "supporting.pdf")
    obj_key = storage_service.put_bytes(user.tenant_id, f"supporting/{safe_name}", raw)
    profile = db.query(CandidateProfile).filter(CandidateProfile.tenant_id == user.tenant_id).first()
    if profile:
        profile.supporting_doc_key = obj_key
        db.commit()
    return {"status": "uploaded", "filename": safe_name}


@router.get("/credentials")
def list_credentials(user: CurrentUser, db: DbSession):
    rows = db.query(PortalCredential).filter(PortalCredential.tenant_id == user.tenant_id).all()
    return [
        {
            "id": r.id,
            "portal_type": r.portal_type,
            "portal_domain": r.portal_domain,
            "search_url": r.search_url,
            "login_url": r.login_url,
            "has_cookies": bool(r.encrypted_cookies),
            "encryption": "AES-256-GCM",
        }
        for r in rows
    ]


@router.post("/credentials", status_code=status.HTTP_201_CREATED)
def upsert_credential(payload: CredentialUpsert, user: CurrentUser, db: DbSession):
    enc_email = encrypt_secret(payload.email, aad=user.tenant_id)
    enc_pass = encrypt_secret(payload.password, aad=user.tenant_id)
    existing = (
        db.query(PortalCredential)
        .filter(
            PortalCredential.tenant_id == user.tenant_id,
            PortalCredential.portal_type == payload.portal_type,
            PortalCredential.portal_domain == payload.portal_domain,
        )
        .first()
    )
    if existing:
        existing.encrypted_email = enc_email
        existing.encrypted_password = enc_pass
        existing.search_url = payload.search_url
        existing.login_url = payload.login_url
        db.commit()
        return {"id": existing.id, "status": "updated"}

    row = PortalCredential(
        tenant_id=user.tenant_id,
        portal_type=payload.portal_type,
        portal_domain=payload.portal_domain,
        search_url=payload.search_url,
        login_url=payload.login_url,
        encrypted_email=enc_email,
        encrypted_password=enc_pass,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": "created"}


@router.delete("/credentials/{cred_id}")
def delete_credential(cred_id: str, user: CurrentUser, db: DbSession):
    row = db.query(PortalCredential).filter(PortalCredential.id == cred_id, PortalCredential.tenant_id == user.tenant_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Credential not found")
    db.delete(row)
    db.commit()
    return {"status": "deleted"}
