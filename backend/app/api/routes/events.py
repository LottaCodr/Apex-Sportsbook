from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api import schemas
from app.core.exceptions import NotFoundException
from app.infrastructure.database import get_db
from app.infrastructure.repositories import EventRepository

router = APIRouter(prefix="/events", tags=["Events"])


@router.get("", response_model=list[schemas.EventResponse])
def list_events(
    sport: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    repo = EventRepository(db)
    events = repo.list_events(sport=sport, status=status)
    return [schemas.event_response(e, repo.get_markets(e.id)) for e in events]


@router.get("/{event_id}", response_model=schemas.EventResponse)
def get_event(event_id: int, db: Session = Depends(get_db)):
    repo = EventRepository(db)
    event = repo.get_by_id(event_id)
    if not event:
        raise NotFoundException("Event not found")
    return schemas.event_response(event, repo.get_markets(event_id))
