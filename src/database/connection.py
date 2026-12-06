import psycopg2


def connect_read_only(database_url: str):
    """Open a connection on which every transaction is read-only.

    ``default_transaction_read_only`` is set server-side at connect time, so it
    also covers implicit transactions that psycopg2 does not open itself (for
    example a statement after a stacked ``COMMIT``). psycopg2's
    ``set_session(readonly=True)`` alone only marks the transactions psycopg2
    begins. For production, also connect as a role that has only SELECT
    privileges: that is the boundary this setting cannot replace.
    """
    conn = psycopg2.connect(database_url, options="-c default_transaction_read_only=on")
    conn.set_session(readonly=True)
    return conn
