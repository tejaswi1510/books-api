"""Tests for the agent's tools: the "librarian" that decides what the AI may do."""

import json
import shutil
from pathlib import Path

import pytest

from app.agent.tools import TOOL_SPECS, AgentTools
from app.repositories.csv_book_repository import CsvBookRepository
from app.services.book_service import BookService

SEED_CSV = Path(__file__).resolve().parents[1] / "data" / "books.csv"


@pytest.fixture
def tools(tmp_path):
    csv_copy = tmp_path / "books.csv"
    shutil.copy(SEED_CSV, csv_copy)
    return AgentTools(BookService(CsvBookRepository(csv_copy)))


def run(tools: AgentTools, name: str, arguments: dict | str) -> dict:
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
    return json.loads(tools.run(name, raw))


def test_the_menu_offers_only_two_read_only_tools():
    names = {spec["function"]["name"] for spec in TOOL_SPECS}
    assert names == {"search_books", "get_book"}


def test_search_by_genre_returns_matching_books(tools):
    result = run(tools, "search_books", {"genre": "Fantasy"})
    assert result["total"] == 2
    assert {b["id"] for b in result["books"]} == {4, 5}


def test_search_filters_can_be_combined(tools):
    result = run(tools, "search_books", {"genre": "Fantasy", "in_stock": False})
    assert [b["title"] for b in result["books"]] == ["A Wizard of Earthsea"]


def test_search_with_no_arguments_uses_the_default_limit_of_five(tools):
    result = run(tools, "search_books", "")
    assert result["total"] == 12
    assert len(result["books"]) == 5


def test_search_limit_above_ten_is_refused(tools):
    result = run(tools, "search_books", {"limit": 11})
    assert "Invalid arguments" in result["error"]


def test_search_rejects_made_up_fields(tools):
    result = run(tools, "search_books", {"drop_table": True})
    assert "Invalid arguments" in result["error"]


def test_get_book_returns_the_book(tools):
    result = run(tools, "get_book", {"book_id": 3})
    assert result["book"]["title"] == "Dune"


def test_get_book_with_unknown_id_returns_an_error_message(tools):
    result = run(tools, "get_book", {"book_id": 999})
    assert result["error"] == "No book with id 999."


def test_get_book_with_wrong_type_is_refused(tools):
    result = run(tools, "get_book", {"book_id": "abc"})
    assert "Invalid arguments" in result["error"]


def test_broken_json_does_not_crash(tools):
    result = run(tools, "search_books", "{not json")
    assert "Invalid arguments" in result["error"]


def test_unknown_tool_is_refused_and_nothing_is_deleted(tools):
    # A tricked model asks for something dangerous: the librarian says no.
    result = run(tools, "delete_book", {"book_id": 1})
    assert result["error"] == "Unknown tool 'delete_book'."
    assert run(tools, "get_book", {"book_id": 1})["book"]["title"] == "1984"


def test_tools_remember_which_book_ids_they_returned(tools):
    assert tools.seen_book_ids == set()
    tools.run("get_book", '{"book_id": 3}')
    tools.run("get_book", '{"book_id": 9999}')  # not found: must not be remembered
    assert tools.seen_book_ids == {3}
    tools.run("search_books", '{"search": "Dune"}')
    assert 3 in tools.seen_book_ids
