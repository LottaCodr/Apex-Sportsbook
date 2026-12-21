"""SQLAlchemy ORM models. These are storage details; the domain never sees them."""
from sqlalchemy import Boolean, Column, DateTime, Enum as SQLEnum, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.domain.enums import BetStatus, BetType, EventStatus, LedgerType, LegStatus, UserRole
from app.infrastructure.database import Base


class UserModel(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(SQLEnum(UserRole), default=UserRole.USER, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    self_excluded_until = Column(DateTime(timezone=True), nullable=True)
    daily_deposit_limit_cents = Column(Integer, default=100_000, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    wallet = relationship("WalletModel", back_populates="user", uselist=False, cascade="all, delete-orphan")
    bets = relationship("BetModel", back_populates="user", cascade="all, delete-orphan")


class WalletModel(Base):
    __tablename__ = "wallets"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    balance_cents = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("UserModel", back_populates="wallet")
    ledger_entries = relationship("LedgerEntryModel", back_populates="wallet", cascade="all, delete-orphan")


class LedgerEntryModel(Base):
    __tablename__ = "ledger_entries"
    id = Column(Integer, primary_key=True)
    wallet_id = Column(Integer, ForeignKey("wallets.id"), nullable=False, index=True)
    amount_cents = Column(Integer, nullable=False)  # negative = debit
    entry_type = Column(SQLEnum(LedgerType), nullable=False)
    reference_id = Column(Integer, nullable=True)  # e.g. bet id
    description = Column(String(255), default="")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    wallet = relationship("WalletModel", back_populates="ledger_entries")


class EventModel(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True)
    sport = Column(String(64), nullable=False, index=True)
    league = Column(String(128), nullable=False)
    home_team = Column(String(128), nullable=False)
    away_team = Column(String(128), nullable=False)
    start_time = Column(DateTime(timezone=True), nullable=False)
    status = Column(SQLEnum(EventStatus), default=EventStatus.UPCOMING, nullable=False, index=True)
    home_score = Column(Integer, default=0, nullable=False)
    away_score = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    external_id = Column(String(128), nullable=True, unique=True, index=True)

    markets = relationship("MarketModel", back_populates="event", cascade="all, delete-orphan")


class PaymentModel(Base):
    __tablename__ = "payments"
    id = Column(String(36), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    amount_minor = Column(Integer, nullable=False)
    currency = Column(String(3), nullable=False)
    checkout_session_id = Column(String(255), nullable=True, unique=True)
    checkout_url = Column(String(2048), nullable=True)
    idempotency_key = Column(String(128), nullable=True)
    request_fingerprint = Column(String(64), nullable=True)
    status = Column(String(24), nullable=False, default="pending", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    paid_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (UniqueConstraint("user_id", "idempotency_key", name="uq_payments_user_idempotency"),)


class MarketModel(Base):
    __tablename__ = "markets"
    id = Column(Integer, primary_key=True)
    event_id = Column(Integer, ForeignKey("events.id"), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    event = relationship("EventModel", back_populates="markets")
    selections = relationship("SelectionModel", back_populates="market", cascade="all, delete-orphan")


class SelectionModel(Base):
    __tablename__ = "selections"
    id = Column(Integer, primary_key=True)
    market_id = Column(Integer, ForeignKey("markets.id"), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    odds = Column(Float, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    market = relationship("MarketModel", back_populates="selections")


class BetModel(Base):
    __tablename__ = "bets"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    bet_type = Column(SQLEnum(BetType), nullable=False)
    stake_cents = Column(Integer, nullable=False)
    potential_payout_cents = Column(Integer, nullable=False)
    status = Column(SQLEnum(BetStatus), default=BetStatus.OPEN, nullable=False, index=True)
    cashout_amount_cents = Column(Integer, nullable=True)
    placed_at = Column(DateTime(timezone=True), server_default=func.now())
    settled_at = Column(DateTime(timezone=True), nullable=True)
    idempotency_key = Column(String(128), nullable=True)
    request_fingerprint = Column(String(64), nullable=True)

    __table_args__ = (UniqueConstraint("user_id", "idempotency_key", name="uq_bets_user_idempotency"),)

    user = relationship("UserModel", back_populates="bets")
    legs = relationship("BetLegModel", back_populates="bet", cascade="all, delete-orphan")


class BetLegModel(Base):
    __tablename__ = "bet_legs"
    id = Column(Integer, primary_key=True)
    bet_id = Column(Integer, ForeignKey("bets.id"), nullable=False, index=True)
    selection_id = Column(Integer, ForeignKey("selections.id"), nullable=False)
    event_id = Column(Integer, ForeignKey("events.id"), nullable=False)
    market_id = Column(Integer, ForeignKey("markets.id"), nullable=False)
    odds_snapshot = Column(Float, nullable=False)
    selection_name = Column(String(128), nullable=False)
    market_name = Column(String(128), nullable=False)
    home_team = Column(String(128), nullable=False)
    away_team = Column(String(128), nullable=False)
    status = Column(SQLEnum(LegStatus), default=LegStatus.OPEN, nullable=False)

    bet = relationship("BetModel", back_populates="legs")
