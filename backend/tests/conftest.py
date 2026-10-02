import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND / ".env")
# Tests run against their own database (it is truncated before every test).
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/ecommerce_test"
)
os.environ["JWT_SECRET"] = os.getenv("JWT_SECRET") or "test-secret"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.database import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.security import create_token  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
def clean_tables():
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE assets, skus, variants, products, categories RESTART IDENTITY CASCADE"))


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


@pytest.fixture()
def admin():
    return {"Authorization": f"Bearer {create_token(1, 'admin')}"}


@pytest.fixture()
def customer():
    return {"Authorization": f"Bearer {create_token(2, 'customer')}"}
