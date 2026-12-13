"""Run from the project root: pytest"""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import auth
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

PASSWORDS = {u: p for u, _, _, p in auth.DEMO_USERS}


@pytest.fixture(autouse=True)
def fresh_db():
    auth.PBKDF2_ITERATIONS = 1000          # keep the tests fast
    auth._failed_logins.clear()

    models.Base.metadata.drop_all(bind=engine)
    models.Base.metadata.create_all(bind=engine)

    db = TestingSession()
    auth.ensure_demo_users(db)
    db.close()
    yield


def login(username, password=None):
    """A client that is signed in as the given demo user."""
    client = TestClient(app)
    response = client.post("/auth/login", json={
        "username": username,
        "password": password or PASSWORDS[username],
    })
    assert response.status_code == 200
    return client


VALID = {
    "title": "Team lunch",
    "category": "Food",
    "amount": 500,
    "expense_date": "2026-12-01",
    "description": "Lunch with the team",
}


def submit(client, **overrides):
    return client.post("/expenses/", json={**VALID, **overrides})


# ---------- Login ----------

def test_login_sets_a_cookie_and_returns_the_account():
    client = TestClient(app)
    r = client.post("/auth/login", json={"username": "asha", "password": PASSWORDS["asha"]})
    assert r.status_code == 200
    assert r.json()["full_name"] == "Asha Verma" and r.json()["role"] == "Employee"
    assert "password" not in r.text
    assert "httponly" in r.headers["set-cookie"].lower()
    assert client.get("/auth/me").json()["username"] == "asha"


