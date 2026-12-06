"""Run against a real PostgreSQL seeded with sql/seed.sql (see README)."""

import psycopg2
import pytest

from src.database.connection import connect_read_only
from src.database.schema import build_schema_context
from src.database.validator import QueryValidationError, explain_query


@pytest.fixture
def conn(pg_url):
    c = connect_read_only(pg_url)
    yield c
    c.close()


def order_count(pg_url):
    c = psycopg2.connect(pg_url)
    try:
        with c.cursor() as cur:
            cur.execute("SELECT count(*) FROM orders")
            return cur.fetchone()[0]
    finally:
        c.close()


def test_schema_context_lists_tables_and_foreign_keys(conn):
    text = build_schema_context(conn)
    assert "**customers**" in text and "**orders**" in text
    assert "orders.customer_id -> customers.customer_id" in text


def test_explain_accepts_valid_query(conn):
    explain_query("SELECT * FROM orders WHERE order_status = 'delivered'", conn)


def test_explain_reports_unknown_table(conn):
    with pytest.raises(QueryValidationError, match="ordres"):
        explain_query("SELECT * FROM ordres", conn)


def test_connection_is_clean_after_rejection(conn):
    with pytest.raises(QueryValidationError):
        explain_query("SELECT nope FROM orders", conn)
    explain_query("SELECT 1", conn)  # would fail if the aborted transaction leaked


@pytest.mark.parametrize(
    "sql",
    [
        "ANALYZE DELETE FROM orders",  # becomes EXPLAIN ANALYZE DELETE, which executes
        "SELECT 1; COMMIT; DELETE FROM orders",  # stacked statements with a commit
    ],
)
def test_read_only_transaction_blocks_writes_even_without_the_parser_gate(conn, pg_url, sql):
    """Defence in depth: call explain_query directly, skipping validate_read_only."""
    before = order_count(pg_url)
    with pytest.raises(QueryValidationError, match="read-only"):
        explain_query(sql, conn)
    assert order_count(pg_url) == before
