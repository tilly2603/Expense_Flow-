"""Run from the project root: pytest"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models
from database import get_db
from main import app

# Isolated in-memory database so tests never touch expenses.db
engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def fresh_db():
    models.Base.metadata.drop_all(bind=engine)
    models.Base.metadata.create_all(bind=engine)
    yield


client = TestClient(app)
MANAGER = {"X-Role": "Manager"}

VALID = {
    "employee_name": "Asha Verma",
    "title": "Team lunch",
    "category": "Food",
    "amount": 500,
    "expense_date": "2026-12-01",
    "description": "Lunch with the team",
}


def create(**overrides):
    return client.post("/expenses/", json={**VALID, **overrides})


def test_empty_state():
    assert client.get("/expenses/").json() == []
    assert client.get("/summary").json()["total_expenses"] == 0


def test_create_and_persist():
    r = create()
    assert r.status_code == 200
    assert r.json()["status"] == "Pending"
    listed = client.get("/expenses/").json()
    assert len(listed) == 1 and listed[0]["title"] == "Team lunch"


@pytest.mark.parametrize("bad", [
    {"amount": 0},
    {"amount": -5},
    {"amount": 2_000_000},
    {"category": "Gambling"},
    {"employee_name": "A"},
    {"title": "   "},
    {"description": "  "},
    {"expense_date": "not-a-date"},
])
def test_invalid_input_rejected(bad):
    assert create(**bad).status_code == 422
    assert client.get("/expenses/").json() == []


def test_get_missing_expense():
    assert client.get("/expenses/999").status_code == 404


def test_manager_can_approve():
    eid = create().json()["id"]
    r = client.patch(f"/expenses/{eid}/status", json={"status": "Approved"}, headers=MANAGER)
    assert r.status_code == 200 and r.json()["status"] == "Approved"
    assert client.get("/summary").json()["approved"] == 1


def test_employee_cannot_approve():
    eid = create().json()["id"]
    r = client.patch(f"/expenses/{eid}/status", json={"status": "Approved"})
    assert r.status_code == 403
    assert client.get(f"/expenses/{eid}").json()["status"] == "Pending"


def test_cannot_review_twice():
    eid = create().json()["id"]
    client.patch(f"/expenses/{eid}/status", json={"status": "Rejected"}, headers=MANAGER)
    r = client.patch(f"/expenses/{eid}/status", json={"status": "Approved"}, headers=MANAGER)
    assert r.status_code == 400


def test_invalid_status_rejected():
    eid = create().json()["id"]
    r = client.patch(f"/expenses/{eid}/status", json={"status": "Pending"}, headers=MANAGER)
    assert r.status_code == 422
