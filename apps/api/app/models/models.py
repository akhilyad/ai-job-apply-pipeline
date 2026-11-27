"""Multi-tenant PostgreSQL/SQLAlchemy models (UUID keys + tenant_id isolation)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, default=_uuid, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.tenant_id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    tier: Mapped[str] = mapped_column(String(32), nullable=False, default="free")  # free | pro | max
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    stripe_customer_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class CreditLedger(Base):
    __tablename__ = "credit_ledger"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.tenant_id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    tailoring_remaining: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    auto_apply_remaining: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    topup_tailoring_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    topup_auto_apply_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_scrape_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_scrape_date: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.tenant_id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    last_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    salutation: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    phone_country_code: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    phone_number: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    phone_device_type: Mapped[str] = mapped_column(String(32), nullable=False, default="Mobile")
    street: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    postal_code: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    country: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    linkedin_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    portfolio_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    nationality: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    work_permit_status: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    work_permit_end_date: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    requires_sponsorship: Mapped[str] = mapped_column(String(16), nullable=False, default="No")
    notice_period: Mapped[str] = mapped_column(String(64), nullable=False, default="Immediately")
    salary_expectation: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    willing_to_relocate: Mapped[str] = mapped_column(String(16), nullable=False, default="Yes")
    travel_percentage: Mapped[str] = mapped_column(String(16), nullable=False, default="100%")
    education_entries: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    experience_entries: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    languages: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    skills: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    former_employers: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    eeo_disclosures: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    target_keywords: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    supporting_doc_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class ScreeningQA(Base):
    __tablename__ = "screening_qa"
    __table_args__ = (
        UniqueConstraint("tenant_id", "company_tenant", "normalized_key", name="uq_qa_tenant_company_key"),
        Index("ix_qa_tenant_company", "tenant_id", "company_tenant"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.tenant_id", ondelete="CASCADE"), nullable=False, index=True)
    company_tenant: Mapped[str] = mapped_column(String(120), nullable=False, default="global")
    normalized_key: Mapped[str] = mapped_column(String(255), nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    field_type: Mapped[str] = mapped_column(String(32), nullable=False, default="text")
    required_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class PortalCredential(Base):
    __tablename__ = "portal_credentials"
    __table_args__ = (
        UniqueConstraint("tenant_id", "portal_type", "portal_domain", name="uq_cred_tenant_portal"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.tenant_id", ondelete="CASCADE"), nullable=False, index=True)
    portal_type: Mapped[str] = mapped_column(String(32), nullable=False)  # workday | linkedin | tesla
    portal_domain: Mapped[str] = mapped_column(String(255), nullable=False)
    search_url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    login_url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    encrypted_email: Mapped[str] = mapped_column(Text, nullable=False)
    encrypted_password: Mapped[str] = mapped_column(Text, nullable=False)
    encrypted_cookies: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class BaseCV(Base):
    __tablename__ = "base_cvs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.tenant_id", ondelete="CASCADE"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ScrapedJob(Base):
    __tablename__ = "scraped_jobs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "portal_domain", "external_job_id", name="uq_job_tenant_ext"),
        Index("ix_job_tenant_score", "tenant_id", "match_score"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.tenant_id", ondelete="CASCADE"), nullable=False, index=True)
    external_job_id: Mapped[str] = mapped_column(String(120), nullable=False)
    portal_type: Mapped[str] = mapped_column(String(32), nullable=False)  # workday | linkedin | tesla
    portal_domain: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    employment_type: Mapped[str] = mapped_column(String(64), nullable=False, default="Full-time")
    posted_label: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    job_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    apply_url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    jd_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    match_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    match_reasoning: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TailoredDocument(Base):
    __tablename__ = "tailored_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.tenant_id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("scraped_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    base_cv_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("base_cvs.id", ondelete="SET NULL"), nullable=True)
    cv_object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    cover_letter_object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    cv_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    tailored_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    keywords_matched: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        Index("ix_app_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.tenant_id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("scraped_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    tailored_doc_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("tailored_documents.id", ondelete="SET NULL"), nullable=True)
    external_job_id: Mapped[str] = mapped_column(String(120), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(255), nullable=False)
    portal: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Queued")  # Queued | Running | Needs Input | Submitted | Failed
    queue_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="standard")
    step_logs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    pending_question: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    confirmation_screenshot_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class StripeWebhookEvent(Base):
    __tablename__ = "stripe_webhook_events"

    event_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
