-- Money is in whole cents. Dates are ISO text (YYYY-MM-DD).

CREATE TABLE store_info (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE customers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE
);

-- One row per variant, for example "T-Shirt, blue, M".
CREATE TABLE products (
    item_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    options TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    available INTEGER NOT NULL CHECK (available IN (0, 1))
);

CREATE TABLE orders (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers (id),
    status TEXT NOT NULL CHECK (status IN ('processing', 'shipped', 'delivered', 'cancelled')),
    address TEXT NOT NULL,
    delivered_on TEXT,
    final_sale INTEGER NOT NULL CHECK (final_sale IN (0, 1)),
    total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
    CHECK ((status = 'delivered') = (delivered_on IS NOT NULL))
);

-- The price is what the customer paid, which can differ from today's price.
CREATE TABLE order_items (
    order_id TEXT NOT NULL REFERENCES orders (id),
    position INTEGER NOT NULL,
    item_id TEXT NOT NULL REFERENCES products (item_id),
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    PRIMARY KEY (order_id, position)
);

-- order_id is the key, so an order can be refunded only once.
CREATE TABLE refunds (
    order_id TEXT PRIMARY KEY REFERENCES orders (id),
    amount_cents INTEGER NOT NULL,
    reason TEXT NOT NULL
);

CREATE TABLE escalations (
    id INTEGER PRIMARY KEY,
    order_id TEXT REFERENCES orders (id),
    reason TEXT NOT NULL
);

CREATE TABLE action_log (
    id INTEGER PRIMARY KEY,
    tool TEXT NOT NULL,
    inputs TEXT NOT NULL,
    ok INTEGER NOT NULL CHECK (ok IN (0, 1)),
    result TEXT NOT NULL
);
