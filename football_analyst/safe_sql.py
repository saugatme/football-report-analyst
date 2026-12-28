"""SafeSQL: run LLM-generated SQL on the football database, read-only.

A query is allowed only if:
  1. it is exactly one statement, and that statement is a SELECT
     (WITH ... SELECT counts as a SELECT),
  2. it only reads the allowed tables,
  3. it uses no blocked word (file, network, extension and catalog functions).

On top of these checks, DuckDB itself is opened read-only with file and
network access switched off, so even a query that slipped through the checks
could not write or read files. Results are capped in rows and in time.

Example:
    sql = SafeSQL("football.duckdb")
    result = sql.run("SELECT team_id, possession_pct FROM team_match_stats")
    print(result["columns"], result["rows"])
"""

import json
import re
import threading

import duckdb

ALLOWED_TABLES = {"matches", "teams", "player_match_stats", "team_match_stats"}

# Any of these words (outside of string literals) makes the query invalid.
# Words ending in "_" match as a prefix, e.g. "read_" blocks read_csv, read_json, ...
BLOCKED_WORDS = [
    # write / schema changes (also refused by the SELECT-only check)
    "insert", "update", "delete", "merge", "create", "drop", "alter", "truncate",
    # files, network, extensions, other databases
    "copy", "export", "import", "attach", "detach", "install", "load",
    "read_", "glob", "parquet_", "sniff_csv", "httpfs", "http", "s3", "getenv",
    # settings and running SQL given as text
    "pragma", "set", "reset", "call", "query", "query_table", "checkpoint",
    # catalog / system tables
    "information_schema", "pg_", "sqlite_", "duckdb_",
]


class UnsafeQueryError(Exception):
    """The query was refused before it ran."""


class SafeSQL:
    def __init__(self, db_path, max_rows=1000, timeout_seconds=10):
        self.max_rows = max_rows
        self.timeout_seconds = timeout_seconds
        self.con = duckdb.connect(
            str(db_path),
            read_only=True,
            config={
                "enable_external_access": False,       # no files, no network
                "autoinstall_known_extensions": False,
                "autoload_known_extensions": False,
                "lock_configuration": True,            # SQL cannot change these
            },
        )

    def check(self, sql):
        """Raise UnsafeQueryError if the query is not allowed."""
        if not sql or not sql.strip():
            raise UnsafeQueryError("Empty query.")

        # 1. exactly one SELECT statement (parsed by DuckDB itself)
        try:
            statements = self.con.extract_statements(sql)
        except duckdb.Error as e:
            raise UnsafeQueryError(f"SQL does not parse: {e}")
        if len(statements) != 1:
            raise UnsafeQueryError("Only one statement is allowed.")
        if statements[0].type != duckdb.StatementType.SELECT:
            raise UnsafeQueryError("Only SELECT queries are allowed.")

        # Lower-case copy without string literals and comments, so a player
        # called 'Load' in a WHERE clause does not count as a blocked word.
        text = sql.lower()
        text = re.sub(r"'(?:[^']|'')*'", "''", text)   # 'strings'
        text = re.sub(r"--[^\n]*", " ", text)          # -- comments
        text = re.sub(r"/\*.*?\*/", " ", text, flags=re.DOTALL)  # /* comments */

        # DuckDB also calls SHOW, DESCRIBE, SUMMARIZE and VALUES "SELECT",
        # so check the first word too.
        if not re.match(r"[\s(]*(select|with)\b", text):
            raise UnsafeQueryError("Query must start with SELECT or WITH.")

        # 2. blocked words
        for word in BLOCKED_WORDS:
            pattern = r"\b" + re.escape(word) + ("" if word.endswith("_") else r"\b")
            if re.search(pattern, text):
                raise UnsafeQueryError(f"Blocked word in query: {word}")

        # 3. only allowed tables (also catches FROM 'some_file.csv')
        bad = self._table_names(sql) - ALLOWED_TABLES
        if bad:
            raise UnsafeQueryError(f"Table(s) not allowed: {', '.join(sorted(bad))}")

    def _table_names(self, sql):
        """Tables the query reads, taken from DuckDB's own parse tree.

        duckdb.get_table_names() is not used because it fails on JOIN ... USING.
        """
        tree = json.loads(self.con.execute("SELECT json_serialize_sql(?)", [sql]).fetchone()[0])
        if tree["error"]:
            raise UnsafeQueryError(f"SQL cannot be checked: {tree.get('error_message')}")

        tables, ctes = set(), set()
        todo = [tree["statements"]]
        while todo:
            node = todo.pop()
            if isinstance(node, list):
                todo.extend(node)
            elif isinstance(node, dict):
                if node.get("type") == "BASE_TABLE":
                    parts = [node.get("catalog_name"), node.get("schema_name"), node["table_name"]]
                    tables.add(".".join(p for p in parts if p).lower())
                if "cte_map" in node:
                    ctes.update(entry["key"].lower() for entry in node["cte_map"]["map"])
                todo.extend(node.values())
        # Names defined by WITH are not tables. Only plain names count, so a
        # file path can never pass as one.
        return tables - {c for c in ctes if re.fullmatch(r"[a-z_][a-z0-9_]*", c)}

    def run(self, sql):
        """Check and run the query. Returns columns, rows and a truncated flag.

        Raises UnsafeQueryError (refused), TimeoutError (too slow) or
        duckdb.Error (valid but wrong SQL, e.g. an unknown column).
        """
        self.check(sql)

        # Stop the query if it runs longer than timeout_seconds.
        timer = threading.Timer(self.timeout_seconds, self.con.interrupt)
        timer.start()
        try:
            cursor = self.con.execute(sql)
            rows = cursor.fetchmany(self.max_rows + 1)
            columns = [c[0] for c in cursor.description]
        except duckdb.InterruptException:
            raise TimeoutError(f"Query took longer than {self.timeout_seconds} s.")
        finally:
            timer.cancel()

        truncated = len(rows) > self.max_rows
        return {"columns": columns, "rows": rows[: self.max_rows], "truncated": truncated}

    def close(self):
        self.con.close()
