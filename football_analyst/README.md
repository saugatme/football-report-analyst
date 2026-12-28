# Football Report Analyst: database, loader and SafeSQL

```
db/schema.sql        tables, units and metric definitions
db/sample_data.sql   tiny made-up data for tests and demos
db/create_db.py      builds an empty (or sample) DuckDB file from schema.sql
db/load_reports.py   fills the database from the extracted match reports
safe_sql.py          runs LLM-written SQL safely (read-only)
tests/               pytest tests for the loader and SafeSQL
```

## Setup

```
pip install duckdb pytest
git clone https://github.com/saugatme/football-report-analyst
python db/load_reports.py football-report-analyst/data football.duckdb
python -m pytest tests -v
```

`python db/create_db.py demo.duckdb --sample` builds a tiny made-up database instead.

## Loader

`load_reports.py` reads `processed/*_extraction.json` and `raw/downloads.json`
from the team repo's `data` folder. It rebuilds the whole database each time and
replaces the old file only if every report loads. It stops if a report failed
its extraction checks or has a statistic with no column in `schema.sql`.

- Metric names and units are the same as in the JSON. Only IDs change: team
  codes and the report version come from the PDF file name, and match 9 becomes `M009`.
- `confederation` is not in the reports. It comes from a small table at the top
  of `load_reports.py`; add teams there when more groups are loaded.
- Substitutes who did not play have no row in `player_match_stats`.
- To check every value of the real reports:
  `FOOTBALL_DATA=football-report-analyst/data python -m pytest tests -v`

## Schema

Four tables: `teams`, `matches`, `team_match_stats` (one row per team per
match: summary statistics + phases of play) and `player_match_stats` (one row
per player per match: distribution, offers, defensive and physical statistics).

**Why wide format** (one column per metric) instead of long format (one row
per entity-metric-value): the LLM can write plain SQL such as
`SELECT team_id, low_block_pct FROM team_match_stats`, with no pivoting and no
need to know metric name strings. It also lets each column have a real type.
The cost is that a new metric means a new column, which is fine while the
metric list is small.

Rules:
- Same IDs everywhere: `team_id` = FIFA code (`ARG`), `match_id` = `M009`,
  `player_id` = team code + shirt number (`GER-7`).
- Missing values are `NULL`, never 0 (no column has a default).
- Units in names: `_pct` = 0-100, `_m` = metres, `_kmh` = km/h,
  no suffix = count. Definitions are column comments, readable with
  `SELECT table_name, column_name, comment FROM duckdb_columns() WHERE NOT internal`.
- Every stats row has `source_url`, `report_version`, `page_number`.
  Statistics from another PDF page have their own column, e.g.
  `phases_page_number` or `physical_page_number`.

**Not in the database:** fouls, cards, offsides, minutes played, corners, and team
line breaks attempted. The extraction does not produce them as structured
statistics. Corners and attempted line breaks are printed in the PDFs, so they
can be added if the extraction starts parsing those pages.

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
