from pydantic import BaseModel, Field, ConfigDict, field_validator
from datetime import date, datetime
from typing import Literal


# Allowed expense categories
CategoryType = Literal[
    "Travel",
    "Food",
    "Accommodation",
    "Equipment",
    "Other"
]


# Data received when submitting an expense
class ExpenseCreate(BaseModel):

    employee_name: str = Field(min_length=2, max_length=100)

    title: str = Field(min_length=2, max_length=150)

    category: CategoryType

    amount: float = Field(gt=0, le=1000000)

    expense_date: date

    description: str = Field(min_length=3, max_length=500)

    @field_validator(
        "employee_name", "title", "description"
    )
    @classmethod
    def remove_extra_spaces(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("This field cannot be empty")

        return value


# Data returned by the API
class ExpenseResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_name: str
    title: str
    category: str
    amount: float
    expense_date: date
    description: str
    status: Literal["Pending", "Approved", "Rejected"]
    created_at: datetime

# Data received when approving or rejecting an expense
class StatusUpdate(BaseModel):

    status: Literal["Approved", "Rejected"]
