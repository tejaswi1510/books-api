"""Connection pool settings are applied (no database needed: engines connect lazily)."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.db import create_db_engine

URL = "postgresql+psycopg://user:pass@localhost:5433/books"


def test_pool_settings_are_applied_to_the_engine():
    engine = create_db_engine(URL, pool_size=3, max_overflow=2, pool_timeout=7.0)
    assert engine.pool.size() == 3  # type: ignore[attr-defined]
    assert engine.pool.timeout() == 7.0  # type: ignore[attr-defined]


def test_pool_defaults_are_modest():
    s = Settings(_env_file=None)
    assert (s.db_pool_size, s.db_max_overflow) == (5, 10)
    assert s.db_pool_size + s.db_max_overflow <= 20  # far below Postgres' default limit of 100


@pytest.mark.parametrize("field", ["db_pool_size"])
def test_a_pool_of_zero_connections_is_rejected(field):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: 0})
