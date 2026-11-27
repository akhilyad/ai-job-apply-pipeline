"""Stripe Checkout & idempotent webhook billing/metering service."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
import stripe
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.core.config import TIER_CONFIG, TOPUP_PACK, get_settings
from app.models.models import CreditLedger, StripeWebhookEvent, Subscription, User


def create_checkout_session(db: Session, user: User, product_key: str) -> dict:
    """Create a Stripe hosted Checkout session for pro, max, or topup."""
    settings = get_settings()
    if product_key not in ("pro", "max", "topup"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid product_key")

    sub = db.query(Subscription).filter(Subscription.tenant_id == user.tenant_id).first()
    if product_key == "topup" and (sub is None or sub.tier == "free"):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Pay-As-You-Go top-ups are available for Pro and Max subscribers.",
        )

    if not settings.stripe_secret_key:
        # Local test mode when Stripe keys are not configured
        fake_session_id = f"cs_test_local_{uuid.uuid4().hex[:16]}"
        return {
            "checkout_url": f"{settings.frontend_url}/billing/success?session_id={fake_session_id}&product={product_key}",
            "session_id": fake_session_id,
            "mode": "local_test",
        }

    stripe.api_key = settings.stripe_secret_key
    price_map = {
        "pro": settings.stripe_price_pro_monthly,
        "max": settings.stripe_price_max_monthly,
        "topup": settings.stripe_price_topup_one_time,
    }
    mode = "payment" if product_key == "topup" else "subscription"
    price_id = price_map[product_key]

    line_item = (
        {"price": price_id, "quantity": 1}
        if price_id
        else {
            "price_data": {
                "currency": "usd",
                "unit_amount": (TOPUP_PACK["price_usd"] if product_key == "topup" else TIER_CONFIG[product_key]["price_monthly_usd"]) * 100,
                "product_data": {"name": f"ApplyPilot {product_key.title()}"},
                **({"recurring": {"interval": "month"}} if mode == "subscription" else {}),
            },
            "quantity": 1,
        }
    )

    session = stripe.checkout.Session.create(
        mode=mode,
        line_items=[line_item],
        customer_email=user.email,
        client_reference_id=user.tenant_id,
        metadata={"tenant_id": user.tenant_id, "product_key": product_key},
        success_url=f"{settings.frontend_url}/dashboard?checkout=success&session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{settings.frontend_url}/dashboard?checkout=cancelled",
        idempotency_key=f"chk_{user.tenant_id}_{product_key}_{uuid.uuid4().hex[:8]}",
    )
    return {"checkout_url": session.url, "session_id": session.id, "mode": "stripe"}


def apply_billing_event(db: Session, event_id: str, event_type: str, data_obj: dict) -> dict:
    """Idempotently process verified Stripe billing events."""
    if db.query(StripeWebhookEvent).filter(StripeWebhookEvent.event_id == event_id).first():
        return {"status": "already_processed"}

    meta = data_obj.get("metadata") or {}
    tenant_id = meta.get("tenant_id") or data_obj.get("client_reference_id")
    customer_id = data_obj.get("customer")

    sub = None
    if tenant_id:
        sub = db.query(Subscription).filter(Subscription.tenant_id == tenant_id).first()
    elif customer_id:
        sub = db.query(Subscription).filter(Subscription.stripe_customer_id == customer_id).first()

    if sub is not None:
        ledger = db.query(CreditLedger).filter(CreditLedger.tenant_id == sub.tenant_id).first()
        if ledger is None:
            ledger = CreditLedger(tenant_id=sub.tenant_id)
            db.add(ledger)

        if event_type == "checkout.session.completed":
            product_key = meta.get("product_key", "")
            if customer_id:
                sub.stripe_customer_id = customer_id
            if data_obj.get("subscription"):
                sub.stripe_subscription_id = data_obj.get("subscription")
            if product_key in ("pro", "max"):
                sub.tier = product_key
                sub.status = "active"
                cfg = TIER_CONFIG[product_key]
                ledger.tailoring_remaining = cfg["monthly_tailoring_credits"]
                ledger.auto_apply_remaining = cfg["monthly_auto_apply_credits"]
            elif product_key == "topup":
                ledger.topup_tailoring_credits += TOPUP_PACK["tailoring_credits"]
                ledger.topup_auto_apply_credits += TOPUP_PACK["auto_apply_credits"]

        elif event_type == "invoice.payment_succeeded" and sub.tier in ("pro", "max"):
            cfg = TIER_CONFIG[sub.tier]
            ledger.tailoring_remaining = cfg["monthly_tailoring_credits"]
            ledger.auto_apply_remaining = cfg["monthly_auto_apply_credits"]

        elif event_type == "customer.subscription.deleted":
            sub.tier = "free"
            sub.status = "cancelled"
            ledger.tailoring_remaining = 0
            ledger.auto_apply_remaining = 0

        elif event_type == "customer.subscription.updated":
            sub.status = data_obj.get("status", sub.status)

    db.add(StripeWebhookEvent(event_id=event_id, event_type=event_type, processed_at=datetime.now(timezone.utc)))
    db.commit()
    return {"status": "processed", "event_type": event_type}


def verify_and_handle_webhook(db: Session, payload_bytes: bytes, sig_header: str | None) -> dict:
    settings = get_settings()
    if settings.stripe_webhook_secret:
        if not sig_header:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing Stripe-Signature header")
        try:
            event = stripe.Webhook.construct_event(payload_bytes, sig_header, settings.stripe_webhook_secret)
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid Stripe signature: {exc}")
        return apply_billing_event(db, event["id"], event["type"], event["data"]["object"])

    if settings.app_env == "production":
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="STRIPE_WEBHOOK_SECRET not configured")

    import json
    event = json.loads(payload_bytes.decode("utf-8"))
    return apply_billing_event(db, event["id"], event["type"], event["data"]["object"])
