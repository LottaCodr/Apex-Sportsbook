"""Domain enumerations. No framework imports allowed in this package."""
from enum import Enum


class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"


class EventStatus(str, Enum):
    UPCOMING = "upcoming"
    LIVE = "live"
    FINISHED = "finished"
    CANCELLED = "cancelled"


class BetType(str, Enum):
    SINGLE = "single"
    ACCUMULATOR = "accumulator"


class BetStatus(str, Enum):
    OPEN = "open"
    WON = "won"
    LOST = "lost"
    VOID = "void"
    CASHED_OUT = "cashed_out"


class LegStatus(str, Enum):
    OPEN = "open"
    WON = "won"
    LOST = "lost"
    VOID = "void"


class LedgerType(str, Enum):
    WELCOME_BONUS = "welcome_bonus"
    DEPOSIT = "deposit"
    WITHDRAWAL = "withdrawal"
    BET_STAKE = "bet_stake"
    BET_PAYOUT = "bet_payout"
    CASHOUT = "cashout"
    REFUND = "refund"
