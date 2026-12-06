import pytest

from src.database.validator import QueryValidationError, validate_read_only

ACCEPTED = [
    "SELECT * FROM orders",
    "select full_name from customers where lifetime_value > 100;",
    "SELECT o.* FROM orders o JOIN customers c ON o.customer_id = c.customer_id WHERE c.full_name = 'Alice Smith'",
    "WITH big AS (SELECT * FROM orders WHERE total_amount > 50) SELECT count(*) FROM big",
    "SELECT customer_id FROM orders UNION SELECT customer_id FROM customers",
    "SELECT * FROM orders WHERE customer_id IN (SELECT customer_id FROM customers)",
    "(SELECT 1)",
    "SELECT 'DELETE FROM orders' AS just_a_string",
]

REJECTED = [
    ("", "no SQL"),
    ("DELETE FROM orders", "SELECT"),
    ("UPDATE orders SET order_status = 'delivered'", "SELECT"),
    ("INSERT INTO orders (total_amount) VALUES (1)", "SELECT"),
    ("DROP TABLE orders", "SELECT"),
    ("TRUNCATE orders", "SELECT"),
    ("ALTER TABLE orders ADD COLUMN x int", "SELECT"),
    ("SELECT 1; DROP TABLE orders", "exactly one"),
    ("SELECT 1; COMMIT; DELETE FROM orders", "exactly one"),
    ("WITH d AS (DELETE FROM orders RETURNING *) SELECT * FROM d", "DELETE"),
    ("WITH u AS (UPDATE orders SET total_amount = 0 RETURNING *) SELECT * FROM u", "UPDATE"),
    ("SELECT * INTO orders_copy FROM orders", "INTO"),
    ("SELECT * FROM orders FOR UPDATE", "LOCK"),
    ("ANALYZE DELETE FROM orders", "parse"),
    ("EXPLAIN ANALYZE DELETE FROM orders", ""),
    ("COPY orders TO '/tmp/orders.csv'", ""),
    ("Here is your query: SELECT * FROM orders", "parse"),
]


@pytest.mark.parametrize("sql", ACCEPTED)
def test_accepts_read_only_queries(sql):
    assert validate_read_only(sql) == sql.strip().rstrip(";")


@pytest.mark.parametrize("sql,fragment", REJECTED)
def test_rejects_writes_and_non_queries(sql, fragment):
    with pytest.raises(QueryValidationError) as err:
        validate_read_only(sql)
    assert fragment.lower() in str(err.value).lower()
