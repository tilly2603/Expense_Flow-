from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from sqlalchemy.orm import Session

import auth
import models
import schemas

from database import engine, get_db, SessionLocal, migrate


# Create tables and demo accounts when the server starts
@asynccontextmanager
async def lifespan(app: FastAPI):
    models.Base.metadata.create_all(bind=engine)
    migrate()

    with SessionLocal() as db:
        auth.ensure_demo_users(db)
        auth.link_existing_expenses(db)

    yield


# Initialize FastAPI. The frontend is served by this same app, so browsers
# only ever talk to one origin and no CORS settings are needed.
app = FastAPI(
    title="ExpenseFlow API",
    description="Expense Management System",
    version="2.0.0",
    lifespan=lifespan
)

app.include_router(auth.router)


FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@app.get("/")
def home():
    return FileResponse(FRONTEND_DIR / "index.html")


# Managers see every expense. Employees see only the ones they submitted.
def visible_expenses(db: Session, user: models.User):
    query = db.query(models.Expense)

    if user.role == "Manager":
        return query

    return query.filter(models.Expense.owner_id == user.id)


# Submit a new expense (always under the logged-in person's name)
@app.post("/expenses/", response_model=schemas.ExpenseResponse)
def create_expense(
    expense: schemas.ExpenseCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.require_employee)
):

    new_expense = models.Expense(
        owner_id=user.id,
        employee_name=user.full_name,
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


# Get the expenses the logged-in person is allowed to see
@app.get("/expenses/", response_model=list[schemas.ExpenseResponse])
def get_expenses(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user)
):

    return (
        visible_expenses(db, user)
        .order_by(models.Expense.id.desc())
        .all()
    )


# Get one expense by ID
@app.get("/expenses/{expense_id}", response_model=schemas.ExpenseResponse)
def get_expense(
    expense_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user)
):

    # Someone else's expense looks the same as one that does not exist
    expense = visible_expenses(db, user).filter(
        models.Expense.id == expense_id
    ).first()

    if expense is None:
        raise HTTPException(
            status_code=404,
            detail="Expense not found"
        )

    return expense


# Approve or reject an expense (managers only)
@app.patch("/expenses/{expense_id}/status",
           response_model=schemas.ExpenseResponse)
def update_expense_status(
    expense_id: int,
    update: schemas.StatusUpdate,
    db: Session = Depends(get_db),
    manager: models.User = Depends(auth.require_manager)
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


# Dashboard summary for the expenses the person can see
@app.get("/summary")
def get_summary(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user)
):

    expenses = visible_expenses(db, user).all()

    return {
        "total_expenses": len(expenses),
        "total_amount": sum(e.amount for e in expenses),
        "pending": sum(1 for e in expenses if e.status == "Pending"),
        "approved": sum(1 for e in expenses if e.status == "Approved"),
        "rejected": sum(1 for e in expenses if e.status == "Rejected")
    }


# Serve frontend files
app.mount(
    "/static",
    StaticFiles(directory=FRONTEND_DIR),
    name="static"
)