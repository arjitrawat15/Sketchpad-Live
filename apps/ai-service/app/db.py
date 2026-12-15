from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from pgvector.psycopg import register_vector

from app.config import get_settings


@contextmanager
def get_connection() -> Iterator[psycopg.Connection]:
    """Open a psycopg v3 connection with pgvector type support registered."""
    database_url = get_settings().require_database_url()
    with psycopg.connect(database_url) as conn:
        register_vector(conn)
        yield conn
