"""add B-tree indexes on books.price and books.published_year (sortable columns)

Revision ID: c4d8e1f60a29
Revises: a1f3c9d27b54
Create Date: 2026-12-02 04:10:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = 'c4d8e1f60a29'
down_revision: Union[str, Sequence[str], None] = 'a1f3c9d27b54'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index("ix_books_price", "books", ["price"])
    op.create_index("ix_books_published_year", "books", ["published_year"])


def downgrade() -> None:
    op.drop_index("ix_books_published_year", table_name="books")
    op.drop_index("ix_books_price", table_name="books")
