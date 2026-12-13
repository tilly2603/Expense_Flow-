# ExpenseFlow – Expense Register Prototype

Assessment FS-021 (Fullstack Development). A standalone prototype where employees submit expenses and managers review their approval status. All data is fictional.

## Tech stack
- **Backend:** FastAPI, SQLAlchemy, Pydantic, SQLite (`backend/expenses.db`)
- **Frontend:** HTML, CSS and vanilla JavaScript (served by FastAPI)
- **Tests:** pytest + FastAPI TestClient (in-memory database)

## Setup
```bash
pip install -r backend/requirements.txt
python seed.py            # optional: adds demo accounts and sample expenses
cd backend
uvicorn main:app --reload
```
Open http://127.0.0.1:8000 and sign in with a demo account below. API docs are at `/docs`.

If you have an older `backend/expenses.db`, it is upgraded automatically. For a clean start, delete it and run `python seed.py`.

Run tests from the project root: `pytest`

## Features
- **Submit Expense** form: name, title, category, amount, date, description. New expenses start as *Pending*.
- **Expense Register**: search and filter by status.
- **Approvals**: managers approve or reject pending expenses (each can be reviewed once).
- **Login**: employees see only their own expenses; managers see everything.
- **Dashboard**: totals, status counts, six-month chart, recent expenses.
- **Empty states** on every list.
- **Persistence**: records are stored in SQLite and survive refresh and restart.

## Validation (client and server)
- Browser: `required`, `minlength`/`maxlength`, `min`/`max` on the form.
- Server (Pydantic): lengths, trimmed non-empty text, amount `> 0` and `<= 1,000,000`, category from a fixed list, valid date, status limited to Approved/Rejected on review.
- Invalid requests return 422 and nothing is stored.

## Login and access control
Users sign in with a username and password. The server then sets a session cookie, and **all access decisions use the account on the server**. The browser cannot choose its own role or name.

- **Passwords** are never stored. Each is hashed with PBKDF2-SHA256 (200,000 iterations, random salt) and compared in constant time.
- **Sessions** use a random token held in an `HttpOnly`, `SameSite=Lax` cookie. Only a hash of the token is stored in the database. Sessions last 8 hours and end on log out.
- **Brute force:** 5 wrong passwords lock that username for 60 seconds. Wrong username and wrong password give the same answer.
- Every expense route returns **401** without a valid session.

| | Employee | Manager |
|---|---|---|
| See expenses | Only their own | All |
| Open one expense by id | Own only (others return 404) | Any |
| Dashboard figures | Own only | All |
| Submit an expense | Always saved under their own account | Same (their own account) |
| Approve or reject | No (403) | Yes |

### Creating an account
The sign-in screen has a **Create an account** option (full name, username, password of 8+ characters with a letter and a number). New accounts are always **Employees**, so nobody can grant themselves manager access. Usernames are unique, ignoring case.

Manager accounts are made by an administrator from the command line: `python create_user.py`.

### Demo accounts (fictional)
| Username | Password | Role |
|---|---|---|
| manager | Manager@2026 | Manager |
| asha | Asha@2026 | Employee |
| rohan | Rohan@2026 | Employee |
| priya | Priya@2026 | Employee |
| kabir | Kabir@2026 | Employee |
| meera | Meera@2026 | Employee |

They are created automatically when the server starts, and `python seed.py` also adds sample expenses for them.

### Limits of this prototype
- Demo passwords sit in `backend/auth.py`. Real accounts would come from sign-up or an admin tool.
- The cookie is not marked `Secure` so it works on http://localhost. Serve over HTTPS and set `secure=True` in production.
- There is no password reset, email verification or multi-factor sign-in.

## API
| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register` | Create an Employee account and sign in |
| POST | `/auth/login` | Sign in (sets the session cookie) |
| POST | `/auth/logout` | Sign out |
| GET | `/auth/me` | The signed-in account |
| POST | `/expenses/` | Submit an expense (saved under the signed-in account) |
| GET | `/expenses/` | List expenses (employees: own only) |
| GET | `/expenses/{id}` | One expense (employees: own only) |
| PATCH | `/expenses/{id}/status` | Approve/reject (Manager only) |
| GET | `/summary` | Dashboard counts and total (employees: own only) |

## Project structure
```
backend/   main.py, auth.py, models.py, schemas.py, database.py, expenses.db
frontend/  index.html, style.css, script.js
test/      test_api.py
seed.py    demo data script
create_user.py  create an account (including managers) from the command line
pytest.ini test configuration
```

## Assumptions
- Single currency (INR); no real company integration or personal data.
- Anyone can create an Employee account (no email check). Managers are created by an administrator only.