CREATE TABLE IF NOT EXISTS orders (
    id uuid PRIMARY KEY,
    external_ref text NOT NULL UNIQUE,
    destination text NOT NULL,
    item_count integer NOT NULL CHECK (item_count BETWEEN 1 AND 1000),
    next_dispatch_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS deliveries (
    order_id uuid PRIMARY KEY REFERENCES orders(id),
    status text NOT NULL CHECK (status IN ('assigned', 'in_transit', 'delivered')),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS orders_dispatch_idx ON orders (next_dispatch_at);
