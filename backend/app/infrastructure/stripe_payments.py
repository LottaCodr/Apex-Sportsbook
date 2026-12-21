"""Stripe Checkout in test mode, with webhook-only wallet crediting."""
from datetime import datetime, timezone
import hashlib
import hmac
import json
import time
import uuid

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ConflictException, DomainValidationException, ForbiddenException, NotFoundException
from app.domain.enums import LedgerType
from app.infrastructure.models import LedgerEntryModel, PaymentModel
from app.infrastructure.repositories import WalletRepository


class StripeConfigurationError(RuntimeError):
    pass


class StripeRequestError(RuntimeError):
    pass


def create_checkout(db: Session, user, amount_minor: int, idempotency_key: str) -> dict:
    """Create a test checkout. Wallet funds are credited only by a verified webhook."""
    if settings.stripe_mode != "test":
        raise StripeConfigurationError("This deployment is configured for Stripe test mode only")
    if not settings.stripe_secret_key.startswith("sk_test_"):
        raise StripeConfigurationError("Configure a Stripe test secret key (sk_test_*)")
    if amount_minor <= 0:
        raise DomainValidationException("Deposit amount must be positive")
    if not idempotency_key or len(idempotency_key) > 128:
        raise DomainValidationException("A valid Idempotency-Key header is required")
    fingerprint = hashlib.sha256(str(amount_minor).encode()).hexdigest()
    payment = db.query(PaymentModel).filter(
        PaymentModel.user_id == user.id,
        PaymentModel.idempotency_key == idempotency_key,
    ).first()
    if payment:
        if payment.request_fingerprint != fingerprint:
            raise ConflictException("Idempotency key was already used for a different deposit")
        if payment.status != "pending":
            raise ConflictException("This deposit request is no longer pending; start a new checkout")
        if payment.checkout_url:
            return {"payment_id": payment.id, "checkout_url": payment.checkout_url}
    excluded_until = user.self_excluded_until
    if excluded_until:
        if excluded_until.tzinfo is None:
            excluded_until = excluded_until.replace(tzinfo=timezone.utc)
        if excluded_until > datetime.now(timezone.utc):
            raise ForbiddenException(f"You are self-excluded until {excluded_until.date()}")

    wallets = WalletRepository(db)
    wallet = wallets.get_by_user_id(user.id, lock=True)
    if not wallet:
        raise NotFoundException("Wallet not found")
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    paid = wallets.sum_deposits_since(wallet.id, today)
    pending_query = db.query(PaymentModel).filter(
        PaymentModel.user_id == user.id,
        PaymentModel.status == "pending",
        PaymentModel.created_at >= today,
    )
    if payment:
        pending_query = pending_query.filter(PaymentModel.id != payment.id)
    reserved = sum(row[0] for row in pending_query.with_entities(PaymentModel.amount_minor).all())
    if paid + reserved + amount_minor > user.daily_deposit_limit_cents:
        raise DomainValidationException("Daily deposit limit exceeded")

    if payment is None:
        payment = PaymentModel(
            id=str(uuid.uuid4()), user_id=user.id, amount_minor=amount_minor,
            currency=settings.currency_code.lower(), status="pending",
            idempotency_key=idempotency_key, request_fingerprint=fingerprint,
        )
        db.add(payment)
        db.commit()
    payment_id = payment.id

    base_url = settings.app_base_url.rstrip("/")
    form = {
        "mode": "payment",
        "success_url": f"{base_url}/?payment=success&session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{base_url}/?payment=cancelled&payment_key={idempotency_key}",
        "client_reference_id": payment_id,
        "metadata[payment_id]": payment_id,
        "metadata[user_id]": str(user.id),
        "line_items[0][quantity]": "1",
        "line_items[0][price_data][currency]": settings.currency_code.lower(),
        "line_items[0][price_data][unit_amount]": str(amount_minor),
        "line_items[0][price_data][product_data][name]": "Apex Sportsbook wallet deposit (test)",
    }
    try:
        response = httpx.post(
            "https://api.stripe.com/v1/checkout/sessions",
            data=form,
            auth=(settings.stripe_secret_key, ""),
            headers={"Idempotency-Key": f"apex-deposit-{payment_id}"},
            timeout=20,
        )
        response.raise_for_status()
        session = response.json()
        if not session.get("id") or not session.get("url"):
            raise StripeRequestError("Stripe response did not contain a checkout session")
        payment.checkout_session_id = session["id"]
        payment.checkout_url = session["url"]
        db.commit()
        return {"payment_id": payment_id, "checkout_url": payment.checkout_url}
    except (httpx.HTTPError, ValueError, StripeRequestError) as exc:
        payment.status = "failed"
        db.commit()
        if isinstance(exc, StripeRequestError):
            raise
        raise StripeRequestError("Could not create Stripe Checkout session") from exc


