"""Pure domain services: settlement rules, payout maths, cash-out pricing.

These functions take entities and return values. No I/O, no database,
no FastAPI. They are unit-tested in tests/test_domain.py.
"""
from decimal import ROUND_HALF_UP, Decimal

from app.domain.entities import Bet, BetLeg, SportEvent
from app.domain.enums import BetStatus, LegStatus


def calculate_payout_cents(stake_cents: int, odds_list: list[float]) -> int:
    """stake * product(odds), rounded half-up to the nearest cent."""
    total = Decimal(stake_cents)
    for odds in odds_list:
        total *= Decimal(str(odds))
    return int(total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def evaluate_selection(market_name: str, selection_name: str, event: SportEvent) -> LegStatus:
    """Did this selection win, given the final score?

    Supports Match Winner (1X2), Over/Under and BTTS markets.
    Unknown markets settle as VOID (stake refunded) rather than guessed.
    """
    home, away = event.home_score, event.away_score
    market = market_name.strip().lower()
    name = selection_name.strip().lower()

    if "match winner" in market or "1x2" in market:
        if name in ("home", "1", "home win"):
            return LegStatus.WON if home > away else LegStatus.LOST
        if name in ("draw", "x"):
            return LegStatus.WON if home == away else LegStatus.LOST
        if name in ("away", "2", "away win"):
            return LegStatus.WON if away > home else LegStatus.LOST

    if "over/under" in market or "total goals" in market:
        parts = name.split()
        if len(parts) == 2:
            try:
                line = float(parts[1])
            except ValueError:
                return LegStatus.VOID
            total = home + away
            if parts[0] == "over":
                return LegStatus.WON if total > line else LegStatus.LOST
            if parts[0] == "under":
                return LegStatus.WON if total < line else LegStatus.LOST

    if "btts" in market or "both teams" in market:
        both_scored = home > 0 and away > 0
        if name == "yes":
            return LegStatus.WON if both_scored else LegStatus.LOST
        if name == "no":
            return LegStatus.WON if not both_scored else LegStatus.LOST

    return LegStatus.VOID


def settle_bet_status(legs: list[BetLeg]) -> BetStatus:
    """Aggregate leg statuses into a bet status.

    A bet stays OPEN while any leg is still pending (accumulators span
    multiple events). Any LOST leg loses the bet. All-VOID refunds.
    """
    statuses = {leg.status for leg in legs}
    if LegStatus.LOST in statuses:
        return BetStatus.LOST
    if LegStatus.OPEN in statuses:
        return BetStatus.OPEN
    if statuses == {LegStatus.VOID}:
        return BetStatus.VOID
    return BetStatus.WON  # only WON/VOID mix remains


def calculate_cashout_cents(bet: Bet, legs: list[BetLeg]) -> int:
    """Cash-out offer: stake * product(won legs' odds) * 0.90 margin,
    capped at 95% of the potential payout. Zero if nothing is settled yet
    or the bet is fully settled."""
    open_legs = [leg for leg in legs if leg.status == LegStatus.OPEN]
    if not open_legs:
        return 0
    value = Decimal(bet.stake_cents)
    for leg in legs:
        if leg.status == LegStatus.WON:
            value *= Decimal(str(leg.odds_snapshot))
    value *= Decimal("0.90")  # bookmaker margin
    cap = Decimal(bet.potential_payout_cents) * Decimal("0.95")
    return int(min(value, cap).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
