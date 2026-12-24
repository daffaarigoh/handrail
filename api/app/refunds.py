"""Aturan refund. Keputusan dibuat oleh kode ini, bukan oleh model AI."""

from datetime import datetime, timedelta, timezone

from psycopg import Connection

from .config import settings
from .orders import get_order


def check_eligibility(order: dict, now: datetime | None = None) -> tuple[bool, str]:
    days = settings.refund_window_days
    if order["status"] != "delivered":
        return False, "Refund hanya bisa diajukan setelah pesanan diterima."
    if (now or datetime.now(timezone.utc)) - order["delivered_at"] > timedelta(days=days):
        return False, f"Batas pengajuan refund {days} hari setelah pesanan diterima sudah lewat."
    return True, f"Masih dalam batas {days} hari setelah pesanan diterima."


def find_refund(conn: Connection, order_id: str) -> dict | None:
    row = conn.execute(
        "SELECT id, status, amount_idr FROM refund_requests WHERE order_id = %s ORDER BY id DESC LIMIT 1",
        (order_id,),
    ).fetchone()
    return dict(zip(("refund_id", "status", "amount_idr"), row)) if row else None


def create_refund(conn: Connection, customer_id: int, order_id: str, reason: str) -> dict:
    """Ajukan refund. Statusnya selalu 'pending' sampai admin memutuskan."""
    order = get_order(conn, customer_id, order_id)
    if order is None:
        return {"error": "Pesanan tidak ditemukan pada akun pelanggan ini."}
    if existing := find_refund(conn, order["id"]):
        return {"error": "Pesanan ini sudah pernah diajukan refund.", **existing}
    eligible, why = check_eligibility(order)
    if not eligible:
        return {"error": why}
    row = conn.execute(
        """
        INSERT INTO refund_requests (order_id, customer_id, reason, amount_idr)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (order_id) WHERE status <> 'rejected' DO NOTHING
        RETURNING id
        """,
        (order["id"], customer_id, reason, order["total_idr"]),
    ).fetchone()
    if row is None:  # permintaan lain masuk pada saat yang sama
        return {"error": "Pesanan ini sudah pernah diajukan refund."}
    return {"refund_id": row[0], "status": "pending", "amount_idr": order["total_idr"], "created": True}
