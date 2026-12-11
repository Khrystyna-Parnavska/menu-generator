import os
from pathlib import Path
import mysql.connector
from backup_db import create_backup
from db_connector import create_connection


def run_migration(pending, cursor, conn):
    for path in pending:
        print(f"Running {path.name} on {os.environ['DB_HOST']}")
        cursor.execute(path.read_text(encoding="utf-8"))

        # consume the result of every statement in the file
        while True:
            if cursor.with_rows:
                cursor.fetchall()
            if not cursor.nextset():
                break

        cursor.execute(
            "INSERT INTO schema_migrations (filename) VALUES (%s)", (path.name,)
        )
        conn.commit()
        print(f"Applied {path.name}")


def find_pending_migrations(cursor):
    cursor.execute("SELECT filename FROM schema_migrations")
    applied = {row[0] for row in cursor.fetchall()}

    folder = Path(__file__).parent / "migrations"
    pending = []
    for path in sorted(folder.glob("*.sql")):
        if path.name in applied:
            continue
        pending.append(path)
    return pending


def main():
    conn = create_connection()
    if not conn:
        print("Failed to connect to the database.")
        return []
        
    cursor = conn.cursor()

    cursor.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                filename VARCHAR(255) PRIMARY KEY,
                applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

    pending = find_pending_migrations(cursor)

    if not pending:
        print("No new migrations.")
        conn.close()
        return
        

    create_backup()          # raises on failure, so migrations never run without a good backup

    run_migration(pending, cursor, conn)

    print("Done")
    conn.close()

if __name__ == "__main__":
    main()