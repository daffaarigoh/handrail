-- Dijalankan sekali oleh PostgreSQL saat volume database masih kosong.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE customers (
    id          integer PRIMARY KEY,
    name        text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE products (
    id        integer PRIMARY KEY,
    name      text NOT NULL,
    category  text NOT NULL,
    price_idr integer NOT NULL CHECK (price_idr > 0)
);

CREATE TABLE orders (
    id           text PRIMARY KEY,
    customer_id  integer NOT NULL REFERENCES customers (id),
    status       text NOT NULL CHECK (status IN ('processing', 'shipped', 'delivered', 'cancelled')),
    courier      text,
    tracking_no  text UNIQUE,
    ordered_at   timestamptz NOT NULL,
    shipped_at   timestamptz,
    delivered_at timestamptz,
    UNIQUE (id, customer_id),
    CHECK ((status IN ('shipped', 'delivered')) = (shipped_at IS NOT NULL)),
    CHECK ((status = 'delivered') = (delivered_at IS NOT NULL)),
    CHECK (shipped_at >= ordered_at),
    CHECK (delivered_at >= shipped_at)
);
CREATE INDEX orders_customer_idx ON orders (customer_id, ordered_at DESC);

CREATE TABLE order_items (
    order_id       text NOT NULL REFERENCES orders (id),
    product_id     integer NOT NULL REFERENCES products (id),
    quantity       integer NOT NULL CHECK (quantity > 0),
    unit_price_idr integer NOT NULL CHECK (unit_price_idr > 0),
    PRIMARY KEY (order_id, product_id)
);

-- Kunci asing (order_id, customer_id) membuat database sendiri menolak
-- tiket atau refund untuk pesanan milik pelanggan lain.
CREATE TABLE tickets (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES customers (id),
    order_id    text,
    subject     text NOT NULL,
    status      text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    created_at  timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (order_id, customer_id) REFERENCES orders (id, customer_id)
);

CREATE TABLE refund_requests (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id    text NOT NULL,
    customer_id integer NOT NULL,
    reason      text NOT NULL,
    amount_idr  integer NOT NULL CHECK (amount_idr > 0),
    status      text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    decided_by  text,
    decided_at  timestamptz,
    created_at  timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (order_id, customer_id) REFERENCES orders (id, customer_id),
    CHECK ((status = 'pending') = (decided_at IS NULL)),
    CHECK ((decided_at IS NULL) = (decided_by IS NULL))
);
-- Satu pesanan hanya boleh punya satu refund yang menunggu atau disetujui.
CREATE UNIQUE INDEX refund_one_active_idx ON refund_requests (order_id) WHERE status <> 'rejected';

CREATE TABLE messages (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id   integer NOT NULL REFERENCES customers (id),
    role          text NOT NULL CHECK (role IN ('customer', 'agent')),
    content       text NOT NULL,
    model         text,
    input_tokens  integer,
    output_tokens integer,
    latency_ms    integer,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX messages_customer_idx ON messages (customer_id, created_at DESC);
