from fastapi import APIRouter

from app.api.routes import admin, auth, bets, events, live, payments, wallet

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(events.router)
api_router.include_router(bets.router)
api_router.include_router(wallet.router)
api_router.include_router(admin.router)
api_router.include_router(live.router)
api_router.include_router(payments.router)
