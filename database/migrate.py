import os
from pathlib import Path

import mysql.connector
conn = mysql.connector.connect(
            host=os.getenv('DB_HOST'),
            port=os.getenv('DB_PORT'),
            user=os.getenv('DB_USER'),
            password=os.getenv('DB_PASSWORD'),
            database=os.getenv('DB_NAME')
        )
cursor = conn.cursor()


cursor.execute("""
    CREATE TABLE IF NOT EXISTS schema_migrations (
        filename VARCHAR(255) PRIMARY KEY,
        applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
""")
cursor.execute("SELECT filename FROM schema_migrations")
applied = {row[0] for row in cursor.fetchall()}

folder = Path(__file__).parent / "migrations"

for path in sorted(folder.glob("*.sql")):
    if path.name in applied:
        continue

    print(f"Running {path.name} on {os.environ['DB_HOST']}")
    cursor.execute(path.read_text(encoding="utf-8"))
    while True:  # go through every statement in the file
        if cursor.with_rows:
            cursor.fetchall()
        if not cursor.nextset():
            break

    cursor.execute(
        "INSERT INTO schema_migrations (filename) VALUES (%s)", (path.name,)
    )
    conn.commit()

print("Done")
conn.close()

