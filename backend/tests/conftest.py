"""Test setup: a fresh in-memory SQLite database for every test."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.database import Base, get_db
from app.main import app


def future(hours: float = 5) -> str:
    """ISO datetime (with offset) in the future."""
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, autocommit=False)
    engine.dispose()


@pytest.fixture()
def db_session(session_factory):
    """Direct DB access for tests (e.g. to move a deadline into the past)."""
    session = session_factory()
    yield session
    session.close()


@pytest.fixture()
def client(session_factory):
    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)  # no 'with' -> startup (real DB) is not run
    app.dependency_overrides.clear()


@pytest.fixture()
def make_user(client):
    counter = {"n": 0}

    def _make(role: str, **extra):
        counter["n"] += 1
        data = {
            "name": f"Test {role} {counter['n']}",
            "email": f"{role}{counter['n']}@test.example",
            "role": role,
            "organization_name": f"Org {role} {counter['n']}",
        }
        data.update(extra)
        r = client.post("/users", json=data)
        assert r.status_code == 201, r.text
        return r.json()

    return _make


@pytest.fixture()
def make_ngo(client, make_user):
    def _make(categories=("cooked_meal",), capacity=50, **profile_extra):
        user = make_user("ngo")
        payload = {"user_id": user["id"], "accepted_categories": list(categories), "capacity": capacity}
        payload.update(profile_extra)
        r = client.post("/ngo-profiles", json=payload)
        assert r.status_code == 201, r.text
        return user

    return _make


@pytest.fixture()
def restaurant(make_user):
    return make_user("restaurant")


@pytest.fixture()
def donation_payload(restaurant):
    def _payload(**over):
        data = {
            "restaurant_id": restaurant["id"],
            "food_name": "Biryani",
            "food_category": "cooked_meal",
            "quantity": 30,
            "unit": "boxes",
            "storage_condition": "Hot, insulated boxes",
            "location": "Test Restaurant, Test Street",
            "pickup_deadline": future(5),
        }
        data.update(over)
        return data

    return _payload


@pytest.fixture()
def donation(client, donation_payload):
    r = client.post("/donations", json=donation_payload())
    assert r.status_code == 201, r.text
    return r.json()
