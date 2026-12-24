-- Aman dijalankan ulang pada database yang sudah ada.
ALTER TABLE customers DROP COLUMN IF EXISTS telegram_id;

-- Tautan terbaru menentukan akun yang dipakai seorang pengguna Telegram.
CREATE TABLE IF NOT EXISTS telegram_links (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    telegram_id bigint NOT NULL,
    customer_id integer NOT NULL UNIQUE REFERENCES customers (id),
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS telegram_links_user_idx ON telegram_links (telegram_id, id DESC);
GRANT SELECT ON telegram_links TO handrail_app;

CREATE SEQUENCE IF NOT EXISTS demo_customer_seq START 1001;
CREATE SEQUENCE IF NOT EXISTS demo_order_seq START 5001;

-- Buat akun demo pribadi dengan empat pesanan yang tanggalnya selalu segar.
-- SECURITY DEFINER: API bisa membuat akun demo lewat fungsi ini, tetapi tetap
-- tidak bisa menulis langsung ke tabel pelanggan dan pesanan.
CREATE OR REPLACE FUNCTION create_demo_account(p_telegram_id bigint, p_name text) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_customer integer := nextval('demo_customer_seq');
    v_order    text;
    v_item     record;
BEGIN
    INSERT INTO customers (id, name) VALUES (v_customer, left(p_name, 100));
    INSERT INTO telegram_links (telegram_id, customer_id) VALUES (p_telegram_id, v_customer);
    FOR v_item IN
        SELECT * FROM (VALUES
            (1, 'delivered',  3,    'Keyboard Mekanik'),
            (2, 'delivered',  12,   'Sepatu Lari'),
            (3, 'shipped',    2,    'Earbuds Bluetooth'),
            (4, 'processing', NULL, 'Jaket Hoodie')
        ) AS s (nr, status, age, product) ORDER BY nr
    LOOP
        v_order := 'A-' || nextval('demo_order_seq');
        INSERT INTO orders (id, customer_id, status, courier, tracking_no, ordered_at, shipped_at, delivered_at)
        VALUES (
            v_order, v_customer, v_item.status,
            CASE WHEN v_item.age IS NOT NULL THEN 'Kirim Cepat' END,
            CASE WHEN v_item.age IS NOT NULL THEN 'TRK-' || v_order END,
            now() - make_interval(days => COALESCE(v_item.age + 4, 1)),
            CASE WHEN v_item.age IS NOT NULL
                 THEN now() - make_interval(days => v_item.age + CASE v_item.status WHEN 'delivered' THEN 2 ELSE 0 END) END,
            CASE WHEN v_item.status = 'delivered' THEN now() - make_interval(days => v_item.age) END
        );
        INSERT INTO order_items (order_id, product_id, quantity, unit_price_idr)
        SELECT v_order, id, 1, price_idr FROM products WHERE name = v_item.product;
    END LOOP;
    RETURN v_customer;
END $$;
REVOKE ALL ON FUNCTION create_demo_account FROM PUBLIC;
GRANT EXECUTE ON FUNCTION create_demo_account TO handrail_app;
