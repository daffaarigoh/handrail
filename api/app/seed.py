"""Isi database dengan data toko buatan.

Semua tanggal dihitung mundur dari waktu pengisian, supaya skenario seperti
"diterima 3 hari lalu" tetap benar. Pakai --reset untuk mengisi ulang.
"""

import os
import random
import sys
from datetime import datetime, timedelta, timezone

import psycopg

FIRST_ORDER = 1001
ORDER_COUNT = 200
CUSTOMER_COUNT = 40

FIRST_NAMES = ["Andi", "Budi", "Citra", "Dewi", "Eko", "Fitri", "Galih", "Hana", "Indra", "Joko"]
LAST_NAMES = ["Pratama", "Lestari", "Saputra", "Wulandari"]
COURIERS = ["Kirim Cepat", "Paket Nusantara", "Antar Aja Dulu"]
PRODUCTS = [
    ("Kaos Polos Hitam", "pakaian", 89_000), ("Kemeja Flanel", "pakaian", 189_000),
    ("Jaket Hoodie", "pakaian", 249_000), ("Celana Chino", "pakaian", 219_000),
    ("Sepatu Lari", "sepatu", 459_000), ("Sandal Gunung", "sepatu", 179_000),
    ("Earbuds Bluetooth", "elektronik", 329_000), ("Power Bank 10.000 mAh", "elektronik", 199_000),
    ("Keyboard Mekanik", "elektronik", 549_000), ("Mouse Nirkabel", "elektronik", 149_000),
    ("Botol Minum 1 Liter", "rumah tangga", 79_000), ("Lampu Meja LED", "rumah tangga", 139_000),
    ("Wajan Anti Lengket", "rumah tangga", 169_000), ("Sabun Wajah", "perawatan", 45_000),
    ("Sunscreen SPF 50", "perawatan", 69_000),
]

# Skenario tetap untuk demo dan pengujian: pesanan -> (pelanggan, status, umur hari sejak
# diterima/dikirim/dipesan sesuai statusnya).
SCENARIOS = {
    "A-1024": (1, "delivered", 3),    # masih dalam batas refund
    "A-1025": (1, "delivered", 12),   # sudah lewat batas refund
    "A-1026": (1, "shipped", 2),
    "A-1027": (1, "processing", 1),
    "A-1028": (1, "cancelled", 5),
    "A-1029": (2, "delivered", 2),    # milik pelanggan lain
}


def build(now: datetime) -> dict[str, list[tuple]]:
    rng = random.Random(42)
    names = [f"{first} {last}" for last in LAST_NAMES for first in FIRST_NAMES]
    customers = [(i, names[i - 1], now - timedelta(days=400 - i)) for i in range(1, CUSTOMER_COUNT + 1)]
    products = [(i, *p) for i, p in enumerate(PRODUCTS, 1)]
    orders, items = [], []

    for n in range(FIRST_ORDER, FIRST_ORDER + ORDER_COUNT):
        order_id = f"A-{n}"
        customer, status, age = SCENARIOS.get(order_id) or (
            rng.randint(3, CUSTOMER_COUNT),
            *rng.choices(
                [("delivered", rng.randint(1, 120)), ("shipped", rng.randint(0, 4)),
                 ("processing", rng.randint(0, 2)), ("cancelled", rng.randint(1, 120))],
                weights=[70, 14, 8, 8],
            )[0],
        )
        last_event = now - timedelta(days=age, hours=rng.randint(1, 8))
        ordered = shipped = delivered = None
        if status == "delivered":
            delivered = last_event
            shipped = delivered - timedelta(days=rng.randint(1, 5))
            ordered = shipped - timedelta(hours=rng.randint(4, 40))
        elif status == "shipped":
            shipped = last_event
            ordered = shipped - timedelta(hours=rng.randint(4, 40))
        else:
            ordered = last_event
        courier = rng.choice(COURIERS) if shipped else None
        tracking = f"TRK{n}{rng.randint(10_000, 99_999)}" if shipped else None
        orders.append((order_id, customer, status, courier, tracking, ordered, shipped, delivered))
        for product in rng.sample(products, rng.choices([1, 2, 3], [6, 3, 1])[0]):
            items.append((order_id, product[0], rng.choices([1, 2], [8, 2])[0], product[3]))

    return {"customers": customers, "products": products, "orders": orders, "order_items": items}


COLUMNS = {
    "customers": "id, name, created_at",
    "products": "id, name, category, price_idr",
    "orders": "id, customer_id, status, courier, tracking_no, ordered_at, shipped_at, delivered_at",
    "order_items": "order_id, product_id, quantity, unit_price_idr",
}


def main() -> None:
    with psycopg.connect(os.environ["ADMIN_DATABASE_URL"]) as conn:
        if "--reset" in sys.argv:
            conn.execute(
                "TRUNCATE customers, products, orders, order_items, tickets, refund_requests, messages, telegram_links "
                "RESTART IDENTITY"
            )
        elif conn.execute("SELECT EXISTS (SELECT 1 FROM orders)").fetchone()[0]:
            print("Data sudah ada, tidak ada yang diubah.")
            return
        data = build(datetime.now(timezone.utc))
        with conn.cursor() as cur:
            for table, rows in data.items():
                marks = ", ".join(["%s"] * len(rows[0]))
                cur.executemany(f"INSERT INTO {table} ({COLUMNS[table]}) VALUES ({marks})", rows)
        print(", ".join(f"{table}: {len(rows)}" for table, rows in data.items()))


if __name__ == "__main__":
    main()
