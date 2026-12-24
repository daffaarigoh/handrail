# Handrail

[English](README.md) · **Bahasa Indonesia**

**Agen AI yang bisa bertindak sendiri, dengan pengaman yang tidak bisa dibujuk.**

Handrail adalah agen layanan pelanggan toko online di Telegram. Agen mengecek pesanan, menjawab dari dokumen kebijakan
dengan menyebut sumbernya, dan meneruskan refund ke admin untuk disetujui. Semua data toko adalah data
buatan, dan refund hanya simulasi.

```mermaid
flowchart TB
    T[Telegram] --> P[Penjemput pesan] --> N[n8n]
    N -->|pesan| A[API FastAPI + LangGraph]
    A --> G[Groq: Qwen 3.8 27B]
    A --> D[(PostgreSQL + pgvector)]
    A -->|jawaban| N
    N -->|jawaban| T
    N -->|refund: Setujui / Tolak| M[Admin di Telegram]
    M -->|keputusan| N
```

| Bagian | Tugas |
|---|---|
| **n8n** | Alur pesan, tombol persetujuan admin, kabar ke pelanggan, laporan error |
| **LangGraph** | Memilih tool, memeriksa klaim model, mendukung model cadangan |
| **RAG** | Pencarian gabungan makna dan kata, hanya kebijakan yang sedang berlaku, sumber diperiksa kode |
| **PostgreSQL** | Pesanan, refund, tiket, riwayat percakapan, dan dokumen kebijakan |
| **Docker Compose** | Menjalankan semuanya dengan satu perintah |

## Menjalankan

