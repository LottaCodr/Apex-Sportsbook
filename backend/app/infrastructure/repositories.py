"""Repository adapters: translate between ORM rows and domain entities.

Every money-moving use case locks the wallet row (SELECT ... FOR UPDATE on
Postgres) so concurrent requests cannot double-spend. SQLite ignores the
lock clause, which is safe for single-process development.
"""
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.domain.entities import Bet, BetLeg, LedgerEntry, Market, Selection, SportEvent, User, Wallet
from app.domain.enums import BetStatus, LedgerType, LegStatus
from app.infrastructure.models import (
    BetLegModel,
    BetModel,
    EventModel,
    LedgerEntryModel,
    MarketModel,
    SelectionModel,
    UserModel,
    WalletModel,
)


def _is_sqlite(db: Session) -> bool:
    return db.bind is not None and db.bind.dialect.name == "sqlite"


# ---------------------------------------------------------------- users
class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, user_id: int) -> Optional[User]:
        m = self.db.query(UserModel).filter(UserModel.id == user_id).first()
        return self._to_entity(m) if m else None

    def get_by_email(self, email: str) -> Optional[User]:
        m = self.db.query(UserModel).filter(UserModel.email == email.lower()).first()
        return self._to_entity(m) if m else None

    def create(self, user: User) -> User:
        m = UserModel(
            email=user.email.lower(),
            password_hash=user.password_hash,
            role=user.role,
            daily_deposit_limit_cents=user.daily_deposit_limit_cents,
        )
        self.db.add(m)
        self.db.flush()
        user.id = m.id
        return user

    def update(self, user: User) -> User:
        m = self.db.query(UserModel).filter(UserModel.id == user.id).first()
        m.is_active = user.is_active
        m.self_excluded_until = user.self_excluded_until
        m.daily_deposit_limit_cents = user.daily_deposit_limit_cents
        self.db.flush()
        return user

    @staticmethod
    def _to_entity(m: UserModel) -> User:
        return User(
            id=m.id, email=m.email, password_hash=m.password_hash, role=m.role,
            is_active=m.is_active, self_excluded_until=m.self_excluded_until,
            daily_deposit_limit_cents=m.daily_deposit_limit_cents, created_at=m.created_at,
        )


# ---------------------------------------------------------------- wallet
class WalletRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_user_id(self, user_id: int, lock: bool = False) -> Optional[Wallet]:
        q = self.db.query(WalletModel).filter(WalletModel.user_id == user_id)
        if lock and not _is_sqlite(self.db):
            q = q.with_for_update()
        m = q.first()
        return Wallet(id=m.id, user_id=m.user_id, balance_cents=m.balance_cents) if m else None

    def create(self, wallet: Wallet) -> Wallet:
        m = WalletModel(user_id=wallet.user_id, balance_cents=wallet.balance_cents)
        self.db.add(m)
        self.db.flush()
        wallet.id = m.id
        return wallet

    def update_balance(self, wallet: Wallet) -> None:
        m = self.db.query(WalletModel).filter(WalletModel.id == wallet.id).first()
        m.balance_cents = wallet.balance_cents
        self.db.flush()

    def add_ledger_entry(self, entry: LedgerEntry) -> LedgerEntry:
        m = LedgerEntryModel(
            wallet_id=entry.wallet_id, amount_cents=entry.amount_cents,
            entry_type=entry.entry_type, reference_id=entry.reference_id,
            description=entry.description,
        )
        self.db.add(m)
        self.db.flush()
        entry.id = m.id
        return entry

    def get_ledger_entries(self, wallet_id: int, limit: int = 100) -> list[LedgerEntry]:
        rows = (
            self.db.query(LedgerEntryModel)
            .filter(LedgerEntryModel.wallet_id == wallet_id)
            .order_by(LedgerEntryModel.id.desc())
            .limit(limit)
            .all()
        )
        return [
            LedgerEntry(id=r.id, wallet_id=r.wallet_id, amount_cents=r.amount_cents,
                        entry_type=r.entry_type, reference_id=r.reference_id,
                        description=r.description, created_at=r.created_at)
            for r in rows
        ]

    def sum_ledger(self, wallet_id: int) -> int:
        total = (
            self.db.query(func.coalesce(func.sum(LedgerEntryModel.amount_cents), 0))
            .filter(LedgerEntryModel.wallet_id == wallet_id)
            .scalar()
        )
        return int(total)

    def sum_deposits_since(self, wallet_id: int, since) -> int:
        total = (
            self.db.query(func.coalesce(func.sum(LedgerEntryModel.amount_cents), 0))
            .filter(
                LedgerEntryModel.wallet_id == wallet_id,
                LedgerEntryModel.entry_type == LedgerType.DEPOSIT,
                LedgerEntryModel.created_at >= since,
            )
            .scalar()
        )
        return int(total)


