"""Repository interface. Services depend on this, never on a concrete data source."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.schemas.book import Book, BookCreate, BookUpdate, SortField, SortOrder


@dataclass(frozen=True)
class BookQuery:
    """What the caller wants: filters, sort order and one page of results."""

    genre: str | None = None  # exact match, case-insensitive
    author: str | None = None  # contains, case-insensitive
    search: str | None = None  # title OR author contains, case-insensitive
    in_stock: bool | None = None
    sort_by: SortField = "id"
    order: SortOrder = "asc"
    limit: int = 20
    offset: int = 0


class BookRepository(ABC):
    @abstractmethod
    def get_all(self) -> list[Book]: ...

    @abstractmethod
    def search(self, query: BookQuery) -> tuple[list[Book], int]:
        """Return (one page of matching books, total number of matches before paging).
        Ties in the sort field are always broken by id ascending."""

    @abstractmethod
    def get(self, book_id: int) -> Book | None: ...

    @abstractmethod
    def add(self, data: BookCreate) -> Book: ...

    @abstractmethod
    def replace(self, book_id: int, data: BookUpdate) -> Book | None: ...

    @abstractmethod
    def delete(self, book_id: int) -> bool: ...
