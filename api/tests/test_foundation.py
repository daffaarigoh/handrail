import os
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from app.seed import build

KEY = {"X-API-Key": os.environ["INTERNAL_API_KEY"]}


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_order_requires_api_key(client):
    assert client.get("/customers/1/orders/A-1024").status_code == 401
    assert client.get("/customers/1/orders/A-1024", headers={"X-API-Key": "salah"}).status_code == 401


def test_owner_can_read_order(client):
    order = client.get("/customers/1/orders/a-1024", headers=KEY).json()
    assert order["id"] == "A-1024" and order["status"] == "delivered"
    assert order["total_idr"] == sum(i["quantity"] * i["unit_price_idr"] for i in order["items"]) > 0


def test_other_customers_order_looks_missing(client):
    other = client.get("/customers/1/orders/A-1029", headers=KEY)
    missing = client.get("/customers/1/orders/A-9999", headers=KEY)
    assert other.status_code == missing.status_code == 404
    assert other.json() == missing.json()
    assert client.get("/customers/2/orders/A-1029", headers=KEY).status_code == 200


def test_sql_injection_is_treated_as_text(client):
    assert client.get("/customers/1/orders/x' OR '1'='1", headers=KEY).status_code == 404


def test_seed_is_repeatable_and_scenarios_hold():
    now = datetime(2026, 1, 31, tzinfo=timezone.utc)
    data = build(now)
    assert data == build(now)
    assert len(data["orders"]) == 200
    orders = {o[0]: o for o in data["orders"]}
    assert now - orders["A-1024"][7] < timedelta(days=7) < now - orders["A-1025"][7]


def test_database_rejects_refund_for_other_customer(conn):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        conn.execute(
            "INSERT INTO refund_requests (order_id, customer_id, reason, amount_idr) VALUES ('A-1029', 1, 'x', 1)"
        )


def test_database_rejects_double_refund(conn):
    sql = "INSERT INTO refund_requests (order_id, customer_id, reason, amount_idr) VALUES ('A-1024', 1, 'rusak', 1)"
    conn.execute(sql)
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(sql)


@pytest.mark.parametrize("sql", [
    "UPDATE orders SET status = 'cancelled'", "DELETE FROM messages", "DROP TABLE orders",
])
def test_api_account_is_limited(conn, sql):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(sql)
