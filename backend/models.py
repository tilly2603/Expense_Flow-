from sqlalchemy import Column, Integer, String, Float, Date, DateTime
from datetime import datetime, timezone

from database import Base


class Expense(Base):

    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True, index=True)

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
