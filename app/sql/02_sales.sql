-- Sales & billing (feature/sales-billing)
-- Shared with the auth/dashboard module: the dashboard reads `sales`
-- (sale_date, total) for "daily sales".

CREATE TABLE IF NOT EXISTS sales (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_date  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,   -- UTC
    user_id    INTEGER,                                      -- NULL until authentication is integrated
    total      REAL    NOT NULL CHECK (total >= 0)
);

CREATE TABLE IF NOT EXISTS sale_items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_id      INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
    medicine_id  INTEGER NOT NULL REFERENCES medicines(id),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    unit_price   REAL    NOT NULL CHECK (unit_price >= 0),   -- price at the time of sale
    line_total   REAL    NOT NULL CHECK (line_total >= 0)
);

CREATE INDEX IF NOT EXISTS idx_sales_date       ON sales(sale_date);
CREATE INDEX IF NOT EXISTS idx_sale_items_sale  ON sale_items(sale_id);
