"""Ukur ketepatan pencarian kebijakan, tanpa memakai kuota model AI.

Jalankan: docker compose run --rm test python -m tests.retrieval_check
"""

import os

import psycopg

from app.policies import search_policies

TOP = 6  # jumlah bagian yang diberikan ke agen

# Pertanyaan sengaja memakai gaya sehari-hari, bukan kata-kata dari dokumen.
CASES = [
    ("berapa hari maksimal buat balikin barang", "pengembalian-dana", "Batas waktu pengajuan"),
    ("kalau barangnya cacat boleh minta uang kembali?", "pengembalian-dana", "Alasan yang diterima"),
    ("perlu kirim foto nggak kalau mau refund", "pengembalian-dana", "Bukti yang diperlukan"),
    ("uang refund kapan masuk rekening", "pengembalian-dana", "Lama pencairan dana"),
    ("siapa yang bayar ongkir kalau barang rusak dikirim balik", "pengembalian-dana", "Ongkos kirim pengembalian"),
    ("kaosnya kekecilan bisa ganti size?", "pengembalian-dana", "Tukar ukuran atau warna"),
    ("habis bayar kapan pesanan saya dikirim", "pengiriman", "Waktu pemrosesan"),
    ("kirim ke Makassar berapa hari", "pengiriman", "Perkiraan lama pengiriman"),
    ("ada free ongkir nggak", "pengiriman", "Ongkos kirim"),
    ("paket saya nggak nyampe nyampe, jangan-jangan hilang", "pengiriman", "Paket terlambat atau hilang"),
    ("saya salah tulis alamat rumah", "pengiriman", "Mengubah alamat"),
    ("bisa kirim ke Malaysia?", "pengiriman", "Pengiriman ke luar negeri"),
    ("garansi keyboard berapa lama", "garansi", "Masa garansi elektronik"),
    ("sepatu ada garansinya?", "garansi", "Produk tanpa garansi"),
    ("earbuds saya kecemplung air, bisa klaim?", "garansi", "Kerusakan yang tidak ditanggung"),
    ("gimana cara klaim garansi mouse", "garansi", "Cara klaim garansi"),
    ("bisa COD?", "pembayaran", "Metode pembayaran"),
    ("bisa bayar pakai paylater atau nyicil", "pembayaran", "Metode pembayaran"),
    ("kalau telat bayar gimana", "pembayaran", "Batas waktu pembayaran"),
    ("ada yang ngaku admin minta kode OTP", "pembayaran", "Keamanan pembayaran"),
    ("mau batalin pesanan dong", "pembatalan", "Syarat pembatalan"),
    ("sudah cancel, duitnya balik kapan", "pembatalan", "Dana pesanan yang dibatalkan"),
]

# Dibuat setelah pencarian disetel dan tidak dipakai untuk menyetel, supaya hasilnya tidak bias.
HELD_OUT = [
    ("udah lewat seminggu masih bisa refund?", "pengembalian-dana", "Batas waktu pengajuan"),
    ("barang yang datang beda sama yang saya pesan", "pengembalian-dana", "Alasan yang diterima"),
    ("dusnya boleh saya buang?", "pengembalian-dana", "Bukti yang diperlukan"),
    ("berapa lama duit refund cair", "pengembalian-dana", "Lama pencairan dana"),
    ("mau tuker warna jaket", "pengembalian-dana", "Tukar ukuran atau warna"),
    ("pesan hari minggu diproses kapan", "pengiriman", "Waktu pemrosesan"),
    ("estimasi sampai Papua", "pengiriman", "Perkiraan lama pengiriman"),
    ("minimal belanja berapa biar ongkirnya gratis", "pengiriman", "Ongkos kirim"),
    ("pindah kos, alamat kirimnya bisa diganti?", "pengiriman", "Mengubah alamat"),
    ("power bank rusak setelah 4 bulan masih dijamin toko?", "garansi", "Masa garansi elektronik"),
    ("wajan ada jaminannya nggak", "garansi", "Produk tanpa garansi"),
    ("bisa bayar pakai gopay atau qris", "pembayaran", "Metode pembayaran"),
    ("ada telepon dari toko minta PIN saya", "pembayaran", "Keamanan pembayaran"),
    ("nggak jadi beli, bisa dibatalkan kalau sudah dikirim?", "pembatalan", "Syarat pembatalan"),
]


def measure(conn: psycopg.Connection, cases: list[tuple], mode: str) -> tuple[str, list[str]]:
    ranks = []
    for question, document, section in cases:
        found = [(r["document"], r["section"]) for r in search_policies(conn, question, 10, mode=mode)]
        ranks.append(found.index((document, section)) + 1 if (document, section) in found else None)
    first, top = (sum(r is not None and r <= k for r in ranks) for k in (1, TOP))
    mrr = sum(1 / r for r in ranks if r) / len(ranks)
    missed = [f"{q!r} -> {s}" for (q, _, s), r in zip(cases, ranks) if r is None or r > TOP]
    return f"peringkat 1: {first}/{len(cases)}, {TOP} besar: {top}/{len(cases)}, MRR {mrr:.2f}", missed


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        for label, cases in (("penyetelan", CASES), ("terpisah", HELD_OUT)):
            print(f"\nPertanyaan {label}")
            for mode in ("text", "vector", "hybrid"):
                summary, missed = measure(conn, cases, mode)
                print(f"  {mode:7} {summary}")
            print("".join(f"    luput (hybrid): {m}\n" for m in missed), end="")


if __name__ == "__main__":
    main()
