"""Login, sessions and access checks (standard library only)."""
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models
import schemas
from database import get_db

COOKIE_NAME = "expenseflow_session"
SESSION_HOURS = 8
PBKDF2_ITERATIONS = 200_000

# Too many wrong passwords for one username locks it for a short time
MAX_FAILED_LOGINS = 5
LOCK_SECONDS = 60
_failed_logins = {}

# Fictional demo accounts. The passwords exist only in this file; the
# database stores hashes. Replace or remove them for any real use.
DEMO_USERS = [
    ("manager", "Neha Kapoor", "Manager", "Manager@2026"),
    ("asha", "Asha Verma", "Employee", "Asha@2026"),
    ("rohan", "Rohan Mehta", "Employee", "Rohan@2026"),
    ("priya", "Priya Nair", "Employee", "Priya@2026"),
    ("kabir", "Kabir Singh", "Employee", "Kabir@2026"),
    ("meera", "Meera Iyer", "Employee", "Meera@2026"),
]


# ---------- Passwords ----------

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, expected = stored.split("$")
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt), int(iterations)
        )
    except (ValueError, TypeError):
        return False

    return hmac.compare_digest(digest.hex(), expected)


# Checked when the username does not exist, so a wrong username and a
# wrong password take the same time to answer
_DUMMY_HASH = hash_password("not-a-real-password")


# ---------- Sessions ----------

def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def get_current_user(
    session_token: Optional[str] = Cookie(default=None, alias=COOKIE_NAME),
    db: Session = Depends(get_db)
) -> models.User:

    if not session_token:
        raise HTTPException(status_code=401, detail="Please sign in")

    session = db.query(models.UserSession).filter(
        models.UserSession.token_hash == _token_hash(session_token)
    ).first()

    if session is None or session.expires_at < _now():
        raise HTTPException(status_code=401, detail="Your session has expired")

    user = db.query(models.User).filter(
        models.User.id == session.user_id
    ).first()

    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in")

    return user


def require_manager(user: models.User = Depends(get_current_user)):
    if user.role != "Manager":
        raise HTTPException(
            status_code=403,
            detail="Only managers can approve or reject expenses"
        )
    return user
def require_employee(user: models.User = Depends(get_current_user)):
    if user.role == "Manager":
        raise HTTPException(
            status_code=403,
            detail="Managers review expenses; they cannot submit them"
        )
    return user

# ---------- Routes ----------

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=schemas.UserResponse)
def login(
    payload: schemas.LoginRequest,
    response: Response,
    db: Session = Depends(get_db)
):
    username = payload.username.strip().lower()

    failures, locked_until = _failed_logins.get(username, (0, 0))
    if locked_until > time.time():
        raise HTTPException(
            status_code=429,
            detail="Too many failed attempts. Try again in a minute."
        )

    user = db.query(models.User).filter(
        func.lower(models.User.username) == username
    ).first()

    password_ok = verify_password(
        payload.password, user.password_hash if user else _DUMMY_HASH
    )

    if user is None or not password_ok:
        failures += 1
        locked = time.time() + LOCK_SECONDS if failures >= MAX_FAILED_LOGINS else 0
        _failed_logins[username] = (0 if locked else failures, locked)
        raise HTTPException(
            status_code=401,
            detail="Incorrect username or password"
        )

    _failed_logins.pop(username, None)

    # Remove sessions that have run out
    db.query(models.UserSession).filter(
        models.UserSession.expires_at < _now()
    ).delete()

    _start_session(db, user, response)

    return user


# Create a session row and set the cookie that identifies it
def _start_session(db: Session, user: models.User, response: Response):
    token = secrets.token_urlsafe(32)

    db.add(models.UserSession(
        token_hash=_token_hash(token),
        user_id=user.id,
        expires_at=_now() + timedelta(hours=SESSION_HOURS)
    ))
    db.commit()

    # HttpOnly: page scripts cannot read it. SameSite=Lax: other sites
    # cannot make the browser send it with a form post or fetch.
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_HOURS * 3600,
        httponly=True,
        samesite="lax",
        path="/"
    )


# Anyone can create an Employee account. Managers are never created here.
@router.post("/register", response_model=schemas.UserResponse, status_code=201)
def register(
    payload: schemas.RegisterRequest,
    response: Response,
    db: Session = Depends(get_db)
):
    username = payload.username.lower()

    taken = db.query(models.User).filter(
        func.lower(models.User.username) == username
    ).first()

    if taken is not None:
        raise HTTPException(status_code=409, detail="That username is already taken")

    user = models.User(
        username=username,
        full_name=payload.full_name,
        role="Employee",
        password_hash=hash_password(payload.password)
    )

    db.add(user)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="That username is already taken")

    db.refresh(user)
    _start_session(db, user, response)

    return user


@router.get("/me", response_model=schemas.UserResponse)
def me(user: models.User = Depends(get_current_user)):
    return user


@router.post("/logout", status_code=204)
def logout(
    session_token: Optional[str] = Cookie(default=None, alias=COOKIE_NAME),
    db: Session = Depends(get_db)
):
    if session_token:
        db.query(models.UserSession).filter(
            models.UserSession.token_hash == _token_hash(session_token)
        ).delete()
        db.commit()

    response = Response(status_code=204)
    response.delete_cookie(COOKIE_NAME, path="/")
    return response


# ---------- Setup helpers ----------

def ensure_demo_users(db: Session):
    for username, full_name, role, password in DEMO_USERS:
        exists = db.query(models.User).filter(
            models.User.username == username
        ).first()

        if exists is None:
            db.add(models.User(
                username=username,
                full_name=full_name,
                role=role,
                password_hash=hash_password(password)
            ))

    db.commit()


# Older records have a name but no owner: link them to the matching account
def link_existing_expenses(db: Session):
    orphans = db.query(models.Expense).filter(
        models.Expense.owner_id.is_(None)
    ).all()

    for expense in orphans:
        owner = db.query(models.User).filter(
            func.lower(models.User.full_name) == expense.employee_name.lower()
        ).first()

        if owner is not None:
            expense.owner_id = owner.id

    db.commit()