def verify_webhook_signature(payload: bytes, signature_header: str | None) -> dict:
    secret = settings.stripe_webhook_secret
    if not secret or not signature_header:
        raise ValueError("Stripe webhook signing secret is not configured")
    fields = {}
    for part in signature_header.split(","):
        key, sep, value = part.partition("=")
        if sep:
            fields.setdefault(key, []).append(value)
    timestamp = (fields.get("t") or [""])[0]
    signatures = fields.get("v1", [])
    if not timestamp or not signatures:
        raise ValueError("Malformed Stripe signature")
    try:
        timestamp_int = int(timestamp)
    except ValueError as exc:
        raise ValueError("Malformed Stripe timestamp") from exc
    if abs(time.time() - timestamp_int) > 300:
        raise ValueError("Stripe webhook signature timestamp is outside tolerance")
    signed_payload = timestamp.encode() + b"." + payload
    expected = hmac.new(secret.encode(), signed_payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, candidate) for candidate in signatures):
        raise ValueError("Invalid Stripe webhook signature")
    event = json.loads(payload)
    if settings.stripe_mode == "test" and event.get("livemode") is not False:
        raise ValueError("Live Stripe webhook rejected in test mode")
    return event


def process_webhook(db: Session, event: dict) -> None:
    event_type = event.get("type")
    data = (event.get("data") or {}).get("object") or {}
    if event_type not in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        if event_type == "checkout.session.expired":
            payment = db.query(PaymentModel).filter(
                PaymentModel.checkout_session_id == data.get("id"),
                PaymentModel.status == "pending",
            ).first()
            if payment:
                payment.status = "expired"
                db.commit()
        return
    if data.get("payment_status") != "paid":
        return

    metadata = data.get("metadata") or {}
    payment_id = metadata.get("payment_id")
    payment = db.query(PaymentModel).filter(PaymentModel.id == payment_id).with_for_update().first()
    if not payment:
        raise ValueError("Unknown payment reference")
    if payment.status == "paid":
        return
    if (
        payment.status != "pending"
        or payment.checkout_session_id != data.get("id")
        or metadata.get("user_id") != str(payment.user_id)
        or data.get("currency", "").lower() != payment.currency
        or data.get("amount_total") != payment.amount_minor
    ):
        raise ValueError("Stripe Checkout session does not match the pending deposit")

    wallet = WalletRepository(db).get_by_user_id(payment.user_id, lock=True)
    if not wallet:
        raise ValueError("Wallet not found for payment")
    wallet.balance_cents += payment.amount_minor
    WalletRepository(db).update_balance(wallet)
    db.add(LedgerEntryModel(
        wallet_id=wallet.id, amount_cents=payment.amount_minor,
        entry_type=LedgerType.DEPOSIT, description=f"Stripe test deposit {payment.id}",
    ))
    payment.status = "paid"
    payment.paid_at = datetime.now(timezone.utc)
    db.commit()
