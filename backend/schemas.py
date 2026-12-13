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


# Data received when submitting an expense.
# The employee is never sent by the client: it comes from the login.
class ExpenseCreate(BaseModel):

    title: str = Field(min_length=2, max_length=150)

    category: CategoryType

    amount: float = Field(gt=0, le=1000000)

    expense_date: date

    description: str = Field(min_length=3, max_length=500)

    @field_validator("title", "description")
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


# Data received at login
class LoginRequest(BaseModel):

    username: str = Field(min_length=1, max_length=50)

    password: str = Field(min_length=1, max_length=200)


# Account details returned to the browser (never the password)
class UserResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    role: Literal["Employee", "Manager"]


# Data received when creating an account. New accounts are always Employees.
class RegisterRequest(BaseModel):

    full_name: str = Field(min_length=2, max_length=100)

    username: str = Field(
        min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_.]+$"
    )

    password: str = Field(min_length=8, max_length=200)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value):
        value = " ".join(value.split())

        if len(value) < 2:
            raise ValueError("Enter your full name")

        return value

    @field_validator("password")
    @classmethod
    def strong_enough(cls, value):
        if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
            raise ValueError("Password needs at least one letter and one number")

        return value