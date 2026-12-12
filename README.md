# ExpenseFlow – Expense Register Prototype

Assessment FS-021 (Fullstack Development). A standalone prototype where employees submit expenses and managers review their approval status. All data is fictional.

## Tech stack
- **Backend:** FastAPI, SQLAlchemy, Pydantic, SQLite (`backend/expenses.db`)
- **Frontend:** HTML, CSS and vanilla JavaScript (served by FastAPI)
- **Tests:** pytest + FastAPI TestClient (in-memory database)

## Setup
```bash
pip install -r backend/requirements.txt
python seed.py            # optional: adds fictional demo records
cd backend
uvicorn main:app --reload
```
Open http://127.0.0.1:8000. API docs are at `/docs`.

Run tests from the project root: `pytest`

## Features
- **Submit Expense** form: name, title, category, amount, date, description. New expenses start as *Pending*.
- **Expense Register**: search and filter by status.
- **Approvals**: managers approve or reject pending expenses (each can be reviewed once).
- **Dashboard**: totals, status counts, six-month chart, recent expenses.
- **Empty states** on every list.
- **Persistence**: records are stored in SQLite and survive refresh and restart.

## Validation (client and server)
- Browser: `required`, `minlength`/`maxlength`, `min`/`max` on the form.
- Server (Pydantic): lengths, trimmed non-empty text, amount `> 0` and `<= 1,000,000`, category from a fixed list, valid date, status limited to Approved/Rejected on review.
- Invalid requests return 422 and nothing is stored.

## Roles
A role selector in the sidebar (Employee / Manager) sends an `X-Role` header. The API returns **403** on `PATCH /expenses/{id}/status` unless the role is Manager, and the UI hides the approve/reject buttons for Employees.
This is a demo-level control only: the header can be set by any client. A real system would use authenticated sessions or tokens.

## API
| Method | Path | Purpose |
|---|---|---|
| POST | `/expenses/` | Submit an expense |
| GET | `/expenses/` | List expenses |
| GET | `/expenses/{id}` | One expense |
| PATCH | `/expenses/{id}/status` | Approve/reject (Manager only) |
| GET | `/summary` | Dashboard counts and total |

## Project structure
```
backend/   main.py, models.py, schemas.py, database.py, expenses.db
frontend/  index.html, style.css, script.js
test/      test_api.py
seed.py    demo data script
pytest.ini test configuration
```

## Assumptions
- Single currency (INR); no real company integration or personal data.
- Authentication is out of scope; roles are simulated.
