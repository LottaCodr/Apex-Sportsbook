"""Domain entities: plain dataclasses, zero framework dependencies.

Money is ALWAYS integer cents. Odds are decimal odds (e.g. 2.10).
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from app.domain.enums import BetStatus, BetType, EventStatus, LegStatus, UserRole


@dataclass
class User:
    id: int
    email: str
    password_hash: str
    role: UserRole = UserRole.USER
    is_active: bool = True
    self_excluded_until: Optional[datetime] = None
    daily_deposit_limit_cents: int = 100_000
    created_at: Optional[datetime] = None


@dataclass
class Wallet:
    id: int
    user_id: int
    balance_cents: int = 0


@dataclass
class LedgerEntry:
    """One immutable money movement. The ledger is the source of truth;
    Wallet.balance_cents is a materialised cache of its sum."""
    id: int
    wallet_id: int
    amount_cents: int  # negative = debit
    entry_type: str
    reference_id: Optional[int] = None
    description: str = ""
    created_at: Optional[datetime] = None


@dataclass
class SportEvent:
    id: int
    sport: str
    league: str
    home_team: str
    away_team: str
    start_time: datetime
    status: EventStatus = EventStatus.UPCOMING
    home_score: int = 0
    away_score: int = 0


@dataclass
class Market:
    id: int
    event_id: int
    name: str
    is_active: bool = True
    selections: list = field(default_factory=list)


@dataclass
class Selection:
    id: int
    market_id: int
    name: str
    odds: float
    is_active: bool = True


@dataclass
class Bet:
    id: int
    user_id: int
    bet_type: BetType
    stake_cents: int
    potential_payout_cents: int
    status: BetStatus = BetStatus.OPEN
    cashout_amount_cents: Optional[int] = None
    placed_at: Optional[datetime] = None
    settled_at: Optional[datetime] = None
    idempotency_key: Optional[str] = None
    request_fingerprint: Optional[str] = None


@dataclass
class BetLeg:
    """A leg snapshots the odds (and names) at placement time, so a bet's
    payout can never change retroactively when odds move."""
    id: int
    bet_id: int
    selection_id: int
    event_id: int
    market_id: int
    odds_snapshot: float
    selection_name: str
    market_name: str
    home_team: str
    away_team: str
    status: LegStatus = LegStatus.OPEN
