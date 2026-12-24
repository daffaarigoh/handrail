"""Layanan untuk workflow n8n: pesan pelanggan dan keputusan admin.

Semua teks yang dikembalikan sudah aman untuk parse_mode HTML di Telegram.
"""

from html import escape

from . import db
from .agent import AllModelsFailed
from .chat import handle_message
from .config import settings
from .tools import STATUS_LABELS

MAX_ACCOUNTS_PER_DAY = 5

HELP = (
    "Tanyakan apa saja dengan bahasa sehari-hari, misalnya:\n"
    "• Paket saya sudah sampai mana?\n"
    "• {delivered} rusak, bisa refund?\n"
    "• Garansi keyboard berapa lama?\n\n"
    "Ini toko contoh: semua pesanan dan refund hanya simulasi.\n"
    "Perintah: /start lihat pesanan, /reset akun demo baru, /id lihat ID Telegram."
)


def rupiah(amount: int) -> str:
    return f"Rp{amount:,}".replace(",", ".")


def _answer(reply: str, admin_text: str | None = None, refund_id: int | None = None) -> dict:
    has_admin = bool(settings.admin_telegram_id and admin_text)
    return {
        "reply": escape(reply[:4000], quote=False),
        "admin_chat_id": settings.admin_telegram_id if has_admin else None,
        "admin_text": escape(admin_text[:4000], quote=False) if has_admin else None,
        "refund_id": refund_id,
    }


def _account(telegram_id: int) -> int | None:
    with db.pool.connection() as conn:
        row = conn.execute(
            "SELECT customer_id FROM telegram_links WHERE telegram_id = %s ORDER BY id DESC LIMIT 1", (telegram_id,)
        ).fetchone()
    return row[0] if row else None


def _create_account(telegram_id: int, name: str) -> int | None:
    with db.pool.connection() as conn:
        today = conn.execute(
            "SELECT count(*) FROM telegram_links WHERE telegram_id = %s AND created_at > now() - interval '1 day'",
            (telegram_id,),
        ).fetchone()[0]
        if today >= MAX_ACCOUNTS_PER_DAY:
            return None
        return conn.execute("SELECT create_demo_account(%s, %s)", (telegram_id, name)).fetchone()[0]


def _welcome(customer_id: int, name: str) -> str:
    with db.pool.connection() as conn:
        orders = conn.execute(
            """
            SELECT o.id, o.status, string_agg(p.name, ', ' ORDER BY p.name)
            FROM orders o JOIN order_items i ON i.order_id = o.id JOIN products p ON p.id = i.product_id
            WHERE o.customer_id = %s GROUP BY o.id ORDER BY o.id
            """,
            (customer_id,),
        ).fetchall()
    lines = "\n".join(f"• {order_id}: {items}, {STATUS_LABELS[status]}" for order_id, status, items in orders)
    delivered = next((o[0] for o in orders if o[1] == "delivered"), "Pesanan saya")
    return f"Halo {name}! Saya Handrail, asisten toko ini. Ini pesanan contoh milikmu:\n{lines}\n\n{HELP.format(delivered=delivered)}"


def _over_limit(telegram_id: int) -> bool:
    with db.pool.connection() as conn:
        count = conn.execute(
            """
            SELECT count(*) FROM messages m JOIN telegram_links l USING (customer_id)
            WHERE l.telegram_id = %s AND m.role = 'customer' AND m.created_at > now() - interval '1 day'
            """,
            (telegram_id,),
        ).fetchone()[0]
    return count >= settings.daily_message_limit


