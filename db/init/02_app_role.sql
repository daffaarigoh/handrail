-- API memakai akun terbatas: bisa membaca toko dan menulis tiket, refund,
-- serta pesan, tetapi tidak bisa mengubah pesanan atau menghapus data.
\getenv app_password CS_APP_PASSWORD
CREATE ROLE cs_app LOGIN PASSWORD :'app_password';

GRANT SELECT ON ALL TABLES IN SCHEMA public TO cs_app;
GRANT INSERT ON tickets, refund_requests, messages TO cs_app;
GRANT UPDATE (status) ON tickets TO cs_app;
GRANT UPDATE (status, decided_by, decided_at) ON refund_requests TO cs_app;
