"""Tools the AI agent may use. READ-ONLY by design.

The model never runs anything. It only *asks* ("please run search_books with ..."),
and AgentTools.run() decides whether to do it: unknown tool names are refused,
arguments are validated, and results are small and plain JSON.
"""

import json
import logging
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.exceptions import BookNotFoundError
from app.schemas.book import Book, SortField, SortOrder
from app.services.book_service import BookService

logger = logging.getLogger(__name__)

MAX_RESULTS_PER_SEARCH = 10  # the model can never pull more than this per call


class SearchBooksArgs(BaseModel):
    """Inputs the model may send to search_books. Anything else is rejected."""

    model_config = ConfigDict(extra="forbid")

    search: str | None = Field(default=None, max_length=100, description="Text in title or author")
    genre: str | None = Field(default=None, max_length=50, description="Exact genre")
    author: str | None = Field(default=None, max_length=100, description="Author name contains")
    in_stock: bool | None = Field(default=None, description="Only books in stock if true")
    sort_by: SortField = "id"
    order: SortOrder = "asc"
    limit: int = Field(default=5, ge=1, le=MAX_RESULTS_PER_SEARCH)


class GetBookArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    book_id: int = Field(ge=1, description="The id of the book")


def _book_to_dict(book: Book) -> dict[str, Any]:
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "genre": book.genre,
        "published_year": book.published_year,
        "price_usd": book.price,
        "in_stock": book.in_stock,
    }


def _result(payload: dict[str, Any]) -> str:
    return json.dumps(payload)


def _error(message: str) -> str:
    # Errors go back to the model as data, so it can correct itself or give up politely.
    return json.dumps({"error": message})


# The "menu" the model sees. Parameters come from the same pydantic models we validate with.
TOOL_SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_books",
            "description": (
                "Search the book catalogue. Returns up to 10 matching books and the total "
                "number of matches. Use it to find books by text, genre, author or stock."
            ),
            "parameters": SearchBooksArgs.model_json_schema(),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_book",
            "description": "Get one book by its id. Returns an error if the id does not exist.",
            "parameters": GetBookArgs.model_json_schema(),
        },
    },
]


class AgentTools:
    """Runs the tools the model asks for, safely."""

    def __init__(self, book_service: BookService) -> None:
        self._books = book_service
        # Every book id a tool has shown the model. The final answer may cite only these.
        self.seen_book_ids: set[int] = set()
        # Allow-list: only names in this dict can ever run.
        self._handlers: dict[str, tuple[type[BaseModel], Callable[[Any], str]]] = {
            "search_books": (SearchBooksArgs, self._search_books),
            "get_book": (GetBookArgs, self._get_book),
        }

    def run(self, name: str, raw_arguments: str) -> str:
        """Run one tool call. Always returns a JSON string and never raises."""
        entry = self._handlers.get(name)
        if entry is None:
            logger.warning("agent asked for unknown tool %r", name)
            return _error(f"Unknown tool '{name}'.")

        args_model, handler = entry
        try:
            args = args_model.model_validate_json(raw_arguments or "{}")
        except ValidationError as exc:
            logger.warning("agent sent invalid arguments for %s", name)
            return _error(f"Invalid arguments for {name}: {exc.error_count()} problem(s).")

        logger.info("agent tool call: %s", name)
        return handler(args)

    def _search_books(self, args: SearchBooksArgs) -> str:
        page = self._books.list_books(
            search=args.search,
            genre=args.genre,
            author=args.author,
            in_stock=args.in_stock,
            sort_by=args.sort_by,
            order=args.order,
            limit=args.limit,
            offset=0,
        )
        self.seen_book_ids.update(b.id for b in page.items)
        return _result({"total": page.total, "books": [_book_to_dict(b) for b in page.items]})

    def _get_book(self, args: GetBookArgs) -> str:
        try:
            book = self._books.get_book(args.book_id)
        except BookNotFoundError:
            return _error(f"No book with id {args.book_id}.")
        self.seen_book_ids.add(book.id)
        return _result({"book": _book_to_dict(book)})
