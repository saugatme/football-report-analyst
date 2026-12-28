"""Tests for the report loader.

The first tests use a tiny made-up report. The last one checks every value of
the real reports and needs the data folder of the team repo:
    FOOTBALL_DATA=path/to/football-report-analyst/data python -m pytest tests -v
"""

import copy
import json
import os
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "db"))

from load_reports import ID_FIELDS, PLAYER_SECTIONS, load_reports  # noqa: E402
from safe_sql import SafeSQL  # noqa: E402

PDF = "PMSR-M10-GER-V-CUW-V2.pdf"


def player(team, name, number, page, **stats):
    return {"team": team, "player": name, "shirt_number": number, "source": PDF, "page": page, **stats}


REPORT = {
    "source": PDF,
    "match_metadata": {
        "match_id": 10, "group": "E", "stage": "group_stage", "date": "2026-06-14",
        "kickoff_local_time": "12:00", "venue": "Example Stadium", "left_team": "Germany",
        "right_team": "Curaçao", "left_score": 2, "right_score": 0, "source": PDF, "page": 1,
    },
    "possession_in_contest": {"value": 10.0, "unit": "%", "source": PDF, "page": 3},
    "team_summary_records": [
        {"team": "Germany", "goals": 2, "total_distance_m": 109600.0, "source": PDF, "page": 3},
        {"team": "Curaçao", "goals": 0, "total_distance_m": 101000.0, "source": PDF, "page": 3},
    ],
    "phase_records": [
        {"team": "Germany", "possession_state": "out_of_possession", "phase": "low_block",
         "label": "Low Block", "value": 12.0, "unit": "%", "source": PDF, "page": 4},
    ],
    "records": [player("Germany", "Player A", 7, 43, goals=2)],
    "offer_records": [player("Germany", "Player A", 7, 44, total_offers=30)],
    "defensive_records": [player("Germany", "Player A", 7, 48, tackles_made=1)],
    "physical_records": [player("Germany", "Player A", 7, 51, total_distance_m=9000.5)],
    "lineup_records": [
        player("Germany", "Player A", 7, 2, position="FW", lineup_status="starter", has_performance_record=True),
        player("Germany", "Player B", 8, 2, position="MF", lineup_status="bench", has_performance_record=False),
    ],
    "validation": [{"status": "PASS"}],
}


@pytest.fixture
def report():
    return copy.deepcopy(REPORT)


def load(tmp_path, report):
    for folder in ("processed", "raw"):
        (tmp_path / folder).mkdir(exist_ok=True)
    (tmp_path / "processed" / "one_extraction.json").write_text(json.dumps(report), encoding="utf-8")
    (tmp_path / "raw" / "downloads.json").write_text(json.dumps({PDF: {"url": "https://example.org/x.pdf"}}))
    db_path = tmp_path / "test.duckdb"
    return db_path, load_reports(tmp_path, db_path)


def test_values_ids_and_sources(tmp_path, report):
    db_path, counts = load(tmp_path, report)
    assert counts == {"teams": 2, "matches": 1, "team_match_stats": 2, "player_match_stats": 1}
    sql = SafeSQL(db_path)
    assert sql.run("SELECT match_id, home_team_id, away_team_id, report_version, source_url FROM matches")["rows"] == [
        ("M010", "GER", "CUW", "v2", "https://example.org/x.pdf")]
    assert sql.run("SELECT opponent_team_id, total_distance_m, low_block_pct, phases_page_number "
                   "FROM team_match_stats WHERE team_id = 'GER'")["rows"] == [("CUW", 109600.0, 12.0, 4)]
    assert sql.run("SELECT player_id, goals, total_offers, tackles_made, total_distance_m, position, page_number, "
                   "offers_page_number, defensive_page_number, physical_page_number FROM player_match_stats")["rows"] == [
        ("GER-7", 2, 30, 1, 9000.5, "FW", 43, 44, 48, 51)]
    sql.close()


def test_missing_value_is_null(tmp_path, report):
    db_path, _ = load(tmp_path, report)
    sql = SafeSQL(db_path)
    assert sql.run("SELECT xg FROM team_match_stats WHERE team_id = 'GER'")["rows"] == [(None,)]
    sql.close()


def test_failed_load_keeps_the_old_database(tmp_path, report):
    db_path, _ = load(tmp_path, report)
    before = db_path.read_bytes()

    failed_checks = copy.deepcopy(report)
    failed_checks["validation"] = [{"status": "FAIL"}]
    with pytest.raises(ValueError):
        load(tmp_path, failed_checks)

    unknown_statistic = copy.deepcopy(report)
    unknown_statistic["records"][0]["brand_new_metric"] = 5
    with pytest.raises(duckdb.Error):
        load(tmp_path, unknown_statistic)

    assert db_path.read_bytes() == before
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.skipif("FOOTBALL_DATA" not in os.environ, reason="FOOTBALL_DATA is not set")
def test_every_real_value_is_in_the_database(tmp_path):
    data = Path(os.environ["FOOTBALL_DATA"])
    db_path = tmp_path / "real.duckdb"
    load_reports(data, db_path)
    con = duckdb.connect(str(db_path), read_only=True)

    def rows(table):
        cursor = con.execute(f"SELECT s.*, t.team_name FROM {table} s JOIN teams t USING (team_id)")
        names = [c[0] for c in cursor.description]
        return [dict(zip(names, r)) for r in cursor.fetchall()]

    teams = {(r["match_id"], r["team_name"]): r for r in rows("team_match_stats")}
    players = {(r["match_id"], r["team_name"], r["shirt_number"]): r for r in rows("player_match_stats")}
    checked = 0
    for file in (data / "processed").glob("*_extraction.json"):
        report = json.loads(file.read_text(encoding="utf-8"))
        match_id = f"M{report['match_metadata']['match_id']:03d}"
        for record in report["team_summary_records"]:
            row = teams[match_id, record["team"]]
            assert row["page_number"] == record["page"]
            for field in record.keys() - ID_FIELDS:
                assert row[field] == record[field], (file.name, field)
                checked += 1
        for record in report["phase_records"]:
            row = teams[match_id, record["team"]]
            assert row[record["phase"] + "_pct"] == record["value"]
            assert row["phases_page_number"] == record["page"]
            checked += 1
        for section, page_column in PLAYER_SECTIONS.items():
            for record in report[section]:
                row = players[match_id, record["team"], record["shirt_number"]]
                assert row["player_name"] == record["player"]
                assert row[page_column] == record["page"]
                for field in record.keys() - ID_FIELDS:
                    assert row[field] == record[field], (file.name, field)
                    checked += 1
    con.close()
    print(f"{checked} values checked")
    assert checked > 0
