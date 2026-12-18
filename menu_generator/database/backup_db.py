import gzip
import subprocess
from datetime import datetime
from pathlib import Path
import os
import shutil
from db_connector import create_connection
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
cnf_path = BASE_DIR / "mysql_backup.cnf"

DB_NAME = os.getenv('DB_NAME')
BACKUP_DIR = Path("backups")


def find_mysqldump() -> str:
    # 1. Explicit override (set per machine via environment variable)
    env_path = os.environ.get("MYSQLDUMP_PATH")
    if env_path and Path(env_path).exists():
        return env_path

    # 2. On PATH (typical on the Linux server)
    found = shutil.which("mysqldump")
    if found:
        return found

    # 3. Common Windows install locations
    if os.name == "nt":
        candidates = [
            r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe",
            r"C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqldump.exe",
            r"C:\xampp\mysql\bin\mysqldump.exe",
        ]
        for c in candidates:
            if Path(c).exists():
                return c

    raise RuntimeError(
        "mysqldump not found. Install it, add it to PATH, "
        "or set the MYSQLDUMP_PATH environment variable."
    )


def create_backup(required_tables=("Journal",
                                   "Ingredients_categories_map",
                                   "Shopping_list_ingredients",
                                   "Shopping_list",
                                   "User_favorite_recipes",
                                   "Ingredient_restrictions",
                                   "Recipes_ingredients",
                                   "Menu_meals",
                                   "User_restrictions",
                                   "Recipes",
                                   "Recipe_categories",
                                   "Ingredients",
                                   "Ingredient_categories",
                                   "Menus",
                                   "Users",
                                   "Restrictions",
                                   "User_roles",
                                   "Meals",
                                   "Countries",
                                   "Units",
                                   "Data_sources"), safety_restore=False) -> Path:
    BACKUP_DIR.mkdir(exist_ok=True)
    
    if not safety_restore:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    else:
        ts = "_safety"
    sql_file = BACKUP_DIR / f"{DB_NAME}_{ts}.sql"
    gz_file = BACKUP_DIR / f"{DB_NAME}_{ts}.sql.gz"

    cnf = os.getenv("MYSQL_BACKUP_CNF") or str(cnf_path)
    print(cnf)
    if not Path(cnf).is_absolute():
        cnf = str(BASE_DIR / cnf)          # resolve relative values against the script folder
    if not Path(cnf).exists():
        raise RuntimeError(f"mysqldump credentials file not found: {cnf}")

    cmd = [find_mysqldump(), f"--defaults-extra-file={cnf}"]   # must come first
    cmd += [
        "--single-transaction", "--no-tablespaces",
        "--routines", "--triggers", "--events",
        f"--result-file={sql_file}",
        DB_NAME,
    ]

    print(f"Creating backup: {gz_file}")
    result = subprocess.run(cmd, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        sql_file.unlink(missing_ok=True)
        raise RuntimeError(f"mysqldump failed: {result.stderr}")

    # Compress, then remove the plain file
    with open(sql_file, "rb") as src, gzip.open(gz_file, "wb") as dst:
        shutil.copyfileobj(src, dst)
    sql_file.unlink()

    verify_backup(gz_file, required_tables)
    print(f"Backup OK ({gz_file.stat().st_size / 1024:.1f} KB)")
    return gz_file


def verify_backup(path: Path, required_tables) -> None:
    if not path.exists() or path.stat().st_size == 0:
        raise RuntimeError("Backup missing or empty")

    content = ""
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:  # also tests gzip integrity
            content = f.read()
    except (OSError, EOFError) as e:
        raise RuntimeError(f"Backup is corrupt: {e}")

    if "Dump completed" not in content[-500:]:
        raise RuntimeError("Dump did not complete")

    for table in required_tables:
        if f"CREATE TABLE `{table}`" not in content:
            raise RuntimeError(f"Table {table} not found in backup")


if __name__ == "__main__":
    conn = create_connection()
    cursor = conn.cursor()
    cursor.execute("SHOW TABLES")
    tables = [row[0] for row in cursor.fetchall() if isinstance(row, list)]
    cursor.close()
    conn.close()

    create_backup(required_tables=tables, safety_restore=False)