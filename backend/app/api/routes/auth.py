from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api import schemas
from app.application import use_cases
from app.core.dependencies import get_current_user
from app.core.security import create_access_token
from app.infrastructure.database import get_db

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=schemas.UserResponse, status_code=201)
def register(payload: schemas.RegisterRequest, db: Session = Depends(get_db)):
    user = use_cases.register_user(db, payload.email, payload.password)
    return schemas.user_response(user)


@router.post("/login", response_model=schemas.TokenResponse)
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = use_cases.authenticate_user(db, payload.email, payload.password)
    token = create_access_token(str(user.id), user.role.value)
    return schemas.TokenResponse(access_token=token)


@router.get("/me", response_model=schemas.UserResponse)
def me(user=Depends(get_current_user)):
    return schemas.user_response(user)


@router.post("/deposit-limit", response_model=schemas.UserResponse)
def set_deposit_limit(
    payload: schemas.SetDepositLimitRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return schemas.user_response(use_cases.set_deposit_limit(db, user, payload.daily_deposit_limit_cents))


@router.post("/self-exclude", response_model=schemas.UserResponse)
def self_exclude(
    payload: schemas.SelfExcludeRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return schemas.user_response(use_cases.self_exclude(db, user, payload.days))
