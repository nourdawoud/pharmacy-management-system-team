from datetime import date, timedelta

from app.db import get_connection, init_db


def days_from_now(n):
    return (date.today() + timedelta(days=n)).isoformat()


# name, generic, category, manufacturer, price, qty, min_stock, expiry, batch, description
SAMPLES = [
    ("Panadol 500mg", "Paracetamol", "Painkillers", "GSK", 25.0, 120, 20, days_from_now(540), "B1001", "Pain and fever relief"),
    ("Brufen 400mg", "Ibuprofen", "Painkillers", "Abbott", 42.5, 8, 15, days_from_now(300), "B1002", "Anti-inflammatory"),
    ("Augmentin 1g", "Amoxicillin/Clavulanate", "Antibiotics", "GSK", 130.0, 45, 10, days_from_now(200), "B2001", "Broad-spectrum antibiotic"),
    ("Zithromax 500mg", "Azithromycin", "Antibiotics", "Pfizer", 95.0, 5, 10, days_from_now(20), "B2002", "Near expiry: for testing alerts"),
    ("Claritin 10mg", "Loratadine", "Allergy", "Bayer", 60.0, 70, 15, days_from_now(400), "B3001", "Antihistamine"),
    ("Otrivin Nasal Spray", "Xylometazoline", "Cold & Flu", "GSK", 48.0, 0, 10, days_from_now(150), "B4001", "Out of stock: for testing alerts"),
    ("Vitamin C 1000mg", "Ascorbic acid", "Vitamins", "Eva Pharma", 55.0, 200, 30, days_from_now(700), "B5001", "Immune support"),
    ("Cough Syrup", "Dextromethorphan", "Cold & Flu", "Hikma", 38.0, 25, 10, days_from_now(-15), "B4002", "Already expired: for testing alerts"),
    ("Omeprazole 20mg", "Omeprazole", "Digestive", "Sedico", 70.0, 60, 15, days_from_now(365), "B6001", "Acid reflux"),
    ("Insulin Pen", "Insulin glargine", "Diabetes", "Sanofi", 320.0, 12, 5, days_from_now(90), "B7001", "Store refrigerated"),
]


def seed():
    init_db()
    conn = get_connection()
    try:
        count = conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0]
        if count > 0:
            print(f"medicines table already has {count} rows, skipping seed.")
            return
        conn.executemany(
            """INSERT INTO medicines
               (name, generic_name, category, manufacturer, price, quantity,
                min_stock_level, expiry_date, batch_number, description)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            SAMPLES,
        )
        conn.commit()
        print(f"Inserted {len(SAMPLES)} sample medicines.")
    finally:
        conn.close()


if __name__ == "__main__":
    seed()