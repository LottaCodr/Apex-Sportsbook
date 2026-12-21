"""Idempotent seed: demo users + a realistic fixture list."""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.domain.entities import LedgerEntry, Market, Selection, SportEvent, User, Wallet
from app.domain.enums import EventStatus, LedgerType, UserRole
from app.infrastructure.repositories import EventRepository, UserRepository, WalletRepository


def _football_markets(home: float, draw: float, away: float,
                      over: float, under: float, btts_yes: float, btts_no: float) -> list[Market]:
    return [
        Market(id=0, event_id=0, name="Match Winner", selections=[
            Selection(id=0, market_id=0, name="Home", odds=home),
            Selection(id=0, market_id=0, name="Draw", odds=draw),
            Selection(id=0, market_id=0, name="Away", odds=away),
        ]),
        Market(id=0, event_id=0, name="Over/Under 2.5", selections=[
            Selection(id=0, market_id=0, name="Over 2.5", odds=over),
            Selection(id=0, market_id=0, name="Under 2.5", odds=under),
        ]),
        Market(id=0, event_id=0, name="BTTS", selections=[
            Selection(id=0, market_id=0, name="Yes", odds=btts_yes),
            Selection(id=0, market_id=0, name="No", odds=btts_no),
        ]),
    ]


def seed_database(db: Session) -> None:
    users = UserRepository(db)
    if users.get_by_email("admin@sportsbook.com"):
        return  # already seeded

    admin = User(id=0, email="admin@sportsbook.com", password_hash=hash_password("Admin123!"), role=UserRole.ADMIN)
    demo = User(id=0, email="demo@sportsbook.com", password_hash=hash_password("Demo123!"), role=UserRole.USER)
    users.create(admin)
    users.create(demo)

    wallets = WalletRepository(db)
    for user in (admin, demo):
        wallet = wallets.create(Wallet(id=0, user_id=user.id, balance_cents=settings.welcome_bonus_cents))
        wallets.add_ledger_entry(
            LedgerEntry(id=0, wallet_id=wallet.id, amount_cents=settings.welcome_bonus_cents,
                        entry_type=LedgerType.WELCOME_BONUS, description="Welcome bonus")
        )

    now = datetime.now(timezone.utc)
    events = EventRepository(db)
    fixtures = [
        # sport, league, home, away, start, status, hs, as, markets
        ("Football", "La Liga", "Real Madrid", "Barcelona", now - timedelta(minutes=35),
         EventStatus.LIVE, 1, 1, _football_markets(2.10, 3.40, 3.10, 1.85, 1.95, 1.70, 2.10)),
        ("Football", "Premier League", "Arsenal", "Chelsea", now + timedelta(days=1),
         EventStatus.UPCOMING, 0, 0, _football_markets(1.95, 3.50, 3.60, 1.90, 1.90, 1.75, 2.00)),
        ("Football", "La Liga", "Atlético", "Sevilla", now + timedelta(days=2),
         EventStatus.UPCOMING, 0, 0, _football_markets(2.40, 3.10, 2.90, 2.00, 1.80, 1.80, 1.95)),
        ("Football", "Bundesliga", "Bayern", "Dortmund", now + timedelta(days=3),
         EventStatus.UPCOMING, 0, 0, _football_markets(1.70, 3.80, 4.20, 1.65, 2.20, 1.60, 2.30)),
        ("Basketball", "EuroLeague", "Real Madrid", "Barcelona", now + timedelta(days=1),
         EventStatus.UPCOMING, 0, 0, [
             Market(id=0, event_id=0, name="Match Winner", selections=[
                 Selection(id=0, market_id=0, name="Home", odds=1.80),
                 Selection(id=0, market_id=0, name="Away", odds=2.00),
             ]),
         ]),
        ("Basketball", "NBA", "Lakers", "Celtics", now - timedelta(minutes=20),
         EventStatus.LIVE, 45, 42, [
             Market(id=0, event_id=0, name="Match Winner", selections=[
                 Selection(id=0, market_id=0, name="Home", odds=1.75),
                 Selection(id=0, market_id=0, name="Away", odds=2.05),
             ]),
         ]),
    ]
    for sport, league, home, away, start, status, hs, as_, markets in fixtures:
        event = SportEvent(
            id=0, sport=sport, league=league, home_team=home, away_team=away,
            start_time=start, status=status, home_score=hs, away_score=as_,
        )
        events.create_event(event, markets)