def test_wrong_password_and_unknown_user_are_rejected_the_same_way():
    client = TestClient(app)
    wrong = client.post("/auth/login", json={"username": "asha", "password": "nope"})
    unknown = client.post("/auth/login", json={"username": "ghost", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_username_is_not_case_sensitive():
    assert login("ASHA", PASSWORDS["asha"]).get("/auth/me").status_code == 200


def test_too_many_failed_logins_lock_the_account():
    client = TestClient(app)
    for _ in range(auth.MAX_FAILED_LOGINS):
        client.post("/auth/login", json={"username": "asha", "password": "bad"})

    # even the right password is refused during the lock
    r = client.post("/auth/login", json={"username": "asha", "password": PASSWORDS["asha"]})
    assert r.status_code == 429


def test_passwords_are_stored_hashed():
    db = TestingSession()
    user = db.query(models.User).filter_by(username="asha").one()
    assert PASSWORDS["asha"] not in user.password_hash
    assert user.password_hash.startswith("pbkdf2_sha256$")
    db.close()


def test_logout_ends_the_session():
    client = login("asha")
    assert client.post("/auth/logout").status_code == 204
    assert client.get("/expenses/").status_code == 401


def test_expired_session_is_rejected():
    client = login("asha")

    db = TestingSession()
    for session in db.query(models.UserSession).all():
        session.expires_at = session.expires_at - timedelta(days=2)
    db.commit()
    db.close()

    assert client.get("/expenses/").status_code == 401


# ---------- Creating an account ----------

NEW = {"full_name": "Ishaan Rao", "username": "ishaan", "password": "Sunrise2026"}


def test_register_creates_an_employee_and_signs_in():
    client = TestClient(app)
    r = client.post("/auth/register", json=NEW)
    assert r.status_code == 201
    assert r.json()["role"] == "Employee" and r.json()["full_name"] == "Ishaan Rao"
    assert client.get("/auth/me").json()["username"] == "ishaan"

    # the new password works for a normal sign in too
    again = TestClient(app)
    assert again.post("/auth/login", json={"username": "ishaan", "password": "Sunrise2026"}).status_code == 200


def test_register_cannot_choose_the_manager_role():
    client = TestClient(app)
    r = client.post("/auth/register", json={**NEW, "role": "Manager"})
    assert r.status_code == 201
    assert r.json()["role"] == "Employee"

    eid = submit(client).json()["id"]
    assert client.patch(f"/expenses/{eid}/status", json={"status": "Approved"}).status_code == 403


def test_register_rejects_a_taken_username_in_any_case():
    client = TestClient(app)
    assert client.post("/auth/register", json={**NEW, "username": "ASHA"}).status_code == 409
    assert client.post("/auth/register", json=NEW).status_code == 201
    assert TestClient(app).post("/auth/register", json=NEW).status_code == 409


@pytest.mark.parametrize("bad", [
    {"password": "short1"},
    {"password": "onlyletters"},
    {"password": "12345678"},
    {"username": "ab"},
    {"username": "has space"},
    {"full_name": " "},
])
def test_register_rejects_weak_or_invalid_details(bad):
    assert TestClient(app).post("/auth/register", json={**NEW, **bad}).status_code == 422


def test_new_account_sees_only_its_own_expenses():
    asha, new = login("asha"), TestClient(app)
    new.post("/auth/register", json=NEW)
    submit(asha, title="Asha lunch")
    submit(new, title="Ishaan taxi")

    assert [e["title"] for e in new.get("/expenses/").json()] == ["Ishaan taxi"]
    assert new.get("/expenses/").json()[0]["employee_name"] == "Ishaan Rao"


# ---------- Not signed in ----------

def test_everything_needs_a_login():
    anon = TestClient(app)
    assert anon.get("/expenses/").status_code == 401
    assert anon.get("/expenses/1").status_code == 401
    assert anon.get("/summary").status_code == 401
    assert anon.get("/auth/me").status_code == 401
    assert anon.post("/expenses/", json=VALID).status_code == 401
    assert anon.patch("/expenses/1/status", json={"status": "Approved"}).status_code == 401


# ---------- Submitting ----------

def test_empty_state():
    manager = login("manager")
    assert manager.get("/expenses/").json() == []
    assert manager.get("/summary").json()["total_expenses"] == 0


def test_expense_is_saved_under_the_logged_in_employee():
    asha = login("asha")
    # a name sent in the body is ignored
    r = submit(asha, employee_name="Rohan Mehta")
    assert r.status_code == 200
    assert r.json()["employee_name"] == "Asha Verma"
    assert r.json()["status"] == "Pending"


@pytest.mark.parametrize("bad", [
    {"amount": 0},
    {"amount": -5},
    {"amount": 2_000_000},
    {"category": "Gambling"},
    {"title": "   "},
    {"description": "  "},
    {"expense_date": "not-a-date"},
])
def test_invalid_input_rejected(bad):
    asha = login("asha")
    assert submit(asha, **bad).status_code == 422
    assert asha.get("/expenses/").json() == []

def test_manager_cannot_submit_expenses():
    manager = login("manager")
    r = submit(manager)
    assert r.status_code == 403
    assert manager.get("/expenses/").json() == []
# ---------- Who can see what ----------

def test_employee_sees_only_own_expenses():
    asha, rohan, manager = login("asha"), login("rohan"), login("manager")
    submit(asha, title="Asha lunch")
    submit(rohan, title="Rohan flight")

    assert [e["title"] for e in asha.get("/expenses/").json()] == ["Asha lunch"]
    assert [e["title"] for e in rohan.get("/expenses/").json()] == ["Rohan flight"]
    assert len(manager.get("/expenses/").json()) == 2


def test_employee_cannot_open_someone_elses_expense():
    asha, rohan = login("asha"), login("rohan")
    other = submit(rohan).json()["id"]
    own = submit(asha).json()["id"]

    assert asha.get(f"/expenses/{other}").status_code == 404
    assert asha.get(f"/expenses/{own}").status_code == 200


def test_summary_is_scoped_to_the_employee():
    asha, rohan, manager = login("asha"), login("rohan"), login("manager")
    submit(asha, amount=100)
    submit(rohan, amount=900)

    mine = asha.get("/summary").json()
    assert mine["total_expenses"] == 1 and mine["total_amount"] == 100

    everyone = manager.get("/summary").json()
    assert everyone["total_expenses"] == 2 and everyone["total_amount"] == 1000


def test_get_missing_expense():
    assert login("manager").get("/expenses/999").status_code == 404


# ---------- Approvals ----------

def test_manager_can_approve():
    asha, manager = login("asha"), login("manager")
    eid = submit(asha).json()["id"]

    r = manager.patch(f"/expenses/{eid}/status", json={"status": "Approved"})
    assert r.status_code == 200 and r.json()["status"] == "Approved"
    assert manager.get("/summary").json()["approved"] == 1


def test_employee_cannot_approve_even_their_own():
    asha = login("asha")
    eid = submit(asha).json()["id"]

    r = asha.patch(f"/expenses/{eid}/status", json={"status": "Approved"})
    assert r.status_code == 403
    assert login("manager").get(f"/expenses/{eid}").json()["status"] == "Pending"


def test_role_headers_cannot_be_used_to_pretend_to_be_a_manager():
    asha = login("asha")
    eid = submit(asha).json()["id"]

    r = asha.patch(
        f"/expenses/{eid}/status",
        json={"status": "Approved"},
        headers={"X-Role": "Manager", "X-User": "Neha Kapoor"},
    )
    assert r.status_code == 403


def test_cannot_review_twice():
    asha, manager = login("asha"), login("manager")
    eid = submit(asha).json()["id"]
    manager.patch(f"/expenses/{eid}/status", json={"status": "Rejected"})

    r = manager.patch(f"/expenses/{eid}/status", json={"status": "Approved"})
    assert r.status_code == 400


def test_invalid_status_rejected():
    asha, manager = login("asha"), login("manager")
    eid = submit(asha).json()["id"]

    r = manager.patch(f"/expenses/{eid}/status", json={"status": "Pending"})
    assert r.status_code == 422