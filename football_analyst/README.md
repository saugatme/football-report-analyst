# Football Report Analyst: database and SafeSQL

```
db/schema.sql        tables, units and metric definitions (PROVISIONAL)
db/sample_data.sql   tiny made-up data for tests and demos
db/create_db.py      builds the DuckDB file from schema.sql
safe_sql.py          runs LLM-written SQL safely (read-only)
tests/               pytest tests for SafeSQL
```

## Setup

```
pip install duckdb pytest
python db/create_db.py football.duckdb --sample   # drop --sample for an empty DB
python -m pytest tests -v
```

## Schema

Four tables: `teams`, `matches`, `team_match_stats` (one row per team per
match: summary statistics + phases of play) and `player_match_stats` (one row
per player per match: distribution statistics).

**Why wide format** (one column per metric) instead of long format (one row
per entity-metric-value): the LLM can write plain SQL such as
`SELECT team_id, low_block_pct FROM team_match_stats`, with no pivoting and no
need to know metric name strings. It also lets each column have a real type.
The cost is that a new metric means a new column, which is fine while the
metric list is small.

Rules:
- Same IDs everywhere: `team_id` = FIFA code (`ARG`), `match_id` = `M001`,
  `player_id` = team code + shirt number (`ARG-10`).
- Missing values are `NULL`, never 0 (no column has a default).
- Units in names: `_pct` = 0-100, `_km` = kilometres, `_min` = minutes,
  no suffix = count. Definitions are column comments, readable with
  `SELECT table_name, column_name, comment FROM duckdb_columns() WHERE NOT internal`.
- Every stats row has `source_url`, `report_version`, `page_number`.
  Phases of play sit on a different PDF page, so `team_match_stats` also has
  `phases_page_number`.

**Provisional:** the stat columns are a best guess. Check them against real
post-match PDFs and edit `schema.sql`.

## SafeSQL

```python
from safe_sql import SafeSQL, UnsafeQueryError

sql = SafeSQL("football.duckdb", max_rows=1000, timeout_seconds=10)
result = sql.run("SELECT team_id, possession_pct FROM team_match_stats")
result["columns"], result["rows"], result["truncated"]
```

A query runs only if it is one statement, starts with `SELECT` or `WITH`,
reads only the four tables, and has no blocked word (`read_*`, `COPY`,
`ATTACH`, `INSTALL`, `LOAD`, `PRAGMA`, `SET`, `http`, catalog tables, ...).
The database is also opened read-only with file and network access turned off
and locked, so DuckDB itself refuses writes and file reads even if a check
missed something.

`run()` raises `UnsafeQueryError` (refused), `TimeoutError` (too slow) or
`duckdb.Error` (allowed but wrong SQL, e.g. unknown column: useful to send
back to the LLM for a retry).

Known limits: the blocked-word check can refuse a harmless query that uses
one of the words as an identifier (e.g. the `GLOB` operator); the timeout
interrupts the query but does not limit memory.
