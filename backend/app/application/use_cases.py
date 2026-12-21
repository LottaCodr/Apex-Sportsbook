"""Use cases: one function per business operation.

Each use case is a single database transaction: validate -> lock wallet row
-> mutate balance -> append ledger entry -> persist bet/event -> commit.
If anything raises, the transaction rolls back and no money moves.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json

from app.core.config import settings
from app.core.exceptions import (
    ConflictException,
    DomainValidationException,
    ForbiddenException,
    InsufficientFundsException,
    NotFoundException,
)
from app.core.security import hash_password, verify_password
from app.domain import services
from app.domain.entities import Bet, BetLeg, LedgerEntry, Market, Selection, SportEvent, User, Wallet
from app.domain.enums import BetStatus, BetType, EventStatus, LedgerType, LegStatus, UserRole
from app.infrastructure.repositories import BetRepository, EventRepository, UserRepository, WalletRepository


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _assert_not_self_excluded(user: User) -> None:
    if user.self_excluded_until and user.self_excluded_until > _now():
        raise ForbiddenException(f"You are self-excluded until {user.self_excluded_until.date()}")


# ------------------------------------------------------------------ auth
def register_user(db, email: str, password: str) -> User:
    users = UserRepository(db)
    if users.get_by_email(email):
        raise ConflictException("Email already registered")
    user = User(
        id=0, email=email.lower(), password_hash=hash_password(password),
        role=UserRole.USER, daily_deposit_limit_cents=settings.default_daily_deposit_limit_cents,
    )
    users.create(user)
    wallets = WalletRepository(db)
    wallet = wallets.create(Wallet(id=0, user_id=user.id, balance_cents=settings.welcome_bonus_cents))
    wallets.add_ledger_entry(
        LedgerEntry(id=0, wallet_id=wallet.id, amount_cents=settings.welcome_bonus_cents,
                    entry_type=LedgerType.WELCOME_BONUS, description="Welcome bonus")
    )
    db.commit()
    return user


def authenticate_user(db, email: str, password: str) -> User:
    user = UserRepository(db).get_by_email(email)
    if not user or not verify_password(password, user.password_hash):
        raise ForbiddenException("Invalid email or password")
    if not user.is_active:
        raise ForbiddenException("Account is deactivated")
    return user


# ------------------------------------------------------------------ wallet
def deposit(db, user: User, amount_cents: int) -> Wallet:
    if amount_cents <= 0:
        raise DomainValidationException("Deposit amount must be positive")
    _assert_not_self_excluded(user)
    wallets = WalletRepository(db)
    wallet = wallets.get_by_user_id(user.id, lock=True)
    if not wallet:
        raise NotFoundException("Wallet not found")
    today = _now().replace(hour=0, minute=0, second=0, microsecond=0)
    if wallets.sum_deposits_since(wallet.id, today) + amount_cents > user.daily_deposit_limit_cents:
        raise DomainValidationException("Daily deposit limit exceeded")
    wallet.balance_cents += amount_cents
    wallets.update_balance(wallet)
    wallets.add_ledger_entry(
        LedgerEntry(id=0, wallet_id=wallet.id, amount_cents=amount_cents,
                    entry_type=LedgerType.DEPOSIT, description="Deposit")
    )
    db.commit()
    return wallet


def withdraw(db, user: User, amount_cents: int) -> Wallet:
    if amount_cents <= 0:
        raise DomainValidationException("Withdrawal amount must be positive")
    wallets = WalletRepository(db)
    wallet = wallets.get_by_user_id(user.id, lock=True)
    if not wallet:
        raise NotFoundException("Wallet not found")
    if wallet.balance_cents < amount_cents:
        raise InsufficientFundsException("Insufficient funds")
    wallet.balance_cents -= amount_cents
    wallets.update_balance(wallet)
    wallets.add_ledger_entry(
        LedgerEntry(id=0, wallet_id=wallet.id, amount_cents=-amount_cents,
                    entry_type=LedgerType.WITHDRAWAL, description="Withdrawal")
    )
    db.commit()
    return wallet


# ------------------------------------------------------------------ betting
def place_bet(db, user: User, selection_ids: list[int], stake_cents: int, idempotency_key: str | None = None) -> Bet:
    fingerprint = hashlib.sha256(json.dumps({
        "selection_ids": selection_ids, "stake_cents": stake_cents,
    }, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    bets = BetRepository(db)
    if idempotency_key:
        existing = bets.get_by_user_idempotency_key(user.id, idempotency_key)
        if existing:
            if existing.request_fingerprint != fingerprint:
                raise ConflictException("Idempotency key was already used for a different bet")
            return existing
    if stake_cents <= 0:
        raise DomainValidationException("Stake must be positive")
    if not selection_ids:
        raise DomainValidationException("Select at least one outcome")
    if len(set(selection_ids)) != len(selection_ids):
        raise DomainValidationException("Duplicate selections")
    _assert_not_self_excluded(user)

    events = EventRepository(db)
    legs_data = []
    odds_list = []
    for sid in selection_ids:
        ctx = events.get_selection_context(sid)
        if not ctx:
            raise DomainValidationException(f"Selection {sid} not found")
        sel, market, event = ctx
        if not sel.is_active or not market.is_active:
            raise DomainValidationException(f"Selection {sid} is not available")
        if event.status in (EventStatus.FINISHED, EventStatus.CANCELLED):
            raise DomainValidationException(
                f"{event.home_team} vs {event.away_team} is no longer bettable"
            )
        legs_data.append((sel, market, event))
        odds_list.append(sel.odds)

    bet_type = BetType.SINGLE if len(selection_ids) == 1 else BetType.ACCUMULATOR
    potential = services.calculate_payout_cents(stake_cents, odds_list)

    # Lock the wallet row, check funds, debit, persist bet + odds snapshots,
    # append the ledger entry — all in ONE transaction.
    wallets = WalletRepository(db)
    wallet = wallets.get_by_user_id(user.id, lock=True)
    if not wallet:
        raise NotFoundException("Wallet not found")
    if wallet.balance_cents < stake_cents:
        raise InsufficientFundsException("Insufficient funds")
    wallet.balance_cents -= stake_cents
    wallets.update_balance(wallet)

    bet = Bet(id=0, user_id=user.id, bet_type=bet_type, stake_cents=stake_cents,
              potential_payout_cents=potential, status=BetStatus.OPEN,
              idempotency_key=idempotency_key, request_fingerprint=fingerprint)
    legs = [
        BetLeg(
            id=0, bet_id=0, selection_id=sel.id, event_id=ev.id, market_id=mk.id,
            odds_snapshot=sel.odds, selection_name=sel.name, market_name=mk.name,
            home_team=ev.home_team, away_team=ev.away_team, status=LegStatus.OPEN,
        )
        for sel, mk, ev in legs_data
    ]
    bets.create(bet, legs)
    wallets.add_ledger_entry(
        LedgerEntry(id=0, wallet_id=wallet.id, amount_cents=-stake_cents,
                    entry_type=LedgerType.BET_STAKE, reference_id=bet.id,
                    description=f"Stake for bet #{bet.id}")
    )
    db.commit()
    return bet


def cash_out_bet(db, user: User, bet_id: int) -> Bet:
    bets = BetRepository(db)
    bet = bets.get_by_id(bet_id)
    if not bet:
        raise NotFoundException("Bet not found")
    if bet.user_id != user.id:
        raise ForbiddenException("This bet does not belong to you")
    if bet.status != BetStatus.OPEN:
        raise DomainValidationException("Bet is not open")
    legs = bets.get_legs(bet_id)
    amount = services.calculate_cashout_cents(bet, legs)
    if amount <= 0:
        raise DomainValidationException("Cash out is not available for this bet")

    wallets = WalletRepository(db)
    wallet = wallets.get_by_user_id(user.id, lock=True)
    wallet.balance_cents += amount
    wallets.update_balance(wallet)
    bet.status = BetStatus.CASHED_OUT
    bet.cashout_amount_cents = amount
    bet.settled_at = _now()
    bets.update_bet(bet)
    wallets.add_ledger_entry(
        LedgerEntry(id=0, wallet_id=wallet.id, amount_cents=amount,
                    entry_type=LedgerType.CASHOUT, reference_id=bet.id,
                    description=f"Cash out bet #{bet.id}")
    )
    db.commit()
    return bet


# ------------------------------------------------------------------ admin
def create_event(db, sport: str, league: str, home_team: str, away_team: str,
                 start_time: datetime, markets_payload) -> SportEvent:
    markets = []
    for mp in markets_payload:
        sels = []
        for sp in mp.selections:
            if sp.odds <= 1.0:
                raise DomainValidationException("Odds must be greater than 1.0")
            sels.append(Selection(id=0, market_id=0, name=sp.name, odds=sp.odds))
        markets.append(Market(id=0, event_id=0, name=mp.name, selections=sels))
    event = SportEvent(
        id=0, sport=sport, league=league, home_team=home_team, away_team=away_team,
        start_time=start_time, status=EventStatus.UPCOMING,
    )
    EventRepository(db).create_event(event, markets)
    db.commit()
    return event


def update_selection_odds(db, selection_id: int, odds: float) -> Selection:
    if odds <= 1.0:
        raise DomainValidationException("Odds must be greater than 1.0")
    sel = EventRepository(db).update_selection_odds(selection_id, odds)
    if not sel:
        raise NotFoundException("Selection not found")
    db.commit()
    return sel


def settle_event(db, event_id: int, home_score: int, away_score: int) -> SportEvent:
    events = EventRepository(db)
    event = events.get_by_id(event_id)
    if not event:
        raise NotFoundException("Event not found")
    if event.status == EventStatus.FINISHED:
        raise ConflictException("Event already settled")

    event.home_score = home_score
    event.away_score = away_score
    event.status = EventStatus.FINISHED
    events.update_event(event)

    bets_repo = BetRepository(db)
    wallets = WalletRepository(db)
    open_legs = bets_repo.get_open_legs_for_event(event_id)
    affected_bet_ids = {leg.bet_id for leg in open_legs}
    for leg in open_legs:
        leg.status = services.evaluate_selection(leg.market_name, leg.selection_name, event)
        bets_repo.update_leg(leg)

    for bet_id in affected_bet_ids:
        bet = bets_repo.get_by_id(bet_id)
        if bet.status != BetStatus.OPEN:
            continue
        new_status = services.settle_bet_status(bets_repo.get_legs(bet_id))
        if new_status == BetStatus.OPEN:
            continue  # accumulator with legs still pending on other events
        bet.status = new_status
        bet.settled_at = _now()
        bets_repo.update_bet(bet)
        wallet = wallets.get_by_user_id(bet.user_id, lock=True)
        if new_status == BetStatus.WON:
            wallet.balance_cents += bet.potential_payout_cents
            wallets.update_balance(wallet)
            wallets.add_ledger_entry(
                LedgerEntry(id=0, wallet_id=wallet.id, amount_cents=bet.potential_payout_cents,
                            entry_type=LedgerType.BET_PAYOUT, reference_id=bet.id,
                            description=f"Payout bet #{bet.id}")
            )
        elif new_status == BetStatus.VOID:
            wallet.balance_cents += bet.stake_cents
            wallets.update_balance(wallet)
            wallets.add_ledger_entry(
                LedgerEntry(id=0, wallet_id=wallet.id, amount_cents=bet.stake_cents,
                            entry_type=LedgerType.REFUND, reference_id=bet.id,
                            description=f"Refund void bet #{bet.id}")
            )
    db.commit()
    return event


# ------------------------------------------------------------------ responsible gambling
def set_deposit_limit(db, user: User, limit_cents: int) -> User:
    user.daily_deposit_limit_cents = limit_cents
    UserRepository(db).update(user)
    db.commit()
    return user


def self_exclude(db, user: User, days: int) -> User:
    user.self_excluded_until = _now() + timedelta(days=days)
    UserRepository(db).update(user)
    db.commit()
    return user
