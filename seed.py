"""Add fictional demo expenses. Safe to re-run: skips if data already exists."""
import sys
from pathlib import Path
from datetime import date, timedelta

# Allow running from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from database import SessionLocal, engine
import models

models.Base.metadata.create_all(bind=engine)

today = date.today()
SAMPLES = [
    ("Asha Verma", "Client meeting lunch", "Food", 1850.50, 5, "Lunch with a fictional client.", "Approved"),
    ("Rohan Mehta", "Flight to Mumbai", "Travel", 8400.00, 12, "Return flight for a demo visit.", "Pending"),
    ("Priya Nair", "Hotel stay", "Accommodation", 6200.00, 20, "Two nights during a training event.", "Pending"),
    ("Kabir Singh", "External monitor", "Equipment", 14999.00, 35, "Monitor for the home office setup.", "Rejected"),
    ("Meera Iyer", "Printer paper", "Other", 640.75, 48, "Office stationery restock.", "Approved"),
    ("Asha Verma", "Taxi to airport", "Travel", 720.00, 3, "Cab fare for the airport transfer.", "Pending"),
]

db = SessionLocal()
try:
    if db.query(models.Expense).count() > 0:
        print("Database already has records; nothing seeded.")
    else:
        for name, title, cat, amt, days_ago, desc, status in SAMPLES:
            db.add(models.Expense(
                employee_name=name, title=title, category=cat, amount=amt,
                expense_date=today - timedelta(days=days_ago),
                description=desc, status=status))
        db.commit()
        print(f"Seeded {len(SAMPLES)} fictional expenses.")
finally:
    db.close()
