import os

os.environ["DATABASE_URL"] = "sqlite:///./test_sportsbook.db"
os.environ["LIVE_SIMULATION_ENABLED"] = "false"
os.environ["DEMO_WALLET_OPERATIONS_ENABLED"] = "true"

import pytest
from fastapi.testclient import TestClient

from app.infrastructure.database import Base, engine
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def setup_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
