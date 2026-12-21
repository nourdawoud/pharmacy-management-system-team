CREATE TABLE IF NOT EXISTS sale_details (
    sale_id INTEGER PRIMARY KEY REFERENCES sales(id) ON DELETE CASCADE,
    customer_name TEXT,
    customer_phone TEXT,
    payment_method TEXT NOT NULL DEFAULT 'cash'
        CHECK (payment_method IN ('cash', 'card', 'wallet', 'insurance')),
    subtotal REAL NOT NULL DEFAULT 0 CHECK (subtotal >= 0),
    discount_amount REAL NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    tax_amount REAL NOT NULL DEFAULT 0 CHECK (tax_amount >= 0),
    tax_rate REAL NOT NULL DEFAULT 0 CHECK (tax_rate >= 0 AND tax_rate <= 100)
);
