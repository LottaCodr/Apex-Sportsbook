"""Sportradar schedule ingestion tests; no external API calls are made."""
import httpx
import pytest

from app.core.config import settings
from app.core.dependencies import get_current_admin
from app.main import app
from app.infrastructure.models import EventModel


@pytest.fixture
def bypass_admin_auth():
    app.dependency_overrides[get_current_admin] = lambda: object()
    yield
    app.dependency_overrides.pop(get_current_admin, None)


def test_sportradar_sync_imports_and_updates_fixture(client, monkeypatch, bypass_admin_auth):
    monkeypatch.setattr(settings, "sportradar_api_key", "test-api-key")
    monkeypatch.setattr(settings, "sportradar_api_base_url", "https://sportradar.test/soccer/trial/v4/en")
    payload = {"sport_events": [{
        "id": "sr:sport_event:test-001",
        "start_time": "2026-12-22T18:00:00+00:00",
        "sport_event_context": {"competition": {"name": "Test League", "sport": {"name": "Soccer"}}},
        "competitors": [
            {"qualifier": "home", "name": "Home FC"},
            {"qualifier": "away", "name": "Away FC"},
        ],
        "sport_event_status": {"status": "scheduled", "home_score": 0, "away_score": 0},
    }]}

    def fake_get(url, **kwargs):
        assert url.endswith("/schedules/2026-12-22/schedule.json")
        assert kwargs["params"]["api_key"] == "test-api-key"
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.infrastructure.sportradar.httpx.get", fake_get)
    response = client.post(
        "/api/admin/sports-data/sportradar/sync?schedule_date=2026-12-22",
    )
    assert response.status_code == 200
    assert response.json() == {"imported": 1, "updated": 0, "unchanged": 0}

    event = client.get("/api/events").json()
    imported = next(item for item in event if item["home_team"] == "Home FC")
    assert imported["away_team"] == "Away FC"
    assert imported["markets"] == []  # never invent prices or markets from a fixture feed

    payload["sport_events"][0]["sport_event_status"] = {
        "status": "inprogress", "home_score": 1, "away_score": 0,
    }
    updated = client.post(
        "/api/admin/sports-data/sportradar/sync?schedule_date=2026-12-22",
    )
    assert updated.status_code == 200
    assert updated.json() == {"imported": 0, "updated": 1, "unchanged": 0}
    from app.infrastructure.database import SessionLocal
    db = SessionLocal()
    try:
        row = db.query(EventModel).filter(EventModel.external_id == "sr:sport_event:test-001").one()
        assert row.status.value == "live"
        assert row.home_score == 1
    finally:
        db.close()
