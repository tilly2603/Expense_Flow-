"""Add fictional demo accounts and expenses. Safe to re-run."""
import sys
from pathlib import Path
from datetime import date, timedelta

# Allow running from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

import auth
import models
from database import SessionLocal, engine, migrate

models.Base.metadata.create_all(bind=engine)
migrate()

today = date.today()

# (username, title, category, amount, days ago, description, status)
SAMPLES = [
    ("asha", "Client meeting lunch", "Food", 1850.50, 5, "Lunch with a fictional client.", "Approved"),
    ("rohan", "Flight to Mumbai", "Travel", 8400.00, 12, "Return flight for a demo visit.", "Pending"),
    ("priya", "Hotel stay", "Accommodation", 6200.00, 20, "Two nights during a training event.", "Pending"),
    ("kabir", "External monitor", "Equipment", 14999.00, 35, "Monitor for the home office setup.", "Rejected"),
    ("meera", "Printer paper", "Other", 640.75, 48, "Office stationery restock.", "Approved"),
    ("asha", "Taxi to airport", "Travel", 720.00, 3, "Cab fare for the airport transfer.", "Pending"),
]

db = SessionLocal()
try:
    auth.ensure_demo_users(db)

    if db.query(models.Expense).count() > 0:
        auth.link_existing_expenses(db)
        print("Database already has expenses; none added.")
    else:
        users = {u.username: u for u in db.query(models.User).all()}

        for username, title, cat, amt, days_ago, desc, status in SAMPLES:
            owner = users[username]
            db.add(models.Expense(
                owner_id=owner.id, employee_name=owner.full_name,
                title=title, category=cat, amount=amt,
                expense_date=today - timedelta(days=days_ago),
                description=desc, status=status))

        db.commit()
        print(f"Added {len(SAMPLES)} fictional expenses.")

    print("\nDemo accounts (fictional):")
    for username, full_name, role, password in auth.DEMO_USERS:
        print(f"  {username:<8} {password:<14} {role:<9} {full_name}")
finally:
    db.close()