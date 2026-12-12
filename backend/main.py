from fastapi.staticfiles import StaticFiles
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy.orm import Session

import models
import schemas

from database import engine, get_db


# Create database tables
models.Base.metadata.create_all(bind=engine)


# Initialize FastAPI
app = FastAPI(
    title="ExpenseFlow API",
    description="Expense Management System",
    version="1.0.0"
)


# Allow frontend to communicate with backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Home endpoint
from fastapi.responses import FileResponse

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

@app.get("/")
def home():
    return FileResponse(FRONTEND_DIR / "index.html")


# Simple role check (demo): the frontend sends the chosen role in X-Role.
# Only a Manager may approve or reject expenses.
def require_manager(x_role: str = Header(default="Employee")):
    if x_role != "Manager":
        raise HTTPException(
            status_code=403,
            detail="Only managers can approve or reject expenses"
        )


# Submit a new expense
@app.post("/expenses/", response_model=schemas.ExpenseResponse)
def create_expense(
    expense: schemas.ExpenseCreate,
    db: Session = Depends(get_db)
):

    new_expense = models.Expense(
        employee_name=expense.employee_name,
        title=expense.title,
        category=expense.category,
        amount=expense.amount,
        expense_date=expense.expense_date,
        description=expense.description
    )

    db.add(new_expense)
    db.commit()
    db.refresh(new_expense)

    return new_expense


# Get all expenses
@app.get("/expenses/", response_model=list[schemas.ExpenseResponse])
def get_expenses(db: Session = Depends(get_db)):

    expenses = (
        db.query(models.Expense)
        .order_by(models.Expense.id.desc())
        .all()
    )

    return expenses


# Get one expense by ID
@app.get("/expenses/{expense_id}", response_model=schemas.ExpenseResponse)
def get_expense(
    expense_id: int,
    db: Session = Depends(get_db)
):

    expense = db.query(models.Expense).filter(
        models.Expense.id == expense_id
    ).first()

    if expense is None:
        raise HTTPException(
            status_code=404,
            detail="Expense not found"
        )

    return expense


# Approve or reject an expense
@app.patch("/expenses/{expense_id}/status",
           response_model=schemas.ExpenseResponse)
def update_expense_status(
    expense_id: int,
    update: schemas.StatusUpdate,
    db: Session = Depends(get_db),
    _: None = Depends(require_manager)
):

    expense = db.query(models.Expense).filter(
        models.Expense.id == expense_id
    ).first()

    if expense is None:
        raise HTTPException(
            status_code=404,
            detail="Expense not found"
        )

    if expense.status != "Pending":
        raise HTTPException(
            status_code=400,
            detail="Only pending expenses can be reviewed"
        )

    expense.status = update.status

    db.commit()
    db.refresh(expense)

    return expense


# Dashboard summary
@app.get("/summary")
def get_summary(db: Session = Depends(get_db)):

    expenses = db.query(models.Expense).all()

    total = len(expenses)

    pending = sum(
        1 for expense in expenses
        if expense.status == "Pending"
    )

    approved = sum(
        1 for expense in expenses
        if expense.status == "Approved"
    )

    rejected = sum(
        1 for expense in expenses
        if expense.status == "Rejected"
    )

    total_amount = sum(
        expense.amount for expense in expenses
    )

    return {
        "total_expenses": total,
        "total_amount": total_amount,
        "pending": pending,
        "approved": approved,
        "rejected": rejected
    }
# Serve frontend files
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app.mount(
    "/static",
    StaticFiles(directory=FRONTEND_DIR),
    name="static"
)