-- API memakai akun terbatas: bisa membaca toko dan menulis tiket, refund,
-- serta pesan, tetapi tidak bisa mengubah pesanan atau menghapus data.
\getenv app_password APP_DB_PASSWORD
CREATE ROLE handrail_app LOGIN PASSWORD :'app_password';

GRANT SELECT ON ALL TABLES IN SCHEMA public TO handrail_app;
GRANT INSERT ON tickets, refund_requests, messages TO handrail_app;
GRANT UPDATE (status) ON tickets TO handrail_app;
GRANT UPDATE (status, decided_by, decided_at) ON refund_requests TO handrail_app;
