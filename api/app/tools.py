"""Tool yang boleh dipakai agen.

customer_id diikat dari server dan tidak pernah menjadi parameter tool, jadi
model tidak bisa meminta data pelanggan lain walaupun dibujuk lewat pesan.
"""

import json
from datetime import datetime

from langchain_core.tools import BaseTool, tool

from . import db
from .orders import get_order as fetch_order
from .policies import search_policies
from .refunds import check_eligibility, create_refund, find_refund


# Model menerima status dalam bahasa Indonesia yang jelas, supaya tidak salah menafsirkan
# misalnya "processing" sebagai sedang dikirim.
STATUS_LABELS = {
    "processing": "sedang disiapkan toko, belum dikirim",
    "shipped": "sedang dikirim kurir",
    "delivered": "sudah diterima",
    "cancelled": "dibatalkan",
    "pending": "menunggu keputusan admin",
    "approved": "disetujui admin",
    "rejected": "ditolak admin",
    "open": "menunggu ditangani petugas",
}


def _readable(value: object) -> object:
    if isinstance(value, dict):
        return {k: STATUS_LABELS[v] if k == "status" else _readable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_readable(v) for v in value]
    return value.strftime("%Y-%m-%d %H:%M WIB") if isinstance(value, datetime) else value


def _json(value: object) -> str:
    return json.dumps(_readable(value), ensure_ascii=False)


def build_tools(customer_id: int, created: dict[str, int], sources: dict[str, str]) -> list[BaseTool]:
    """Selama agen berjalan, `created` diisi ID tiket atau refund baru, dan `sources`
    diisi kode serta nama bagian kebijakan yang benar-benar ditemukan."""

    @tool
    def list_orders() -> str:
        """Lihat 10 pesanan terbaru milik pelanggan ini. Pakai jika nomor pesanan tidak disebutkan."""
        with db.pool.connection() as conn:
            rows = conn.execute(
                """
                SELECT o.id, o.status, o.ordered_at, string_agg(p.name, ', ' ORDER BY p.name)
                FROM orders o
                JOIN order_items i ON i.order_id = o.id
                JOIN products p ON p.id = i.product_id
                WHERE o.customer_id = %s
                GROUP BY o.id ORDER BY o.ordered_at DESC LIMIT 10
                """,
                (customer_id,),
            ).fetchall()
        return _json([dict(zip(("order_id", "status", "ordered_at", "items"), r)) for r in rows])

    @tool
    def get_order(order_id: str) -> str:
        """Lihat status, pengiriman, isi, total, dan kelayakan refund satu pesanan. Contoh ID: A-1001."""
        with db.pool.connection() as conn:
            order = fetch_order(conn, customer_id, order_id)
            if order is None:
                return _json({"error": "Pesanan tidak ditemukan pada akun pelanggan ini."})
            refund = find_refund(conn, order["id"])
        eligible, why = check_eligibility(order)
        if refund:
            eligible, why = False, "Pesanan ini sudah pernah diajukan refund."
        return _json({**order, "refund_eligible": eligible, "refund_note": why, "existing_refund": refund})

    @tool
    def request_refund(order_id: str, reason: str) -> str:
        """Ajukan refund ke admin. Pakai hanya jika pelanggan jelas meminta refund dan sudah memberi alasan."""
        with db.pool.connection() as conn:
            result = create_refund(conn, customer_id, order_id, reason.strip()[:500])
        if result.pop("created", False):
            created["refund_id"] = result["refund_id"]
        return _json(result)

    @tool
    def create_ticket(subject: str, order_id: str | None = None) -> str:
        """Teruskan masalah ke petugas manusia. Pakai jika tool lain tidak bisa menyelesaikannya."""
        with db.pool.connection() as conn:
            if order_id:
                order = fetch_order(conn, customer_id, order_id)
                if order is None:
                    return _json({"error": "Pesanan tidak ditemukan pada akun pelanggan ini."})
                order_id = order["id"]
                row = conn.execute(
                    "SELECT id FROM tickets WHERE order_id = %s AND status = 'open' LIMIT 1", (order_id,)
                ).fetchone()
                if row:
                    return _json({"ticket_id": row[0], "note": "Sudah ada tiket terbuka untuk pesanan ini."})
            row = conn.execute(
                "INSERT INTO tickets (customer_id, order_id, subject) VALUES (%s, %s, %s) RETURNING id",
                (customer_id, order_id or None, subject.strip()[:200]),
            ).fetchone()
        created["ticket_id"] = row[0]
        return _json({"ticket_id": row[0], "status": "open"})

    @tool
    def search_policy(question: str) -> str:
        """Cari kebijakan toko yang berlaku: refund, pengiriman, ongkir, garansi, pembayaran, pembatalan.
        Tulis pertanyaan lengkap dalam bahasa Indonesia."""
        with db.pool.connection() as conn:
            chunks = search_policies(conn, question[:500])
        results = []
        for chunk in chunks:
            code = f"K{chunk['id']}"
            sources[code] = f"{chunk['title']} ({chunk['section']})"
            results.append({"code": code, "policy": sources[code], "content": chunk["content"]})
        return _json(results)

    return [list_orders, get_order, request_refund, create_ticket, search_policy]
