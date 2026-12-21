"""Application configuration. Everything environment-specific lives here.

Swap the database by setting DATABASE_URL, e.g.:
    DATABASE_URL=postgresql+psycopg://user:pass@host:5432/sportsbook
"""
from pydantic import ConfigDict
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Apex Sportsbook"
    database_url: str = "sqlite:///./sportsbook.db"
    secret_key: str = "change-me-in-production-use-a-long-random-string"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24
    currency_code: str = "NGN"
    currency_minor_unit: int = 2
    app_base_url: str = "http://localhost:8000"
    stripe_mode: str = "test"
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    demo_wallet_operations_enabled: bool = False
    sportradar_api_key: str = ""
    sportradar_api_base_url: str = "https://api.sportradar.com/soccer/trial/v4/en"
    welcome_bonus_cents: int = 10_000  # NGN 100 welcome credit on registration (kobo)
    default_daily_deposit_limit_cents: int = 100_000  # NGN 1,000 / day (kobo)
    live_simulation_enabled: bool = True

    model_config = ConfigDict(env_file=".env")


settings = Settings()
