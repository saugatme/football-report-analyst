"""Create the DuckDB database from schema.sql.

Usage:
    python db/create_db.py                    # creates football.duckdb
    python db/create_db.py my.duckdb          # choose the file name
    python db/create_db.py my.duckdb --sample # also load the tiny sample data
"""

import sys
from pathlib import Path

import duckdb

DB_DIR = Path(__file__).parent


def create_database(db_path, with_sample=False):
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()  # start from an empty database every time

    con = duckdb.connect(str(db_path))
    con.execute((DB_DIR / "schema.sql").read_text(encoding="utf-8"))
    if with_sample:
        con.execute((DB_DIR / "sample_data.sql").read_text(encoding="utf-8"))
    con.close()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--sample"]
    path = args[0] if args else "football.duckdb"
    create_database(path, with_sample="--sample" in sys.argv)
    print(f"Created {path}")
