"""The SAME search tests run against the CSV and the PostgreSQL repository.

If both pass identical expectations, swapping the data source can never change
what the API returns. That is the point of the repository pattern.
"""

import pytest

from app.repositories.base import BookQuery
from app.repositories.csv_book_repository import CsvBookRepository
from app.repositories.sql_book_repository import SqlBookRepository
from app.schemas.book import BookCreate

# (title, author, genre, year, price, in_stock): ids become 1..7 in this order.
BOOKS = [
    ("Dune", "Frank Herbert", "Science Fiction", 1965, 12.99, True),
    ("emma", "Jane Austen", "Romance", 1815, 9.99, True),
    ("Brave New World", "Aldous Huxley", "Science Fiction", 1932, 10.49, False),
    ("The Hobbit", "J.R.R. Tolkien", "Fantasy", 1937, 11.5, True),
    ("Persuasion", "Jane Austen", "Romance", 1817, 9.99, False),
    ("Snake_Case Guide", "Ada Lovelace", "Technology", 2020, 30.0, True),
    ("100% Wool", "Wanda Knit", "Crafts", 2001, 15.0, True),
]


@pytest.fixture(params=["csv", "postgres"])
def repo(request, tmp_path):
    if request.param == "csv":
        repository = CsvBookRepository(tmp_path / "books.csv")
    else:
        repository = SqlBookRepository(request.getfixturevalue("session_factory"))
    for title, author, genre, year, price, in_stock in BOOKS:
        repository.add(
            BookCreate(
                title=title,
                author=author,
                genre=genre,
                published_year=year,
                price=price,
                in_stock=in_stock,
            )
        )
    return repository


def ids(repo, **query) -> list[int]:
    items, _ = repo.search(BookQuery(**query))
    return [b.id for b in items]


def test_no_filters_returns_everything_in_id_order(repo):
    items, total = repo.search(BookQuery())
    assert total == 7
    assert [b.id for b in items] == [1, 2, 3, 4, 5, 6, 7]


def test_genre_is_an_exact_match_ignoring_case(repo):
    assert ids(repo, genre="science fiction") == [1, 3]
    assert ids(repo, genre="science") == []  # partial text is not enough


def test_author_matches_a_part_of_the_name_ignoring_case(repo):
    assert ids(repo, author="AUSTEN") == [2, 5]


def test_search_looks_in_both_title_and_author(repo):
    assert ids(repo, search="hobbit") == [4]  # a title
    assert ids(repo, search="jane") == [2, 5]  # an author
    assert ids(repo, search="DUNE") == [1]  # case does not matter


def test_in_stock_filter(repo):
    assert ids(repo, in_stock=False) == [3, 5]
    assert ids(repo, in_stock=True) == [1, 2, 4, 6, 7]


def test_filters_combine(repo):
    assert ids(repo, genre="romance", in_stock=True) == [2]


def test_sql_wildcards_in_user_text_are_treated_as_plain_characters(repo):
    assert ids(repo, search="%") == [7]  # only "100% Wool", not "everything"
    assert ids(repo, search="_") == [6]  # only "Snake_Case Guide"
    assert ids(repo, author="%") == []


def test_no_match_gives_an_empty_page_and_a_zero_total(repo):
    items, total = repo.search(BookQuery(search="zzz"))
    assert (items, total) == ([], 0)


def test_sort_by_price_breaks_ties_by_id(repo):
    # Books 2 and 5 both cost 9.99: the lower id comes first in BOTH directions.
    assert ids(repo, sort_by="price", order="asc") == [2, 5, 3, 4, 1, 7, 6]
    assert ids(repo, sort_by="price", order="desc") == [6, 7, 1, 4, 3, 2, 5]


def test_sort_by_title_ignores_case(repo):
    # "emma" is lower-case but must still sort between "Dune" and "Persuasion".
    assert ids(repo, sort_by="title") == [7, 3, 1, 2, 5, 6, 4]


def test_sort_by_year(repo):
    assert ids(repo, sort_by="published_year", order="desc") == [6, 7, 1, 4, 3, 5, 2]


def test_pagination_returns_one_page_but_the_total_of_all_matches(repo):
    items, total = repo.search(BookQuery(limit=3, offset=2))
    assert [b.id for b in items] == [3, 4, 5]
    assert total == 7


def test_an_offset_past_the_end_gives_an_empty_page(repo):
    items, total = repo.search(BookQuery(offset=50))
    assert (items, total) == ([], 7)