# ---------------------------------------------------------------- events
class EventRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_events(self, sport: Optional[str] = None, status: Optional[str] = None) -> list[SportEvent]:
        q = self.db.query(EventModel)
        if sport:
            q = q.filter(EventModel.sport == sport)
        if status:
            q = q.filter(EventModel.status == status)
        return [self._to_entity(r) for r in q.order_by(EventModel.start_time).all()]

    def get_by_id(self, event_id: int) -> Optional[SportEvent]:
        m = self.db.query(EventModel).filter(EventModel.id == event_id).first()
        return self._to_entity(m) if m else None

    def get_markets(self, event_id: int) -> list[Market]:
        rows = self.db.query(MarketModel).filter(MarketModel.event_id == event_id).all()
        result = []
        for r in rows:
            sels = [
                Selection(id=s.id, market_id=s.market_id, name=s.name, odds=s.odds, is_active=s.is_active)
                for s in r.selections
            ]
            result.append(Market(id=r.id, event_id=r.event_id, name=r.name, is_active=r.is_active, selections=sels))
        return result

    def get_selection_context(self, selection_id: int):
        """Return (selection, market, event) for bet placement validation."""
        m = self.db.query(SelectionModel).filter(SelectionModel.id == selection_id).first()
        if not m:
            return None
        market = m.market
        event = market.event
        sel = Selection(id=m.id, market_id=m.market_id, name=m.name, odds=m.odds, is_active=m.is_active)
        mk = Market(id=market.id, event_id=market.event_id, name=market.name, is_active=market.is_active)
        return sel, mk, self._to_entity(event)

    def create_event(self, event: SportEvent, markets: list[Market]) -> SportEvent:
        m = EventModel(
            sport=event.sport, league=event.league, home_team=event.home_team,
            away_team=event.away_team, start_time=event.start_time, status=event.status,
        )
        for mk in markets:
            mm = MarketModel(name=mk.name)
            for s in mk.selections:
                mm.selections.append(SelectionModel(name=s.name, odds=s.odds))
            m.markets.append(mm)
        self.db.add(m)
        self.db.flush()
        event.id = m.id
        return event

    def update_event(self, event: SportEvent) -> None:
        m = self.db.query(EventModel).filter(EventModel.id == event.id).first()
        m.status = event.status
        m.home_score = event.home_score
        m.away_score = event.away_score
        self.db.flush()

    def update_selection_odds(self, selection_id: int, odds: float) -> Optional[Selection]:
        m = self.db.query(SelectionModel).filter(SelectionModel.id == selection_id).first()
        if not m:
            return None
        m.odds = odds
        self.db.flush()
        return Selection(id=m.id, market_id=m.market_id, name=m.name, odds=m.odds, is_active=m.is_active)

    @staticmethod
    def _to_entity(m: EventModel) -> SportEvent:
        return SportEvent(
            id=m.id, sport=m.sport, league=m.league, home_team=m.home_team,
            away_team=m.away_team, start_time=m.start_time, status=m.status,
            home_score=m.home_score, away_score=m.away_score,
        )