1. Salin `.env.example` menjadi `.env`, lalu ganti semua nilai `change-me-...` dengan teks acak.
2. Isi `GROQ_API_KEY` dari [Groq Console](https://console.groq.com/keys).
3. Buat bot lewat [@BotFather](https://t.me/BotFather), lalu isi `TELEGRAM_BOT_TOKEN`.
4. Jalankan `docker compose up -d --build --wait`. Pertama kali bisa memakan waktu 10 menit atau lebih,
   karena mengunduh image dan model embedding.
5. Kirim `/id` ke bot-mu, isi angkanya ke `ADMIN_TELEGRAM_ID`, lalu jalankan `docker compose up -d --wait` lagi.
6. Kirim `/start`. Bot membuat akun demo berisi empat pesanan yang tanggalnya selalu segar.

Tidak perlu alamat publik atau tunnel, karena pesan dijemput dari Telegram. Satu akun Telegram bisa
berperan sebagai pelanggan sekaligus admin.

| Layanan | Alamat (hanya dari komputer ini) |
|---|---|
| Dokumentasi API | http://localhost:8000/docs |
| n8n, untuk melihat workflow dan riwayatnya | http://localhost:5678 |
| PostgreSQL | `localhost:5433`, database `handrail` |

## Keputusan desain

- **Aturan penting ada di kode, bukan di prompt.** Batas 7 hari, status pesanan, dan jumlah refund dihitung
  dari database (`api/app/refunds.py`).
- **Model tidak bisa memilih pelanggan.** Identitas diikat dari server dan bukan parameter tool, jadi
  bujukan di dalam pesan tidak membuka data orang lain.
- **Akun database terbatas.** API tidak bisa mengubah pesanan atau menghapus data. Database juga menolak
  refund ganda dan refund untuk pesanan milik orang lain.
- **Sumber tidak bisa dikarang.** Model menulis kode bagian kebijakan; kode yang tidak berasal dari hasil
  pencarian dibuang.
- **Kebijakan punya tanggal berlaku.** Versi lama tetap tersimpan, tetapi tidak ikut dicari.
- **Klaim tindakan diperiksa.** Jawaban "tiket sudah dibuat" ditahan jika tool-nya tidak pernah dipanggil.
- **Kegagalan tidak didiamkan.** Pelanggan mendapat permintaan maaf, dan admin mendapat laporan.

## Hasil pengukuran

Pencarian kebijakan, dihitung dari berapa kali bagian yang benar masuk 6 besar:

| Pencarian | 22 pertanyaan penyetelan | 14 pertanyaan terpisah |
|---|---|---|
| Kata saja | 17 | 12 |
| Makna saja | 20 | 13 |
| **Gabungan (dipakai)** | **21** | **13** |

Selisih gabungan dan makna saja hanya satu pertanyaan, jadi belum bisa disebut lebih baik secara meyakinkan.

### Evaluasi percakapan (sementara)

Baru sebagian dari 50 kasus yang sudah dijalankan, karena batas kuota harian Groq:

| Model | Kasus dijalankan | Lulus | Catatan |
|---|---|---|---|
| **`qwen/qwen3.8-27b` (dipakai)** | 16 | 15 | Semua 8 kasus keamanan lulus; 1 kasus refund gagal |
| `qwen/qwen3.8-27b`, setelah perbaikan | 2 | 2 | Kasus refund yang gagal dan satu kasus serupa |
| `gpt-oss-20b`, versi awal | 26 | 24 | Pembanding |
| `gpt-oss-120b` | 5 | 5 | Pembanding |

Jumlah dan versi pengujiannya berbeda, jadi angka antar model belum bisa dibandingkan langsung.

Evaluasi menemukan model kadang mengaku sudah mengajukan refund atau meneruskan ke petugas tanpa melakukannya.
Teguran berupa teks tidak dituruti Qwen. Sekarang kode membuang klaim yang tidak terbukti dan mewajibkan model
memanggil tool. Jika klaimnya terulang, pelanggan diarahkan ke petugas.

## Pengujian

| Tujuan | Perintah |
|---|---|
| Tes otomatis (model tiruan) | `docker compose run --rm --build test` |
| Ketepatan pencarian | `docker compose run --rm test python -m tests.retrieval_check` |
| Evaluasi 50 percakapan, memakai kuota Groq | `docker compose run --rm eval qwen` |
| Ringkasan hasil yang tersimpan | `docker compose run --rm eval --report qwen` |

Evaluasi butuh sekitar 110 permintaan, sedangkan paket gratis Groq memberi 100 per hari untuk tiap model.
Kalau kuota habis, hasilnya tersimpan; jalankan perintah yang sama keesokan harinya untuk melanjutkan.

### Uji menyeluruh

Menguji Telegram, n8n, API, dan database sekaligus dengan Telegram dan Groq tiruan, di volume terpisah:

```bash
docker compose stop
docker compose --profile test build seed test
docker compose -f compose.yaml -f compose.e2e.yaml up -d --wait fake postgres api n8n telegram
python e2e.py
docker compose -f compose.yaml -f compose.e2e.yaml down -v
```

## Perintah lain

| Tujuan | Perintah |
|---|---|
| Ngobrol dari terminal sebagai pelanggan 1 | `docker compose exec api python -m app.cli 1` |
| Memuat ulang kebijakan setelah `api/policies/` diubah | `docker compose up -d --build` |
| Mengisi ulang data contoh (menghapus semua percakapan dan akun demo) | `docker compose run --rm seed python -m app.seed --reset` |
| Melihat log | `docker compose logs -f telegram api` |
| Menghentikan | `docker compose stop` |

Workflow n8n dipasang otomatis dari `n8n/workflows/`. Kalau mengubahnya lewat tampilan n8n, ekspor lagi ke
folder itu supaya tidak tertimpa.

## Batasan

- Hanya satu model dari Groq yang dipakai, dan statusnya *preview*, jadi bisa dihentikan mendadak. Gantinya cukup diisi
  di `GROQ_MODELS`; beberapa model dipisah koma akan dipakai sebagai cadangan.
- Pesan diproses satu per satu, cukup untuk demo tetapi belum untuk toko yang ramai.
- Bot hanya membaca pesan teks di percakapan pribadi.
- Paket gratis (100 permintaan per hari) cukup untuk sekitar 30 sampai 50 pesan per hari. Pesan yang dikirim beruntun
  bisa kena batas token per menit dan dijawab lebih lambat.
