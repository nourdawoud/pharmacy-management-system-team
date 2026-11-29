CREATE TABLE IF NOT EXISTS suppliers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    phone       TEXT,
    email       TEXT,
    address     TEXT,
    is_active   INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS purchases (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id     INTEGER NOT NULL REFERENCES suppliers(id),
    medicine_id     INTEGER NOT NULL REFERENCES medicines(id),
    quantity        INTEGER NOT NULL CHECK (quantity > 0),
    unit_price      REAL    NOT NULL CHECK (unit_price >= 0),
    total_cost      REAL    NOT NULL CHECK (total_cost >= 0),
    arrived         INTEGER NOT NULL DEFAULT 1 CHECK (arrived IN (0, 1)),
    stock_updated   INTEGER NOT NULL DEFAULT 0 CHECK (stock_updated IN (0, 1)),
    purchased_at    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    arrived_at      TEXT
);

CREATE INDEX IF NOT EXISTS idx_purchases_supplier_id ON purchases(supplier_id);
CREATE INDEX IF NOT EXISTS idx_purchases_medicine_id ON purchases(medicine_id);
