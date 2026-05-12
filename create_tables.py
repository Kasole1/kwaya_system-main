import sqlite3
import os

db_path = r'C:\Users\USER\Desktop\kwaya_system-main\kwaya.db'

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Create mahudhurio_penalties table
cursor.execute('''
    CREATE TABLE IF NOT EXISTS mahudhurio_penalties (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        member_id INTEGER NOT NULL,
        penalty_amount REAL NOT NULL,
        penalty_type TEXT NOT NULL,
        tukio TEXT NOT NULL,
        tarehe_penalty DATE NOT NULL,
        imelipwa INTEGER DEFAULT 0,
        remaining_amount REAL NOT NULL,
        FOREIGN KEY (member_id) REFERENCES wanakwaya(id)
    )
''')

# Create penalty_payments table
cursor.execute('''
    CREATE TABLE IF NOT EXISTS penalty_payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        penalty_id INTEGER NOT NULL,
        member_id INTEGER NOT NULL,
        amount REAL NOT NULL,
        note TEXT,
        receipt_no TEXT UNIQUE,
        tarehe DATE NOT NULL,
        FOREIGN KEY (penalty_id) REFERENCES mahudhurio_penalties(id),
        FOREIGN KEY (member_id) REFERENCES wanakwaya(id)
    )
''')

# Create indexes
cursor.execute('CREATE INDEX IF NOT EXISTS idx_penalties_member ON mahudhurio_penalties(member_id)')
cursor.execute('CREATE INDEX IF NOT EXISTS idx_penalties_unpaid ON mahudhurio_penalties(imelipwa)')
cursor.execute('CREATE INDEX IF NOT EXISTS idx_penalty_payments_receipt ON penalty_payments(receipt_no)')

# Create penalty_settings table
cursor.execute('''
    CREATE TABLE IF NOT EXISTS penalty_settings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tukio TEXT UNIQUE NOT NULL,
        penalty_utoro REAL DEFAULT 20000,
        penalty_kwa_dakika REAL DEFAULT 1000,
        siku_za_kudouble INTEGER DEFAULT 10
    )
''')

# Insert default settings
settings = [
    ('Misa', 20000, 1000, 10),
    ('Mazishi', 20000, 1000, 10),
    ('Harusi', 20000, 1000, 10),
    ('Sherehe', 20000, 1000, 10),
    ('Mashindano', 20000, 1000, 10),
    ('Mazoezi', 10000, 500, 7),
    ('Dominica', 20000, 1000, 10)
]

for setting in settings:
    cursor.execute('''
        INSERT OR IGNORE INTO penalty_settings (tukio, penalty_utoro, penalty_kwa_dakika, siku_za_kudouble)
        VALUES (?, ?, ?, ?)
    ''', setting)

conn.commit()

# Verify
cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('mahudhurio_penalties', 'penalty_payments', 'penalty_settings')")
tables = cursor.fetchall()
print("✅ Tables created:")
for table in tables:
    print(f"   - {table[0]}")

conn.close()
print("\n✅ Done!")
