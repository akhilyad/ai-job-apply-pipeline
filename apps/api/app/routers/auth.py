"""Authentication and atomic tenant provisioning endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from app.core.deps import CurrentUser, DbSession
from app.core.security import create_access_token, hash_password, verify_password
from app.models.models import CandidateProfile, CreditLedger, Subscription, User
from app.services.metering import get_entitlements_summary

router = APIRouter(prefix="/api/auth", tags=["auth"])


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: DbSession):
    email_norm = payload.email.lower().strip()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    parts = payload.full_name.strip().split(" ", 1)
    first_name = parts[0] if parts and parts[0] else ""
    last_name = parts[1] if len(parts) > 1 else ""

    user = User(email=email_norm, password_hash=hash_password(payload.password), full_name=payload.full_name.strip())
    db.add(user)
    db.flush()

    db.add(Subscription(tenant_id=user.tenant_id, tier="free", status="active"))
    db.add(CreditLedger(tenant_id=user.tenant_id, tailoring_remaining=3, auto_apply_remaining=0))
    db.add(CandidateProfile(tenant_id=user.tenant_id, first_name=first_name, last_name=last_name, email=email_norm))
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.tenant_id, user.email)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "tenant_id": user.tenant_id,
            "email": user.email,
            "full_name": user.full_name,
            "onboarding_completed": user.onboarding_completed,
        },
        "entitlements": get_entitlements_summary(db, user.tenant_id),
    }


@router.post("/login")
def login(payload: LoginRequest, db: DbSession):
    email_norm = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email_norm).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    token = create_access_token(user.id, user.tenant_id, user.email)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "tenant_id": user.tenant_id,
            "email": user.email,
            "full_name": user.full_name,
            "onboarding_completed": user.onboarding_completed,
        },
        "entitlements": get_entitlements_summary(db, user.tenant_id),
    }


@router.get("/me")
def me(user: CurrentUser, db: DbSession):
    return {
        "user": {
            "id": user.id,
            "tenant_id": user.tenant_id,
            "email": user.email,
            "full_name": user.full_name,
            "onboarding_completed": user.onboarding_completed,
        },
        "entitlements": get_entitlements_summary(db, user.tenant_id),
    }
