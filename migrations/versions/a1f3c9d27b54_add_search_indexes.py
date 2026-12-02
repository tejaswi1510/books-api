"""add trigram search indexes on books.title and books.author

Hand-written: Alembic autogenerate cannot create extensions.

Revision ID: a1f3c9d27b54
Revises: 7308fb07e399
Create Date: 2026-12-01 18:50:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = 'a1f3c9d27b54'
down_revision: Union[str, Sequence[str], None] = '7308fb07e399'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # pg_trgm ships with PostgreSQL (and is allowed on AWS RDS). It splits text into
    # 3-letter pieces so that ILIKE '%text%' can use an index instead of reading every row.
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_index(
        "ix_books_title_trgm", "books", ["title"],
        postgresql_using="gin", postgresql_ops={"title": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_books_author_trgm", "books", ["author"],
        postgresql_using="gin", postgresql_ops={"author": "gin_trgm_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_books_author_trgm", table_name="books")
    op.drop_index("ix_books_title_trgm", table_name="books")
    # The extension is left installed: other things may use it, and it is harmless.
