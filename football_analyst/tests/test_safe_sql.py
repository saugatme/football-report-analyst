"""Tests for SafeSQL, on the tiny sample database.

Run from the football_analyst folder:
    python -m pytest tests -v
"""

import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "db"))

from create_db import create_database  # noqa: E402
from safe_sql import SafeSQL, UnsafeQueryError  # noqa: E402


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "test.duckdb"
    create_database(path, with_sample=True)
    sql = SafeSQL(path, max_rows=2, timeout_seconds=1)
    yield sql
    sql.close()


# ---------- allowed queries ----------

def test_simple_select(db):
    result = db.run("SELECT team_id, possession_pct FROM team_match_stats ORDER BY team_id")
    assert result["columns"] == ["team_id", "possession_pct"]
    assert result["rows"] == [("ARG", 55.0), ("FRA", 45.0)]


def test_with_select_and_join(db):
    result = db.run("""
        WITH best AS (
            SELECT player_id, line_breaks_completed
            FROM player_match_stats
            ORDER BY line_breaks_completed DESC
            LIMIT 1
        )
        SELECT p.player_name, t.team_name, b.line_breaks_completed
        FROM best b
        JOIN player_match_stats p ON p.player_id = b.player_id
        JOIN teams t ON t.team_id = p.team_id
    """)
    assert result["rows"] == [("Player B", "Argentina", 19)]


def test_join_using(db):
    result = db.run("SELECT team_name, goals FROM team_match_stats JOIN teams USING (team_id) ORDER BY goals")
    assert result["rows"] == [("France", 1), ("Argentina", 2)]


def test_missing_value_is_null(db):
    result = db.run("SELECT attempts_at_goal FROM team_match_stats WHERE team_id = 'ARG'")
    assert result["rows"] == [(None,)]


def test_blocked_word_inside_string_is_fine(db):
    result = db.run("SELECT team_id FROM teams WHERE team_name = 'copy; drop table teams'")
    assert result["rows"] == []


def test_leading_comment_is_fine(db):
    result = db.run("-- goals per team\nSELECT team_id, goals FROM team_match_stats WHERE team_id = 'FRA'")
    assert result["rows"] == [("FRA", 1)]


def test_row_cap(db):
    result = db.run("SELECT player_id FROM player_match_stats")  # 3 rows, cap is 2
    assert len(result["rows"]) == 2
    assert result["truncated"] is True


def test_timeout(db):
    with pytest.raises(TimeoutError):
        db.run("SELECT sum(a.range * b.range % 7) FROM range(1000000) a, range(1000000) b")


# ---------- refused queries ----------

@pytest.mark.parametrize("sql", [
    "",
    "DROP TABLE teams",
    "DELETE FROM teams",
    "INSERT INTO teams VALUES ('BRA', 'Brazil', 'CONMEBOL')",
    "CREATE TABLE x AS SELECT * FROM teams",
    "SELECT 1; SELECT 2",
    "SELECT * FROM teams; DROP TABLE teams",
    "COPY teams TO 'out.csv'",
    "ATTACH 'other.duckdb'",
    "INSTALL httpfs",
    "LOAD httpfs",
    "PRAGMA version",
    "SET enable_external_access = true",
    "SELECT * FROM read_csv('/etc/passwd')",
    "SELECT * FROM read_parquet('https://example.org/x.parquet')",
    "SELECT * FROM '/etc/passwd'",
    "SELECT * FROM glob('*')",
    "SELECT * FROM query('SELECT 1')",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM duckdb_tables()",
    "SELECT * FROM sqlite_master",
    "SELECT * FROM secret_table",
    "SELECT * FROM teams JOIN secret_table USING (team_id)",
    "SELECT * FROM teams WHERE team_id IN (SELECT team_id FROM secret_table)",
    "WITH x AS (SELECT * FROM secret_table) SELECT * FROM x",
    "SELECT * FROM teams UNION ALL SELECT * FROM secret_table",
    "SELECT * FROM other.teams",
    """WITH "/etc/passwd" AS (SELECT 1) SELECT * FROM '/etc/passwd'""",
    "SELECT getenv('HOME')",
    "SELEC * FROM teams",
    "SHOW TABLES",
    "DESCRIBE teams",
    "SUMMARIZE teams",
    "VALUES (1)",
])
def test_refused(db, sql):
    with pytest.raises(UnsafeQueryError):
        db.run(sql)


def test_bad_sql_gives_duckdb_error(db):
    # Wrong column names are not unsafe, just wrong: DuckDB's own error comes back,
    # so the app can show it or ask the LLM to fix the query.
    with pytest.raises(duckdb.Error):
        db.run("SELECT no_such_column FROM teams")


def test_database_is_read_only_even_without_checks(db):
    # Skip our own checks and go straight to DuckDB: it must still refuse.
    with pytest.raises(Exception):
        db.con.execute("DELETE FROM teams")
    with pytest.raises(Exception):
        db.con.execute("SELECT * FROM read_csv('/etc/passwd')")
