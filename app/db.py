"""Database connection and table definition (PostgreSQL via SQLAlchemy)."""

from sqlalchemy import Boolean, Float, String, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class BookRow(Base):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    author: Mapped[str] = mapped_column(String(100))
    genre: Mapped[str] = mapped_column(String(50))
    published_year: Mapped[int]
    price: Mapped[float] = mapped_column(Float)
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    # Only the Argon2 hash is stored, never the password itself.
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="user")  # "user" or "admin"
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


def create_db_engine(url: str) -> Engine:
    # pool_pre_ping checks a connection is alive before using it.
    # connect_timeout: give up after 5 seconds instead of hanging when Postgres is down,
    # so /ready can answer "not ready" quickly.
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
