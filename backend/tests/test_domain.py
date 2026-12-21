"""Unit tests for the pure domain layer — no database involved."""
from datetime import datetime, timezone

from app.domain import services
from app.domain.entities import Bet, BetLeg, SportEvent
from app.domain.enums import BetStatus, EventStatus, LegStatus


def make_event(home: int, away: int) -> SportEvent:
    return SportEvent(
        id=1, sport="Football", league="Test", home_team="A", away_team="B",
        start_time=datetime.now(timezone.utc), status=EventStatus.FINISHED,
        home_score=home, away_score=away,
    )


def make_leg(status: LegStatus, odds: float = 2.0, leg_id: int = 1) -> BetLeg:
    return BetLeg(
        id=leg_id, bet_id=1, selection_id=1, event_id=1, market_id=1,
        odds_snapshot=odds, selection_name="Home", market_name="Match Winner",
        home_team="A", away_team="B", status=status,
    )


def test_match_winner():
    assert services.evaluate_selection("Match Winner", "Home", make_event(2, 1)) == LegStatus.WON
    assert services.evaluate_selection("Match Winner", "Home", make_event(1, 1)) == LegStatus.LOST
    assert services.evaluate_selection("Match Winner", "Draw", make_event(1, 1)) == LegStatus.WON
    assert services.evaluate_selection("Match Winner", "Away", make_event(0, 2)) == LegStatus.WON


def test_over_under():
    assert services.evaluate_selection("Over/Under 2.5", "Over 2.5", make_event(2, 1)) == LegStatus.WON
    assert services.evaluate_selection("Over/Under 2.5", "Under 2.5", make_event(1, 0)) == LegStatus.WON
    assert services.evaluate_selection("Over/Under 2.5", "Over 2.5", make_event(1, 1)) == LegStatus.LOST


def test_btts():
    assert services.evaluate_selection("BTTS", "Yes", make_event(1, 1)) == LegStatus.WON
    assert services.evaluate_selection("BTTS", "No", make_event(2, 0)) == LegStatus.WON


def test_unknown_market_is_void():
    assert services.evaluate_selection("Some Exotic Market", "Whatever", make_event(1, 0)) == LegStatus.VOID


def test_payout_calculation():
    assert services.calculate_payout_cents(1000, [2.0]) == 2000
    assert services.calculate_payout_cents(1000, [2.0, 1.5]) == 3000
    assert services.calculate_payout_cents(333, [1.91]) == 636  # rounding half-up


def test_settle_bet_status():
    assert services.settle_bet_status([make_leg(LegStatus.WON)]) == BetStatus.WON
    assert services.settle_bet_status([make_leg(LegStatus.WON), make_leg(LegStatus.LOST, leg_id=2)]) == BetStatus.LOST
    assert services.settle_bet_status([make_leg(LegStatus.VOID)]) == BetStatus.VOID
    assert services.settle_bet_status([make_leg(LegStatus.WON), make_leg(LegStatus.OPEN, leg_id=2)]) == BetStatus.OPEN


def test_cashout_pricing():
    bet = Bet(id=1, user_id=1, bet_type="accumulator", stake_cents=1000, potential_payout_cents=6000)
    legs = [make_leg(LegStatus.WON, odds=2.0), make_leg(LegStatus.OPEN, odds=3.0, leg_id=2)]
    # 1000 * 2.0 * 0.90 = 1800
    assert services.calculate_cashout_cents(bet, legs) == 1800
    # fully settled -> no cashout
    assert services.calculate_cashout_cents(bet, [make_leg(LegStatus.WON)]) == 0
