"""PostgreSQL-backed implementation of BookRepository."""

import logging
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from app.db import BookRow
from app.repositories.base import BookQuery, BookRepository
from app.schemas.book import Book, BookCreate, BookUpdate

logger = logging.getLogger(__name__)

# Strings sort case-insensitively, matching the CSV repository.
_SORT_COLUMNS: dict[str, Any] = {
    "id": BookRow.id,
    "title": func.lower(BookRow.title),
    "author": func.lower(BookRow.author),
    "published_year": BookRow.published_year,
    "price": BookRow.price,
}


def _contains(term: str) -> str:
    """Turn user text into a LIKE pattern. % and _ are wildcards in SQL, so escape them:
    a user searching for "100%" must not match everything."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class SqlBookRepository(BookRepository):
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        logger.info("SqlBookRepository ready (PostgreSQL)")

    @staticmethod
    def _to_book(row: BookRow) -> Book:
        return Book.model_validate(row, from_attributes=True)

    def get_all(self) -> list[Book]:
        with self._session_factory() as session:
            rows = session.scalars(select(BookRow).order_by(BookRow.id)).all()
            return [self._to_book(r) for r in rows]

    def search(self, query: BookQuery) -> tuple[list[Book], int]:
        conditions = []
        if query.genre:
            conditions.append(func.lower(BookRow.genre) == query.genre.lower())
        if query.author:
            conditions.append(BookRow.author.ilike(_contains(query.author), escape="\\"))
        if query.search:
            pattern = _contains(query.search)
            conditions.append(
                or_(
                    BookRow.title.ilike(pattern, escape="\\"),
                    BookRow.author.ilike(pattern, escape="\\"),
                )
            )
        if query.in_stock is not None:
            conditions.append(BookRow.in_stock == query.in_stock)

        column = _SORT_COLUMNS[query.sort_by]
        primary = column.desc() if query.order == "desc" else column.asc()

        with self._session_factory() as session:
            total = session.scalar(select(func.count()).select_from(BookRow).where(*conditions))
            rows = session.scalars(
                select(BookRow)
                .where(*conditions)
                .order_by(primary, BookRow.id.asc())  # id breaks ties, like the CSV version
                .limit(query.limit)
                .offset(query.offset)
            ).all()
            return [self._to_book(r) for r in rows], total or 0

    def get(self, book_id: int) -> Book | None:
        with self._session_factory() as session:
            row = session.get(BookRow, book_id)
            return self._to_book(row) if row else None

    def add(self, data: BookCreate) -> Book:
        with self._session_factory() as session:
            row = BookRow(**data.model_dump())
            session.add(row)
            session.commit()
            return self._to_book(row)

    def replace(self, book_id: int, data: BookUpdate) -> Book | None:
        with self._session_factory() as session:
            row = session.get(BookRow, book_id)
            if row is None:
                return None
            for field, value in data.model_dump().items():
                setattr(row, field, value)
            session.commit()
            return self._to_book(row)

    def delete(self, book_id: int) -> bool:
        with self._session_factory() as session:
            row = session.get(BookRow, book_id)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True
