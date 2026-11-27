"""Stripe Checkout, Entitlements, Pricing Tiers, and Webhook endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Header, Request
from pydantic import BaseModel
from app.core.config import TIER_CONFIG, TOPUP_PACK
from app.core.deps import CurrentUser, DbSession
from app.services.metering import get_entitlements_summary
from app.services.stripe_service import create_checkout_session, verify_and_handle_webhook

router = APIRouter(prefix="/api/billing", tags=["billing"])


class CheckoutRequest(BaseModel):
    product_key: str  # pro | max | topup


@router.get("/plans")
def list_plans():
    return {"tiers": TIER_CONFIG, "topup": TOPUP_PACK}


@router.get("/entitlements")
def get_entitlements(user: CurrentUser, db: DbSession):
    return get_entitlements_summary(db, user.tenant_id)


@router.post("/checkout")
def start_checkout(payload: CheckoutRequest, user: CurrentUser, db: DbSession):
    return create_checkout_session(db, user, payload.product_key)


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    db: DbSession,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
):
    payload_bytes = await request.body()
    return verify_and_handle_webhook(db, payload_bytes, stripe_signature)
