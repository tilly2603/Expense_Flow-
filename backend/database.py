from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base
from pathlib import Path

# Location of the SQLite database
BASE_DIR = Path(__file__).resolve().parent
DATABASE_URL = f"sqlite:///{(BASE_DIR / 'expenses.db').as_posix()}"

# Create database engine
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

# Create database sessions
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

# Base class for database models
Base = declarative_base()


# Provide database session to API endpoints
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Add columns that older copies of expenses.db do not have yet
def migrate():
    inspector = inspect(engine)

    if "expenses" not in inspector.get_table_names():
        return

    columns = [c["name"] for c in inspector.get_columns("expenses")]

    if "owner_id" not in columns:
        with engine.begin() as connection:
            connection.execute(text(
                "ALTER TABLE expenses ADD COLUMN owner_id INTEGER "
                "REFERENCES users(id)"
            ))