CREATE TABLE IF NOT EXISTS medicines (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL,
    barcode         TEXT    UNIQUE,
    generic_name    TEXT,
    category        TEXT    NOT NULL,
    manufacturer    TEXT,
    price           REAL    NOT NULL CHECK (price >= 0),
    quantity        INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    reorder_level   INTEGER NOT NULL DEFAULT 10 CHECK (reorder_level >= 0),
    expiry_date     TEXT,                       -- 'YYYY-MM-DD'
    batch_number    TEXT,
    description     TEXT,
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at      TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_medicines_name     ON medicines(name);
CREATE INDEX IF NOT EXISTS idx_medicines_category ON medicines(category);