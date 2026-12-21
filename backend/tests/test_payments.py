"""Stripe test-mode payments: funds are credited only through signed webhooks."""
import hashlib
import hmac
import json
import time

import httpx

from app.core.config import settings
from app.infrastructure.models import PaymentModel, UserModel


def _auth(client, email="stripe-test@example.com"):
    client.post("/api/auth/register", json={"email": email, "password": "Password123!"})
    response = client.post("/api/auth/login", json={"email": email, "password": "Password123!"})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_checkout_creates_pending_payment_without_crediting_wallet(client, monkeypatch):
    headers = _auth(client)
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_fake")
    monkeypatch.setattr(settings, "stripe_mode", "test")
    observed = {}

    def fake_post(url, **kwargs):
        observed["url"] = url
        observed["form"] = kwargs["data"]
        return httpx.Response(200, json={"id": "cs_test_123", "url": "https://checkout.stripe.test/session"}, request=httpx.Request("POST", url))

    monkeypatch.setattr("app.infrastructure.stripe_payments.httpx.post", fake_post)
    headers["Idempotency-Key"] = "deposit-request-001"
    response = client.post("/api/wallet/deposit/checkout", json={"amount_cents": 2500}, headers=headers)
    assert response.status_code == 200
    assert response.json()["checkout_url"] == "https://checkout.stripe.test/session"
    retry = client.post("/api/wallet/deposit/checkout", json={"amount_cents": 2500}, headers=headers)
    assert retry.status_code == 200
    assert retry.json()["payment_id"] == response.json()["payment_id"]
    changed = client.post("/api/wallet/deposit/checkout", json={"amount_cents": 3500}, headers=headers)
    assert changed.status_code == 409
    assert observed["form"]["line_items[0][price_data][currency]"] == "ngn"
    assert observed["form"]["line_items[0][price_data][unit_amount]"] == "2500"
    assert client.get("/api/wallet", headers=headers).json()["balance_cents"] == 10_000


def test_signed_stripe_webhook_credits_once(client, monkeypatch):
    headers = _auth(client, "webhook-test@example.com")
    from app.infrastructure.database import SessionLocal
    db = SessionLocal()
    try:
        user_id = db.query(UserModel).filter(UserModel.email == "webhook-test@example.com").one().id
        db.add(PaymentModel(
            id="payment-test-001", user_id=user_id, amount_minor=2500, currency="ngn",
            checkout_session_id="cs_test_paid", status="pending",
        ))
        db.commit()
    finally:
        db.close()

    secret = "whsec_test_example"
    monkeypatch.setattr(settings, "stripe_webhook_secret", secret)
    monkeypatch.setattr(settings, "stripe_mode", "test")
    event = {
        "id": "evt_test_001", "type": "checkout.session.completed", "livemode": False,
        "data": {"object": {
            "id": "cs_test_paid", "payment_status": "paid", "currency": "ngn", "amount_total": 2500,
            "metadata": {"payment_id": "payment-test-001", "user_id": str(user_id)},
        }},
    }
    payload = json.dumps(event, separators=(",", ":")).encode()
    timestamp = str(int(time.time()))
    signature = hmac.new(secret.encode(), timestamp.encode() + b"." + payload, hashlib.sha256).hexdigest()
    webhook_headers = {"Stripe-Signature": f"t={timestamp},v1={signature}"}

    first = client.post("/api/payments/stripe/webhook", content=payload, headers=webhook_headers)
    retry = client.post("/api/payments/stripe/webhook", content=payload, headers=webhook_headers)
    assert first.status_code == retry.status_code == 200
    assert client.get("/api/wallet", headers=headers).json()["balance_cents"] == 12_500
