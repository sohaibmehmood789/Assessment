import os
import tempfile

# Isolated SQLite DB per test session, never the real Supabase URL.
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["AUTO_SEED"] = "true"
os.environ["JWT_SECRET"] = "test-secret"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.seed import DEMO_PASSWORD  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def login(client, email: str) -> dict:
    r = client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin_h(client):
    return login(client, "admin@demo.com")


@pytest.fixture(scope="session")
def customer_h(client):
    return login(client, "customer@demo.com")


@pytest.fixture(scope="session")
def vendor1_h(client):
    return login(client, "freshmart@demo.com")


@pytest.fixture(scope="session")
def vendor2_h(client):
    return login(client, "dailyneeds@demo.com")
