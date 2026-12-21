from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api import schemas
from app.application import use_cases
from app.core.dependencies import get_current_admin
from app.infrastructure.database import get_db
from app.infrastructure.repositories import BetRepository, EventRepository

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.post("/events", response_model=schemas.EventResponse, status_code=201)
def create_event(
    payload: schemas.CreateEventRequest,
    db: Session = Depends(get_db),
    admin=Depends(get_current_admin),
):
    event = use_cases.create_event(
        db, payload.sport, payload.league, payload.home_team,
        payload.away_team, payload.start_time, payload.markets,
    )
    repo = EventRepository(db)
    return schemas.event_response(event, repo.get_markets(event.id))


@router.patch("/selections/{selection_id}/odds", response_model=schemas.SelectionResponse)
def update_odds(
    selection_id: int,
    payload: schemas.UpdateOddsRequest,
    db: Session = Depends(get_db),
    admin=Depends(get_current_admin),
):
    sel = use_cases.update_selection_odds(db, selection_id, payload.odds)
    # Push the new price to every connected client immediately.
    from app.infrastructure.live_sim import broadcast

    broadcast({"type": "odds", "selection_id": sel.id, "odds": sel.odds})
    return schemas.selection_response(sel)


@router.post("/events/{event_id}/settle", response_model=schemas.EventResponse)
def settle_event(
    event_id: int,
    payload: schemas.SettleEventRequest,
    db: Session = Depends(get_db),
    admin=Depends(get_current_admin),
):
    event = use_cases.settle_event(db, event_id, payload.home_score, payload.away_score)
    from app.infrastructure.live_sim import broadcast

    broadcast({"type": "settled", "event_id": event_id})
    repo = EventRepository(db)
    return schemas.event_response(event, repo.get_markets(event_id))


@router.get("/stats", response_model=schemas.AdminStatsResponse)
def stats(db: Session = Depends(get_db), admin=Depends(get_current_admin)):
    return BetRepository(db).stats()
