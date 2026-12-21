"""Request/response schemas + explicit entity -> response mappers.

Mappers are explicit (not from_attributes) so the API contract is stable
even if domain entities change.
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field

from app.domain.entities import Bet, BetLeg, LedgerEntry, Market, Selection, SportEvent, User, Wallet


# ------------------------------------------------------------------ requests
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class PlaceBetRequest(BaseModel):
    selection_ids: list[int] = Field(min_length=1)
    stake_cents: int = Field(gt=0)


class AmountRequest(BaseModel):
    amount_cents: int = Field(gt=0)


class CreateSelectionRequest(BaseModel):
    name: str
    odds: float = Field(gt=1.0)


class CreateMarketRequest(BaseModel):
    name: str
    selections: list[CreateSelectionRequest] = Field(min_length=2)


class CreateEventRequest(BaseModel):
    sport: str
    league: str
    home_team: str
    away_team: str
    start_time: datetime
    markets: list[CreateMarketRequest] = Field(min_length=1)


class UpdateOddsRequest(BaseModel):
    odds: float = Field(gt=1.0)


class SettleEventRequest(BaseModel):
    home_score: int = Field(ge=0)
    away_score: int = Field(ge=0)


class SetDepositLimitRequest(BaseModel):
    daily_deposit_limit_cents: int = Field(gt=0)


class SelfExcludeRequest(BaseModel):
    days: int = Field(ge=1, le=365)


# ------------------------------------------------------------------ responses
class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: int
    email: str
    role: str
    is_active: bool
    self_excluded_until: Optional[datetime] = None
    daily_deposit_limit_cents: int


class SelectionResponse(BaseModel):
    id: int
    market_id: int
    name: str
    odds: float
    is_active: bool


class MarketResponse(BaseModel):
    id: int
    event_id: int
    name: str
    is_active: bool
    selections: list[SelectionResponse]


class EventResponse(BaseModel):
    id: int
    sport: str
    league: str
    home_team: str
    away_team: str
    start_time: datetime
    status: str
    home_score: int
    away_score: int
    markets: list[MarketResponse] = []


class BetLegResponse(BaseModel):
    id: int
    selection_id: int
    event_id: int
    odds_snapshot: float
    selection_name: str
    market_name: str
    home_team: str
    away_team: str
    status: str


class BetResponse(BaseModel):
    id: int
    bet_type: str
    stake_cents: int
    potential_payout_cents: int
    status: str
    cashout_amount_cents: Optional[int] = None
    placed_at: Optional[datetime] = None
    settled_at: Optional[datetime] = None
    legs: list[BetLegResponse] = []
    cashout_value_cents: Optional[int] = None


class WalletResponse(BaseModel):
    id: int
    user_id: int
    balance_cents: int


class LedgerEntryResponse(BaseModel):
    id: int
    amount_cents: int
    entry_type: str
    reference_id: Optional[int] = None
    description: str
    created_at: Optional[datetime] = None


class AdminStatsResponse(BaseModel):
    total_bets: int
    total_staked_cents: int
    total_paid_out_cents: int
    open_liability_cents: int
    ggr_cents: int


# ------------------------------------------------------------------ mappers
def user_response(u: User) -> UserResponse:
    return UserResponse(
        id=u.id, email=u.email, role=u.role.value, is_active=u.is_active,
        self_excluded_until=u.self_excluded_until,
        daily_deposit_limit_cents=u.daily_deposit_limit_cents,
    )


def selection_response(s: Selection) -> SelectionResponse:
    return SelectionResponse(id=s.id, market_id=s.market_id, name=s.name, odds=s.odds, is_active=s.is_active)


def market_response(m: Market) -> MarketResponse:
    return MarketResponse(
        id=m.id, event_id=m.event_id, name=m.name, is_active=m.is_active,
        selections=[selection_response(s) for s in m.selections],
    )


def event_response(e: SportEvent, markets: list[Market]) -> EventResponse:
    return EventResponse(
        id=e.id, sport=e.sport, league=e.league, home_team=e.home_team, away_team=e.away_team,
        start_time=e.start_time, status=e.status.value, home_score=e.home_score,
        away_score=e.away_score, markets=[market_response(m) for m in markets],
    )


def leg_response(leg: BetLeg) -> BetLegResponse:
    return BetLegResponse(
        id=leg.id, selection_id=leg.selection_id, event_id=leg.event_id,
        odds_snapshot=leg.odds_snapshot, selection_name=leg.selection_name,
        market_name=leg.market_name, home_team=leg.home_team, away_team=leg.away_team,
        status=leg.status.value,
    )


def bet_response(b: Bet, legs: list[BetLeg]) -> BetResponse:
    return BetResponse(
        id=b.id, bet_type=b.bet_type.value, stake_cents=b.stake_cents,
        potential_payout_cents=b.potential_payout_cents, status=b.status.value,
        cashout_amount_cents=b.cashout_amount_cents, placed_at=b.placed_at,
        settled_at=b.settled_at, legs=[leg_response(leg) for leg in legs],
    )


def wallet_response(w: Wallet) -> WalletResponse:
    return WalletResponse(id=w.id, user_id=w.user_id, balance_cents=w.balance_cents)


def ledger_response(e: LedgerEntry) -> LedgerEntryResponse:
    return LedgerEntryResponse(
        id=e.id, amount_cents=e.amount_cents, entry_type=e.entry_type.value,
        reference_id=e.reference_id, description=e.description, created_at=e.created_at,
    )
