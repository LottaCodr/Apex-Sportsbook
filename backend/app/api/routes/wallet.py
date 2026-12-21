from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.api import schemas
from app.core.config import settings
from app.application import use_cases
from app.core.dependencies import get_current_user
from app.core.exceptions import NotFoundException
from app.infrastructure.database import get_db
from app.infrastructure.repositories import WalletRepository
from app.infrastructure.stripe_payments import (
    StripeConfigurationError, StripeRequestError, create_checkout,
)

router = APIRouter(prefix="/wallet", tags=["Wallet"])


def _wallet_or_404(db: Session, user_id: int):
    wallet = WalletRepository(db).get_by_user_id(user_id)
    if not wallet:
        raise NotFoundException("Wallet not found")
    return wallet


@router.get("", response_model=schemas.WalletResponse)
def get_wallet(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return schemas.wallet_response(_wallet_or_404(db, user.id))


@router.post("/deposit/checkout")
def create_deposit_checkout(
    payload: schemas.AmountRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=128),
):
    try:
        return create_checkout(db, user, payload.amount_cents, idempotency_key)
    except StripeConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except StripeRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/deposit", response_model=schemas.WalletResponse)
def deposit(
    payload: schemas.AmountRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    if not settings.demo_wallet_operations_enabled:
        raise HTTPException(status_code=410, detail="Direct wallet credits are disabled; use Stripe Checkout")
    return schemas.wallet_response(use_cases.deposit(db, user, payload.amount_cents))


@router.post("/withdraw", response_model=schemas.WalletResponse)
def withdraw(
    payload: schemas.AmountRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    if not settings.demo_wallet_operations_enabled:
        raise HTTPException(status_code=503, detail="Withdrawals are not configured for this deployment")
    return schemas.wallet_response(use_cases.withdraw(db, user, payload.amount_cents))


@router.get("/transactions", response_model=list[schemas.LedgerEntryResponse])
def transactions(db: Session = Depends(get_db), user=Depends(get_current_user)):
    wallet = _wallet_or_404(db, user.id)
    entries = WalletRepository(db).get_ledger_entries(wallet.id)
    return [schemas.ledger_response(e) for e in entries]
