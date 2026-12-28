"""Fill the DuckDB database from the extracted match reports.

Reads the JSON files made by the extraction pipeline of the team repo
(https://github.com/saugatme/football-report-analyst) and builds a new database.

Usage:
    python db/load_reports.py path/to/football-report-analyst/data
    python db/load_reports.py path/to/football-report-analyst/data my.duckdb

The data folder must contain processed/*_extraction.json and raw/downloads.json
(the PDF links). The database is replaced only if every report loads.
"""

import json
import re
import sys
from pathlib import Path

import duckdb

from create_db import create_database

# Not printed in the reports. Add a line per team when more groups are loaded;
# a team that is not here gets NULL.
CONFEDERATIONS = {"CIV": "CAF", "CUW": "CONCACAF", "ECU": "CONMEBOL", "GER": "UEFA"}

# 'PMSR-M10-GER-V-CUW-V2.pdf' -> match 10, GER, CUW, version 2
FILE_NAME = re.compile(r"PMSR-M(\d+)-([A-Z]{3})-V-([A-Z]{3})(?:-V(\d+))?\.pdf")

# Fields that say what a record is about. All other fields are statistics.
ID_FIELDS = {"team", "player", "shirt_number", "source", "page",
             "match_id", "match_date", "group", "stage"}

# Player statistics: section of the JSON -> column for its PDF page
PLAYER_SECTIONS = {
    "records": "page_number",
    "offer_records": "offers_page_number",
    "defensive_records": "defensive_page_number",
    "physical_records": "physical_page_number",
}


def statistics(record):
    return {k: v for k, v in record.items() if k not in ID_FIELDS}


def insert(con, table, row):
    """Insert a dict. A statistic without a column makes DuckDB raise an error."""
    columns = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    con.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", list(row.values()))


def load_report(con, report, source_url):
    """Load one extracted report."""
    source = report["source"]
    checks = report["validation"]
    if not checks or any(c["status"] != "PASS" for c in checks):
        raise ValueError(f"{source}: the extraction checks did not all pass.")

    name = FILE_NAME.fullmatch(source)
    if not name:
        raise ValueError(f"{source}: unexpected file name.")
    number, home_id, away_id, version = name.groups()
    match = report["match_metadata"]
    if int(number) != match["match_id"]:
        raise ValueError(f"{source}: match number differs from the report cover.")

    match_id = f"M{match['match_id']:03d}"
    team_ids = {match["left_team"]: home_id, match["right_team"]: away_id}
    origin = {"source_url": source_url, "report_version": f"v{version or 1}"}

    # teams: the same code must always mean the same team
    for team_name, team_id in team_ids.items():
        known = con.execute("SELECT team_name FROM teams WHERE team_id = ?", [team_id]).fetchone()
        if known is None:
            insert(con, "teams", {"team_id": team_id, "team_name": team_name,
                                  "confederation": CONFEDERATIONS.get(team_id)})
        elif known[0] != team_name:
            raise ValueError(f"{source}: {team_id} is {team_name} here but {known[0]} before.")

    contest = report["possession_in_contest"]
    insert(con, "matches", {
        "match_id": match_id,
        "match_date": match["date"],
        "kickoff_local_time": match["kickoff_local_time"],
        "stage": match["stage"],
        "group_name": match["group"],
        "venue": match["venue"],
        "home_team_id": home_id,
        "away_team_id": away_id,
        "home_score": match["left_score"],
        "away_score": match["right_score"],
        "possession_in_contest_pct": contest["value"],
        "page_number": match["page"],
        "possession_in_contest_page_number": contest["page"],
        **origin,
    })

    # team_match_stats: summary page + phases of play page
    teams = {}
    for record in report["team_summary_records"]:
        team_id = team_ids[record["team"]]
        teams[team_id] = {
            "match_id": match_id, "team_id": team_id,
            "opponent_team_id": away_id if team_id == home_id else home_id,
            **statistics(record), "page_number": record["page"], **origin,
        }
    for record in report["phase_records"]:
        row = teams[team_ids[record["team"]]]
        row[record["phase"] + "_pct"] = record["value"]
        row["phases_page_number"] = record["page"]
    if set(teams) != {home_id, away_id}:
        raise ValueError(f"{source}: expected statistics for both teams.")
    for row in teams.values():
        insert(con, "team_match_stats", row)

    # player_match_stats: four statistics pages + the lineup page
    players = {}
    for section, page_column in PLAYER_SECTIONS.items():
        for record in report[section]:
            team_id = team_ids[record["team"]]
            player_id = f"{team_id}-{record['shirt_number']}"
            row = players.setdefault(player_id, {
                "match_id": match_id, "team_id": team_id, "player_id": player_id,
                "player_name": record["player"], "shirt_number": record["shirt_number"],
                **origin,
            })
            if row["player_name"] != record["player"]:
                raise ValueError(f"{source}: two names for {player_id}.")
            row.update(statistics(record))
            row[page_column] = record["page"]
    for record in report["lineup_records"]:
        row = players.get(f"{team_ids[record['team']]}-{record['shirt_number']}")
        if row is None:
            continue  # stayed on the bench: no statistics
        row["position"] = record["position"]
        row["lineup_status"] = record["lineup_status"]
        row["lineup_page_number"] = record["page"]
    for row in players.values():
        insert(con, "player_match_stats", row)


def load_reports(data_dir, db_path="football.duckdb"):
    """Build db_path from every extracted report in data_dir."""
    data_dir, db_path = Path(data_dir), Path(db_path)
    files = sorted((data_dir / "processed").glob("*_extraction.json"))
    if not files:
        raise FileNotFoundError(f"No *_extraction.json files in {data_dir / 'processed'}")
    downloads = json.loads((data_dir / "raw" / "downloads.json").read_text(encoding="utf-8"))

    # Build next to the target, so a failed load never damages a good database.
    temporary = db_path.with_name(db_path.name + ".tmp")
    try:
        create_database(temporary)
        con = duckdb.connect(str(temporary))
        try:
            for file in files:
                report = json.loads(file.read_text(encoding="utf-8"))
                load_report(con, report, downloads[report["source"]]["url"])
            counts = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                      for t in ("teams", "matches", "team_match_stats", "player_match_stats")}
        finally:
            con.close()
        temporary.replace(db_path)
    finally:
        temporary.unlink(missing_ok=True)
    return counts


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    for table, count in load_reports(*sys.argv[1:]).items():
        print(f"{table}: {count} rows")
