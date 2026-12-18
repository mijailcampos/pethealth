"""Fill an empty database with made-up demo data (no real patient data)."""
from datetime import date, timedelta

from app import db

conn = db.connect()
db.init_db(conn)
if conn.execute("SELECT COUNT(*) FROM pets").fetchone()[0]:
    raise SystemExit("database is not empty; delete pethealth.db to reseed")

today = date.today()
pet_id = conn.execute("INSERT INTO pets (name, species, notes) VALUES ('Rex', 'dog', 'Demo pet')").lastrowid
meds = [
    # name, strength, pills/dose, times, stock, prescription, start, end
    ("Medicine A", "500 mg", 1.25, "07:00,15:00,23:00", 40, 1, today - timedelta(days=30), None),
    ("Medicine B", "100 mg", 0.5, "07:00,19:00", 12, 1, today - timedelta(days=60), None),
    ("Medicine C", "5 mg", 1, "08:00", 6, 0, today - timedelta(days=2), today + timedelta(days=7)),
]
conn.executemany(
    """INSERT INTO medications (pet_id, name, strength, pills_per_dose, times, stock,
       needs_prescription, start_date, end_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
    [(pet_id, n, s, p, t, st, rx, sd.isoformat(), ed.isoformat() if ed else None)
     for n, s, p, t, st, rx, sd, ed in meds],
)
conn.commit()
print(f"seeded {db.db_path()}")
