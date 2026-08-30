"""Tests the Database Tool's query logic against a real (in-memory)
database rather than mocking `run_query` -- that way the tests actually
catch SQL mistakes, not just "was the function called". SQLite is close
enough to MySQL for these simple SELECT/JOIN queries; the ENUM column in
the real schema becomes a plain TEXT column here, which is fine because
these queries never rely on ENUM validation.
"""
import app.db as db_module
import app.tools.database_tool as database_tool
from sqlalchemy import create_engine, text

SCHEMA = """
CREATE TABLE customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    product_name TEXT NOT NULL,
    amount NUMERIC NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

SEED = """
INSERT INTO customers (name, email) VALUES ('Asha Rao', 'asha@example.com');
INSERT INTO customers (name, email) VALUES ('Karan Mehta', 'karan@example.com');
INSERT INTO orders (customer_id, product_name, amount, status) VALUES (1, 'Wireless Mouse', 799.0, 'delivered');
INSERT INTO orders (customer_id, product_name, amount, status) VALUES (1, 'Keyboard', 3499.0, 'shipped');
INSERT INTO orders (customer_id, product_name, amount, status) VALUES (2, 'USB-C Hub', 1299.0, 'pending');
"""


def make_test_engine():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        for statement in SCHEMA.strip().split(";"):
            if statement.strip():
                conn.execute(text(statement))
        for statement in SEED.strip().split(";"):
            if statement.strip():
                conn.execute(text(statement))
    return engine


def test_get_customer_orders_found(monkeypatch):
    engine = make_test_engine()
    monkeypatch.setattr(db_module, "_engine", engine)

    result = database_tool.get_customer_orders("Asha")

    assert result["found"] is True
    assert len(result["orders"]) == 2
    assert {o["product_name"] for o in result["orders"]} == {"Wireless Mouse", "Keyboard"}


def test_get_customer_orders_not_found(monkeypatch):
    engine = make_test_engine()
    monkeypatch.setattr(db_module, "_engine", engine)

    result = database_tool.get_customer_orders("Nobody")

    assert result["found"] is False
    assert "Nobody" in result["message"]


def test_get_order_status_found(monkeypatch):
    engine = make_test_engine()
    monkeypatch.setattr(db_module, "_engine", engine)

    result = database_tool.get_order_status(3)

    assert result["found"] is True
    assert result["order"]["status"] == "pending"
    assert result["order"]["customer_name"] == "Karan Mehta"


def test_get_order_status_not_found(monkeypatch):
    engine = make_test_engine()
    monkeypatch.setattr(db_module, "_engine", engine)

    result = database_tool.get_order_status(999)

    assert result["found"] is False


def test_get_sales_summary_groups_by_status(monkeypatch):
    engine = make_test_engine()
    monkeypatch.setattr(db_module, "_engine", engine)

    result = database_tool.get_sales_summary()

    statuses = {row["status"] for row in result["summary"]}
    assert statuses == {"delivered", "shipped", "pending"}
