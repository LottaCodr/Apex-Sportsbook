from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api import schemas
from app.application import use_cases
from app.core.dependencies import get_current_user
from app.core.exceptions import NotFoundException
from app.infrastructure.database import get_db
from app.infrastructure.repositories import WalletRepository

router = APIRouter(prefix="/wallet", tags=["Wallet"])


def _wallet_or_404(db: Session, user_id: int):
    wallet = WalletRepository(db).get_by_user_id(user_id)
    if not wallet:
        raise NotFoundException("Wallet not found")
    return wallet


@router.get("", response_model=schemas.WalletResponse)
def get_wallet(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return schemas.wallet_response(_wallet_or_404(db, user.id))


@router.post("/deposit", response_model=schemas.WalletResponse)
def deposit(
    payload: schemas.AmountRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return schemas.wallet_response(use_cases.deposit(db, user, payload.amount_cents))


@router.post("/withdraw", response_model=schemas.WalletResponse)
def withdraw(
    payload: schemas.AmountRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return schemas.wallet_response(use_cases.withdraw(db, user, payload.amount_cents))


@router.get("/transactions", response_model=list[schemas.LedgerEntryResponse])
def transactions(db: Session = Depends(get_db), user=Depends(get_current_user)):
    wallet = _wallet_or_404(db, user.id)
    entries = WalletRepository(db).get_ledger_entries(wallet.id)
    return [schemas.ledger_response(e) for e in entries]
