from sqlalchemy import Column, Integer, String, Float, Date, DateTime, ForeignKey
from datetime import datetime, timezone

from database import Base


class User(Base):

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)

    username = Column(String(50), unique=True, index=True, nullable=False)

    full_name = Column(String(100), nullable=False)

    # "Employee" or "Manager"
    role = Column(String(20), nullable=False, default="Employee")

    # Never the password itself: "pbkdf2_sha256$iterations$salt$hash"
    password_hash = Column(String(255), nullable=False)


class UserSession(Base):

    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True)

    # Only a hash of the session token is stored
    token_hash = Column(String(64), unique=True, index=True, nullable=False)

    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    # Naive UTC datetime
    expires_at = Column(DateTime, nullable=False)


class Expense(Base):

    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True, index=True)

    # The account that submitted the expense
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)

    employee_name = Column(String(100), nullable=False)

    title = Column(String(150), nullable=False)

    category = Column(String(50), nullable=False)

    amount = Column(Float, nullable=False)

    expense_date = Column(Date, nullable=False)

    description = Column(String(500), nullable=False)

    status = Column(String(20), default="Pending", nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )