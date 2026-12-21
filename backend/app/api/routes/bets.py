from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.api import schemas
from app.application import use_cases
from app.core.dependencies import get_current_user
from app.domain import services
from app.domain.enums import BetStatus
from app.infrastructure.database import get_db
from app.infrastructure.repositories import BetRepository

router = APIRouter(prefix="/bets", tags=["Bets"])


@router.post("", response_model=schemas.BetResponse, status_code=201)
def place_bet(
    payload: schemas.PlaceBetRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=128),
):
    bet = use_cases.place_bet(db, user, payload.selection_ids, payload.stake_cents, idempotency_key)
    return schemas.bet_response(bet, BetRepository(db).get_legs(bet.id))


@router.get("", response_model=list[schemas.BetResponse])
def my_bets(db: Session = Depends(get_db), user=Depends(get_current_user)):
    repo = BetRepository(db)
    result = []
    for bet in repo.list_by_user(user.id):
        legs = repo.get_legs(bet.id)
        resp = schemas.bet_response(bet, legs)
        if bet.status == BetStatus.OPEN:
            resp.cashout_value_cents = services.calculate_cashout_cents(bet, legs)
        result.append(resp)
    return result


@router.post("/{bet_id}/cashout", response_model=schemas.BetResponse)
def cashout(bet_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    bet = use_cases.cash_out_bet(db, user, bet_id)
    return schemas.bet_response(bet, BetRepository(db).get_legs(bet.id))
