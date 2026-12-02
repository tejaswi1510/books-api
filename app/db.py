"""Database connection and table definition (PostgreSQL via SQLAlchemy)."""

from sqlalchemy import Boolean, Float, Index, String, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class BookRow(Base):
    __tablename__ = "books"
    __table_args__ = (
        # pg_trgm "trigram" indexes make contains-searches (ILIKE '%text%') fast.
        # An ordinary B-tree index cannot help with a pattern that starts with %.
        Index(
            "ix_books_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
        Index(
            "ix_books_author_trgm",
            "author",
            postgresql_using="gin",
            postgresql_ops={"author": "gin_trgm_ops"},
        ),
        # Ordinary B-tree indexes for columns the API can sort by, so
        # "ORDER BY price ... LIMIT 20" can walk the index instead of sorting every row.
        Index("ix_books_price", "price"),
        Index("ix_books_published_year", "published_year"),
    )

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


def create_db_engine(
    url: str,
    *,
    pool_size: int = 5,
    max_overflow: int = 10,
    pool_timeout: float = 30.0,
    pool_recycle: int = 1800,
) -> Engine:
    """Create the engine, which owns a POOL of reusable database connections.

    pool_size      connections kept open and ready
    max_overflow   extra connections allowed during a burst (closed again afterwards)
    pool_timeout   seconds a request waits for a free connection before giving up
    pool_recycle   replace connections older than this many seconds (avoids stale ones)
    pool_pre_ping  test a connection before use, so a restarted database does not break us
    connect_timeout  give up after 5 seconds if Postgres is unreachable
    """
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        pool_recycle=pool_recycle,
        connect_args={"connect_timeout": 5},
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
