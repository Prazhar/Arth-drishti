import os
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# SQLite for development. Point DATABASE_URL at Postgres to switch.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./diligencedesk.db")

# Hosted Postgres hands out a "postgresql://" URL, which SQLAlchemy reads as
# psycopg2. We ship psycopg 3, so name it explicitly rather than making every
# caller remember to rewrite the scheme.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

_is_sqlite = DATABASE_URL.startswith("sqlite")

# Serverless Postgres (Neon, Supabase) drops idle connections and suspends the
# compute between requests, so a pooled connection is routinely dead by the
# time it is reused. pre_ping pays one round trip to find out instead of
# failing the request; recycle keeps connections under the idle timeout.
_pool = {} if _is_sqlite else dict(pool_pre_ping=True, pool_recycle=300, pool_size=5,
                                  max_overflow=5)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    **_pool,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
