import argparse
import gzip
import os
import shutil
import subprocess
from pathlib import Path
from dotenv import load_dotenv
from backup_db import BACKUP_DIR, DB_NAME, create_backup, find_mysqldump, verify_backup


load_dotenv()  # Load environment variables from .env file


def find_mysql() -> str:
    # The mysql client lives in the same folder as mysqldump
    dump = Path(find_mysqldump())
    sibling = dump.with_name("mysql.exe" if os.name == "nt" else "mysql")
    if sibling.exists():
        return str(sibling)
    found = shutil.which("mysql")
    if found:
        return found
    raise RuntimeError("mysql client not found next to mysqldump or on PATH.")


def base_cmd() -> list[str]:
    cmd = [find_mysql()]
    cnf = os.getenv("MYSQL_BACKUP_CNF")

    if not cnf and os.name == "nt":
        raise RuntimeError("MYSQL_BACKUP_CNF is not set, so mysqldump has no credentials.")
    
    if cnf:
        cmd.append(f"--defaults-extra-file={cnf}")  # must come first
    cmd.append("--default-character-set=utf8mb4")
    return cmd


def latest_backup() -> Path:
    files = sorted(BACKUP_DIR.glob(f"{DB_NAME}_*.sql.gz"))
    if not files:
        raise RuntimeError(f"No backups found in {BACKUP_DIR}")
    return files[-1]


def recreate_database() -> None:
    sql = f"DROP DATABASE IF EXISTS `{DB_NAME}`; CREATE DATABASE `{DB_NAME}`;"
    result = subprocess.run(base_cmd() + ["-e", sql], stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Could not recreate database: {result.stderr}")


def import_dump(backup: Path) -> None:
    proc = subprocess.Popen(
        base_cmd() + [DB_NAME],
        stdin=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        with gzip.open(backup, "rb") as src:
            shutil.copyfileobj(src, proc.stdin, length=1024 * 1024)
    except BrokenPipeError:
        pass  # mysql exited early; its error is read below
    finally:
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass

    stderr = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(f"Restore failed: {stderr}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Restore the database from a backup.")
    parser.add_argument("file", nargs="?", help="Backup file (default: newest in backups/)")
    parser.add_argument("--clean", action="store_true",
                        help="Drop and recreate the database first (removes tables not in the backup)")
    parser.add_argument("--yes", action="store_true", help="Skip the confirmation prompt")
    args = parser.parse_args()

    backup = Path(args.file) if args.file else latest_backup()
    if not backup.exists():
        raise SystemExit(f"File not found: {backup}")

    print(f"Backup to restore: {backup}")
    verify_backup(backup, required_tables=())  # raises if corrupt or incomplete

    if not args.yes:
        answer = input(f"This will overwrite data in '{DB_NAME}'. Type the database name to continue: ")
        if answer.strip() != DB_NAME:
            raise SystemExit("Cancelled.")

    print("Taking a safety backup of the current state first...")
    safety = BACKUP_DIR / "pre_restore_safety.sql.gz"
    create_backup(required_tables=(), safety_restore=True)

    if args.clean:
        print("Recreating database...")
        recreate_database()

    print("Restoring...")
    import_dump(backup)
    print("Restore complete.")


if __name__ == "__main__":
    print("CNF:", os.environ.get("MYSQL_BACKUP_CNF"))

    main()