# ---------------------------------------------------------------- bets
class BetRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_user_idempotency_key(self, user_id: int, key: str) -> Optional[Bet]:
        m = self.db.query(BetModel).filter(
            BetModel.user_id == user_id, BetModel.idempotency_key == key
        ).first()
        return self._to_entity(m) if m else None

    def create(self, bet: Bet, legs: list[BetLeg]) -> Bet:
        m = BetModel(
            user_id=bet.user_id, bet_type=bet.bet_type, stake_cents=bet.stake_cents,
            potential_payout_cents=bet.potential_payout_cents, status=bet.status,
            idempotency_key=bet.idempotency_key,
            request_fingerprint=bet.request_fingerprint,
        )
        for leg in legs:
            m.legs.append(
                BetLegModel(
                    selection_id=leg.selection_id, event_id=leg.event_id, market_id=leg.market_id,
                    odds_snapshot=leg.odds_snapshot, selection_name=leg.selection_name,
                    market_name=leg.market_name, home_team=leg.home_team,
                    away_team=leg.away_team, status=leg.status,
                )
            )
        self.db.add(m)
        self.db.flush()
        bet.id = m.id
        for leg, lm in zip(legs, m.legs):
            leg.id = lm.id
            leg.bet_id = m.id
        return bet

    def get_by_id(self, bet_id: int) -> Optional[Bet]:
        m = self.db.query(BetModel).filter(BetModel.id == bet_id).first()
        return self._to_entity(m) if m else None

    def list_by_user(self, user_id: int) -> list[Bet]:
        rows = self.db.query(BetModel).filter(BetModel.user_id == user_id).order_by(BetModel.id.desc()).all()
        return [self._to_entity(r) for r in rows]

    def get_legs(self, bet_id: int) -> list[BetLeg]:
        rows = self.db.query(BetLegModel).filter(BetLegModel.bet_id == bet_id).all()
        return [self._leg_to_entity(r) for r in rows]

    def get_open_legs_for_event(self, event_id: int) -> list[BetLeg]:
        rows = (
            self.db.query(BetLegModel)
            .filter(BetLegModel.event_id == event_id, BetLegModel.status == LegStatus.OPEN)
            .all()
        )
        return [self._leg_to_entity(r) for r in rows]

    def update_bet(self, bet: Bet) -> None:
        m = self.db.query(BetModel).filter(BetModel.id == bet.id).first()
        m.status = bet.status
        m.cashout_amount_cents = bet.cashout_amount_cents
        m.settled_at = bet.settled_at
        self.db.flush()

    def update_leg(self, leg: BetLeg) -> None:
        m = self.db.query(BetLegModel).filter(BetLegModel.id == leg.id).first()
        m.status = leg.status
        self.db.flush()

    def stats(self) -> dict:
        total_staked = self.db.query(func.coalesce(func.sum(BetModel.stake_cents), 0)).scalar()
        paid_out = (
            self.db.query(func.coalesce(func.sum(BetModel.potential_payout_cents), 0))
            .filter(BetModel.status == BetStatus.WON)
            .scalar()
        )
        open_liability = (
            self.db.query(func.coalesce(func.sum(BetModel.potential_payout_cents - BetModel.stake_cents), 0))
            .filter(BetModel.status == BetStatus.OPEN)
            .scalar()
        )
        return {
            "total_bets": self.db.query(func.count(BetModel.id)).scalar(),
            "total_staked_cents": int(total_staked),
            "total_paid_out_cents": int(paid_out),
            "open_liability_cents": int(open_liability),
            "ggr_cents": int(total_staked) - int(paid_out),
        }

    @staticmethod
    def _to_entity(m: BetModel) -> Bet:
        return Bet(
            id=m.id, user_id=m.user_id, bet_type=m.bet_type, stake_cents=m.stake_cents,
            potential_payout_cents=m.potential_payout_cents, status=m.status,
            cashout_amount_cents=m.cashout_amount_cents, placed_at=m.placed_at, settled_at=m.settled_at,
            idempotency_key=m.idempotency_key, request_fingerprint=m.request_fingerprint,
        )

    @staticmethod
    def _leg_to_entity(m: BetLegModel) -> BetLeg:
        return BetLeg(
            id=m.id, bet_id=m.bet_id, selection_id=m.selection_id, event_id=m.event_id,
            market_id=m.market_id, odds_snapshot=m.odds_snapshot, selection_name=m.selection_name,
            market_name=m.market_name, home_team=m.home_team, away_team=m.away_team, status=m.status,
        )