def answer_message(telegram_id: int, name: str, text: str) -> dict:
    text = text.strip()
    command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
    if command == "/id":
        return _answer(f"ID Telegram kamu: {telegram_id}")
    customer_id = _account(telegram_id)
    if command == "/reset" or customer_id is None:
        customer_id = _create_account(telegram_id, name)
        if customer_id is None:
            return _answer("Batas membuat akun demo hari ini sudah tercapai. Coba lagi besok.")
        if command or not text:
            return _answer(_welcome(customer_id, name))
    if command:
        return _answer(_welcome(customer_id, name))
    if not text:
        return _answer("Maaf, saya baru bisa membaca pesan teks.")
    if len(text) > 2000:
        return _answer("Pesannya terlalu panjang. Tolong ringkas menjadi paling banyak 2.000 karakter.")
    if _over_limit(telegram_id):
        return _answer(f"Batas {settings.daily_message_limit} pesan per hari untuk demo ini sudah tercapai. Coba lagi besok.")

    try:
        result = handle_message(customer_id, text)
    except AllModelsFailed:
        return _answer(
            "Maaf, asisten sedang sibuk. Tolong coba lagi sebentar lagi.",
            "⚠️ Semua model AI gagal atau kena batas pemakaian. Pelanggan diminta mencoba lagi.",
        )
    refund_id = result.created.get("refund_id")
    ticket_id = result.created.get("ticket_id")
    if refund_id or ticket_id:
        return _answer(result.reply, _admin_text(name, refund_id, ticket_id), refund_id)
    return _answer(result.reply)


def _admin_text(name: str, refund_id: int | None, ticket_id: int | None) -> str:
    parts = []
    with db.pool.connection() as conn:
        if refund_id:
            order_id, amount, reason = conn.execute(
                "SELECT order_id, amount_idr, reason FROM refund_requests WHERE id = %s", (refund_id,)
            ).fetchone()
            parts.append(
                f"💰 Refund #{refund_id} menunggu keputusan\nPelanggan: {name}\nPesanan: {order_id}\n"
                f"Jumlah: {rupiah(amount)}\nAlasan: {reason}"
            )
        if ticket_id:
            order_id, subject = conn.execute(
                "SELECT order_id, subject FROM tickets WHERE id = %s", (ticket_id,)
            ).fetchone()
            parts.append(f"🎫 Tiket #{ticket_id}\nPelanggan: {name}\nPesanan: {order_id or '-'}\nMasalah: {subject}")
    return "\n\n".join(parts)


def decide_refund(telegram_id: int, refund_id: int, approve: bool) -> dict:
    """Simpan keputusan admin. Hanya keputusan pertama yang berlaku."""
    nothing = {"admin_text": None, "customer_chat_id": None, "customer_text": None}
    if not settings.admin_telegram_id or str(telegram_id) != settings.admin_telegram_id:
        return {"notice": "Hanya admin yang bisa memutuskan refund.", **nothing}
    status = "approved" if approve else "rejected"
    with db.pool.connection() as conn:
        row = conn.execute(
            """
            UPDATE refund_requests SET status = %s, decided_by = %s, decided_at = now()
            WHERE id = %s AND status = 'pending'
            RETURNING order_id, customer_id, amount_idr
            """,
            (status, f"telegram:{telegram_id}", refund_id),
        ).fetchone()
        if row is None:
            return {"notice": "Refund ini sudah diputuskan atau tidak ditemukan.", **nothing}
        order_id, customer_id, amount = row
        if approve:
            text = (
                f"Kabar baik! Refund untuk pesanan {order_id} sebesar {rupiah(amount)} sudah disetujui admin. "
                "Dana dikembalikan dalam 3 sampai 5 hari kerja."
            )
        else:
            text = f"Mohon maaf, pengajuan refund untuk pesanan {order_id} ditolak admin."
        # Ikut dicatat supaya agen tahu pelanggan sudah diberi kabar.
        conn.execute("INSERT INTO messages (customer_id, role, content) VALUES (%s, 'agent', %s)", (customer_id, text))
        link = conn.execute("SELECT telegram_id FROM telegram_links WHERE customer_id = %s", (customer_id,)).fetchone()
    label = "✅ Disetujui" if approve else "❌ Ditolak"
    return {
        "notice": label,
        "admin_text": f"{label}: refund #{refund_id}, pesanan {order_id}, {rupiah(amount)}",
        "customer_chat_id": link[0] if link else None,
        "customer_text": text if link else None,
    }
