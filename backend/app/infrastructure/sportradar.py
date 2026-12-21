"""Small Sportradar schedule adapter. Odds are intentionally not fabricated.

The API base URL is configurable because Sportradar products use different
sport/version/access-level paths; point it at the schedule API enabled for the
account. This connector imports fixture, competitor, score, and status data.
"""
import asyncio
import logging
from datetime import date, datetime, timezone

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.domain.enums import EventStatus
from app.infrastructure.models import EventModel


class SportradarConfigurationError(RuntimeError):
    pass


class SportradarRequestError(RuntimeError):
    pass


def _status(raw: str) -> EventStatus:
    normalized = (raw or "scheduled").lower().replace("_", "")
    if normalized in {"live", "inprogress", "period", "halftime", "overtime"}:
        return EventStatus.LIVE
    if normalized in {"closed", "complete", "completed", "ended", "finished"}:
        return EventStatus.FINISHED
    if normalized in {"canceled", "cancelled", "postponed"}:
        return EventStatus.CANCELLED
    return EventStatus.UPCOMING


def _items(payload: dict) -> list[dict]:
    """Accept the common schedule list and summary wrapper response shapes."""
    raw_items = payload.get("sport_events") or payload.get("summaries") or []
    result = []
    for item in raw_items:
        event = item.get("sport_event") or item
        status = item.get("sport_event_status") or item.get("status") or {}
        result.append((event, status))
    return result


def _competitors(event: dict) -> tuple[str, str]:
    home = away = None
    for competitor in event.get("competitors", []):
        qualifier = (competitor.get("qualifier") or "").lower()
        if qualifier == "home":
            home = competitor.get("name")
        elif qualifier == "away":
            away = competitor.get("name")
    # Some Sportradar products use home_competitor / away_competitor.
    home = home or (event.get("home_competitor") or {}).get("name")
    away = away or (event.get("away_competitor") or {}).get("name")
    if not home or not away:
        raise ValueError("Sportradar event is missing home/away competitors")
    return home, away


def sync_daily_schedule(db: Session, schedule_date: date | None = None) -> dict:
    if not settings.sportradar_api_key:
        raise SportradarConfigurationError("Configure SPORTRADAR_API_KEY before syncing sports data")
    day = schedule_date or datetime.now(timezone.utc).date()
    base = settings.sportradar_api_base_url.rstrip("/")
    url = f"{base}/schedules/{day.isoformat()}/schedule.json"
    try:
        response = httpx.get(url, params={"api_key": settings.sportradar_api_key}, timeout=20)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise SportradarRequestError("Could not retrieve the Sportradar daily schedule") from exc

    imported = updated = unchanged = 0
    changed_live_scores = []
    schedule_changed = False
    try:
        for event_data, status_data in _items(payload):
            external_id = event_data.get("id") or event_data.get("sport_event_id")
            start_time_raw = event_data.get("start_time")
            if not external_id or not start_time_raw:
                continue
            home, away = _competitors(event_data)
            start_time = datetime.fromisoformat(start_time_raw.replace("Z", "+00:00"))
            if start_time.tzinfo is None:
                start_time = start_time.replace(tzinfo=timezone.utc)
            competition = event_data.get("sport_event_context") or {}
            competition = competition.get("competition") or {}
            league = competition.get("name") or "Sportradar"
            sport_name = ((competition.get("sport") or {}).get("name") or "Football")
            event_status = _status(status_data.get("status") if isinstance(status_data, dict) else str(status_data))
            home_score = status_data.get("home_score", 0) if isinstance(status_data, dict) else 0
            away_score = status_data.get("away_score", 0) if isinstance(status_data, dict) else 0
            row = db.query(EventModel).filter(EventModel.external_id == external_id).first()
            if row is None:
                row = EventModel(
                    external_id=external_id, sport=sport_name, league=league,
                    home_team=home, away_team=away, start_time=start_time,
                    status=event_status, home_score=home_score or 0, away_score=away_score or 0,
                )
                db.add(row)
                imported += 1
                schedule_changed = True
            elif (
                row.sport, row.league, row.home_team, row.away_team, row.start_time,
                row.status.value, row.home_score, row.away_score,
            ) != (
                sport_name, league, home, away, start_time,
                event_status.value, home_score or 0, away_score or 0,
            ):
                score_changed = row.home_score != (home_score or 0) or row.away_score != (away_score or 0)
                row.sport = sport_name
                row.league = league
                row.home_team = home
                row.away_team = away
                row.start_time = start_time
                row.status = event_status
                row.home_score = home_score or 0
                row.away_score = away_score or 0
                if event_status == EventStatus.LIVE and score_changed:
                    changed_live_scores.append({
                        "type": "score", "event_id": row.id,
                        "home_score": row.home_score, "away_score": row.away_score,
                    })
                updated += 1
                schedule_changed = True
            else:
                unchanged += 1
        db.commit()
    except Exception:
        db.rollback()
        raise

    if schedule_changed or changed_live_scores:
        from app.infrastructure.live_sim import broadcast
        if schedule_changed:
            broadcast({"type": "schedule"})
        for score_update in changed_live_scores:
            broadcast(score_update)
    return {"imported": imported, "updated": updated, "unchanged": unchanged}


def _sync_current_schedule() -> None:
    from app.infrastructure.database import SessionLocal
    db = SessionLocal()
    try:
        sync_daily_schedule(db)
    finally:
        db.close()


async def run_sportradar_sync(interval_seconds: int = 60) -> None:
    """Poll today's authorized schedule feed and broadcast score changes."""
    while True:
        try:
            await asyncio.to_thread(_sync_current_schedule)
        except Exception as exc:
            # Do not log request URLs: Sportradar authenticates via a query key.
            logging.error("Sportradar schedule sync failed (%s)", type(exc).__name__)
        await asyncio.sleep(interval_seconds)
