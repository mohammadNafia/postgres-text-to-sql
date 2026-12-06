"""Two independent gates every generated query must pass.

1. ``validate_read_only`` parses the SQL with sqlglot (Postgres dialect) and
   accepts exactly one statement whose root is a query (SELECT, set operation,
   parenthesised query) and that contains no data-modifying or DDL node
   anywhere in its tree. This catches stacked statements
   (``SELECT 1; DROP TABLE t``), data-modifying CTEs
   (``WITH d AS (DELETE ... RETURNING *) SELECT ...``), ``SELECT ... INTO``,
   row locks and anything sqlglot can only parse as an opaque command.

2. ``explain_query`` asks PostgreSQL to plan the query with ``EXPLAIN``
   on a read-only connection with a statement timeout, then rolls back.
   The planner catches what a parser cannot: unknown tables or columns,
   type errors, wrong function signatures.

Gate 1 runs first so nothing unvetted ever reaches the database. Gate 2's
read-only transaction is a second line of defence, not the primary one.
"""

import logging

import psycopg2
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

logger = logging.getLogger("pg_ai_query")

# Node types that must not appear anywhere in an accepted query tree.
_FORBIDDEN_NODES = (exp.DML, exp.DDL, exp.Command, exp.Into, exp.Lock)


class QueryValidationError(Exception):
    """The generated SQL was rejected. The message is fed back to the LLM."""


def validate_read_only(sql: str) -> str:
    """Return the normalised SQL if it is a single read-only query, else raise."""
    candidate = sql.strip().rstrip(";").strip()
    if not candidate:
        raise QueryValidationError("The response contained no SQL.")

    try:
        statements = [s for s in sqlglot.parse(candidate, read="postgres") if s is not None]
    except ParseError as e:
        first_line = str(e).splitlines()[0] if str(e) else "parse error"
        raise QueryValidationError(
            f"Could not parse the response as a single PostgreSQL query ({first_line}). "
            "Return only the SQL statement, with no explanation."
        ) from e

    if len(statements) != 1:
        raise QueryValidationError(
            f"Expected exactly one SQL statement, got {len(statements)}."
        )

    statement = statements[0]
    if not isinstance(statement, exp.Query):
        raise QueryValidationError(
            f"Only read-only SELECT queries are allowed, got {statement.key.upper()}."
        )

    forbidden = statement.find(*_FORBIDDEN_NODES)
    if forbidden is not None:
        raise QueryValidationError(
            f"The query contains a forbidden {forbidden.key.upper()} clause. "
            "Only read-only SELECT queries are allowed."
        )

    return candidate


def explain_query(sql: str, conn, timeout_ms: int = 5000) -> None:
    """Plan ``sql`` with EXPLAIN in a read-only transaction; raise on rejection.

    The caller must have run ``validate_read_only`` first. The transaction is
    always rolled back, so the connection is left clean either way.
    """
    try:
        with conn.cursor() as cur:
            # The connection is already read-only for every transaction (see
            # database.connection); this makes it explicit for this one too.
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SET LOCAL statement_timeout = %s", (int(timeout_ms),))
            cur.execute(f"EXPLAIN {sql}")
    except psycopg2.Error as e:
        message = (getattr(e, "pgerror", None) or str(e)).strip()
        logger.warning("EXPLAIN rejected the query: %s", message)
        raise QueryValidationError(message) from e
    finally:
        conn.rollback()
