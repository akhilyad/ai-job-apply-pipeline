"""Subscription tier enforcement and atomic post-success credit metering."""

from __future__ import annotations

from datetime import date
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.core.config import TIER_CONFIG
from app.models.models import BaseCV, CreditLedger, Subscription


def get_tier_info(db: Session, tenant_id: str) -> tuple[Subscription, CreditLedger, dict]:
    sub = db.query(Subscription).filter(Subscription.tenant_id == tenant_id).first()
    ledger = db.query(CreditLedger).filter(CreditLedger.tenant_id == tenant_id).first()
    if sub is None:
        sub = Subscription(tenant_id=tenant_id, tier="free", status="active")
        db.add(sub)
    if ledger is None:
        ledger = CreditLedger(tenant_id=tenant_id, tailoring_remaining=3, auto_apply_remaining=0)
        db.add(ledger)
    db.flush()
    tier = sub.tier if sub.status in ("active", "trialing") else "free"
    cfg = TIER_CONFIG.get(tier, TIER_CONFIG["free"])
    return sub, ledger, cfg


def get_entitlements_summary(db: Session, tenant_id: str) -> dict:
    sub, ledger, cfg = get_tier_info(db, tenant_id)
    today_str = date.today().isoformat()
    daily_used = ledger.daily_scrape_count if ledger.daily_scrape_date == today_str else 0
    return {
        "tier": sub.tier,
        "status": sub.status,
        "max_base_cvs": cfg["max_base_cvs"],
        "daily_scrape_limit": cfg["daily_scrape_limit"],
        "daily_scrape_used": daily_used,
        "tailoring_credits_remaining": ledger.tailoring_remaining + ledger.topup_tailoring_credits,
        "auto_apply_credits_remaining": ledger.auto_apply_remaining + ledger.topup_auto_apply_credits,
        "monthly_tailoring_remaining": ledger.tailoring_remaining,
        "monthly_auto_apply_remaining": ledger.auto_apply_remaining,
        "topup_tailoring_credits": ledger.topup_tailoring_credits,
        "topup_auto_apply_credits": ledger.topup_auto_apply_credits,
        "priority_queue": cfg["priority_queue"],
        "proxy_enabled": cfg["proxy_enabled"],
        "hitl_pause_resume": cfg["hitl_pause_resume"],
    }


def enforce_base_cv_limit(db: Session, tenant_id: str) -> None:
    _, _, cfg = get_tier_info(db, tenant_id)
    limit = cfg["max_base_cvs"]
    if limit is None:
        return
    current = db.query(BaseCV).filter(BaseCV.tenant_id == tenant_id).count()
    if current >= limit:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "PAYWALL_BASE_CV_LIMIT",
                "message": f"{cfg['name']} plan allows up to {limit} base CV profile(s). Upgrade to add more.",
            },
        )


def enforce_daily_scrape_cap(db: Session, tenant_id: str, requested_count: int) -> int:
    """Return allowed scrape count for today, raising 402 if Free daily limit is exhausted."""
    _, ledger, cfg = get_tier_info(db, tenant_id)
    limit = cfg["daily_scrape_limit"]
    today_str = date.today().isoformat()
    if ledger.daily_scrape_date != today_str:
        ledger.daily_scrape_date = today_str
        ledger.daily_scrape_count = 0
    if limit is None:
        ledger.daily_scrape_count += requested_count
        return requested_count
    remaining = limit - ledger.daily_scrape_count
    if remaining <= 0:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "PAYWALL_SCRAPE_LIMIT",
                "message": f"Free plan allows up to {limit} matched jobs per day. Upgrade to Pro for unlimited scraping.",
            },
        )
    allowed = min(requested_count, remaining)
    ledger.daily_scrape_count += allowed
    return allowed


def require_tailoring_credit(db: Session, tenant_id: str) -> None:
    _, ledger, cfg = get_tier_info(db, tenant_id)
    if ledger.tailoring_remaining + ledger.topup_tailoring_credits <= 0:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "PAYWALL_TAILORING_LIMIT",
                "message": f"No tailoring credits remaining on {cfg['name']} plan. Upgrade or purchase a $15 top-up pack.",
            },
        )


def deduct_tailoring_credit(db: Session, tenant_id: str) -> None:
    """Deduct 1 tailoring credit ONLY after PDF generation succeeds."""
    _, ledger, _ = get_tier_info(db, tenant_id)
    if ledger.tailoring_remaining > 0:
        ledger.tailoring_remaining -= 1
    elif ledger.topup_tailoring_credits > 0:
        ledger.topup_tailoring_credits -= 1
    else:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Insufficient tailoring credits")


def require_auto_apply_credit(db: Session, tenant_id: str) -> dict:
    sub, ledger, cfg = get_tier_info(db, tenant_id)
    if sub.tier == "free" or (ledger.auto_apply_remaining + ledger.topup_auto_apply_credits <= 0):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "PAYWALL_AUTO_APPLY",
                "message": "Auto-Apply requires a Pro or Max plan (or available Auto-Apply credits).",
            },
        )
    return cfg


def deduct_auto_apply_credit(db: Session, tenant_id: str) -> None:
    """Deduct 1 auto-apply credit ONLY upon confirmed submission (never on timeout/block/pause)."""
    _, ledger, _ = get_tier_info(db, tenant_id)
    if ledger.auto_apply_remaining > 0:
        ledger.auto_apply_remaining -= 1
    elif ledger.topup_auto_apply_credits > 0:
        ledger.topup_auto_apply_credits -= 1
