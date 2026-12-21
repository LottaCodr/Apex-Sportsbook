"""Live odds simulation + SSE pub/sub hub.

Every 5 seconds: nudge odds on live events, occasionally register a goal,
occasionally finish an event (which auto-settles all open bets through the
same use case admins use). Changes are broadcast to SSE subscribers.

In production this becomes a separate odds-feed service publishing to
Redis pub/sub; the broadcast interface stays identical.
"""
import asyncio
import json
import random

from app.infrastructure.database import SessionLocal
from app.infrastructure.models import EventModel, EventStatus

subscribers: set[asyncio.Queue] = set()


def broadcast(message: dict) -> None:
    payload = json.dumps(message)
    for queue in list(subscribers):
        queue.put_nowait(payload)


async def run_live_simulation() -> None:
    while True:
        await asyncio.sleep(5)
        db = SessionLocal()
        try:
            live_events = db.query(EventModel).filter(EventModel.status == EventStatus.LIVE).all()
            for event in live_events:
                if random.random() < 0.25:  # goal scored
                    if random.random() < 0.5:
                        event.home_score += 1
                    else:
                        event.away_score += 1
                    broadcast({
                        "type": "score", "event_id": event.id,
                        "home_score": event.home_score, "away_score": event.away_score,
                    })
                for market in event.markets:
                    for selection in market.selections:
                        if not selection.is_active:
                            continue
                        delta = random.uniform(-0.05, 0.05)
                        new_odds = round(max(1.05, selection.odds * (1 + delta)), 2)
                        if new_odds != selection.odds:
                            selection.odds = new_odds
                            broadcast({"type": "odds", "selection_id": selection.id, "odds": new_odds})
                if random.random() < 0.08:  # full time -> auto-settle
                    from app.application.use_cases import settle_event

                    settle_event(db, event.id, event.home_score, event.away_score)
                    broadcast({"type": "settled", "event_id": event.id})
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
