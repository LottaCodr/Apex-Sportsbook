"""Public payment-provider webhooks."""
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.infrastructure.database import get_db
from app.infrastructure.stripe_payments import process_webhook, verify_webhook_signature

router = APIRouter(prefix="/payments", tags=["Payments"])


@router.post("/stripe/webhook")
async def stripe_webhook(
    request: Request,
    db: Session = Depends(get_db),
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
):
    payload = await request.body()
    try:
        event = verify_webhook_signature(payload, stripe_signature)
        process_webhook(db, event)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"received": True}
