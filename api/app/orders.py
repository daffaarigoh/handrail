from psycopg import Connection
from psycopg.rows import dict_row


def get_order(conn: Connection, customer_id: int, order_id: str) -> dict | None:
    """Ambil pesanan hanya jika memang milik pelanggan tersebut."""
    with conn.cursor(row_factory=dict_row) as cur:
        order = cur.execute(
            """
            SELECT id, status, courier, tracking_no, ordered_at, shipped_at, delivered_at
            FROM orders
            WHERE id = %s AND customer_id = %s
            """,
            (order_id.strip().upper(), customer_id),
        ).fetchone()
        if order is None:
            return None
        order["items"] = cur.execute(
            """
            SELECT p.name, p.category, i.quantity, i.unit_price_idr
            FROM order_items i JOIN products p ON p.id = i.product_id
            WHERE i.order_id = %s
            ORDER BY p.name
            """,
            (order["id"],),
        ).fetchall()
    order["total_idr"] = sum(i["quantity"] * i["unit_price_idr"] for i in order["items"])
    return order
