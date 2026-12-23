import math
import re
import unicodedata

from .tables import TEAM_SUMMARY_UNITS, PHASE_LABELS


def validate_lineups(lineups: list[dict], performance_records: list[dict]) -> list[dict]:
    """Check starting XIs and reconcile roster identities with performance data."""
    teams = set(record["team"] for record in lineups)
    if len(teams) != 2 or teams != {record["team"] for record in performance_records}:
        raise ValueError("Lineups and performance data must cover the same two teams.")
    if len({record["source"] for record in lineups + performance_records}) != 1:
        raise ValueError("Lineups and performance data must use the same PDF.")

    def normalize_name(name):
        name = unicodedata.normalize("NFKC", name).replace("\u2019", "'").replace("\u2018", "'")
        return " ".join(name.split()).casefold()

    checks = []
    for team in dict.fromkeys(record["team"] for record in lineups):
        roster = [record for record in lineups if record["team"] == team]
        active = [record for record in performance_records if record["team"] == team]
        lookup = {record["shirt_number"]: record for record in roster}
        if len(lookup) != len(roster):
            raise ValueError("Duplicate shirt numbers in a team lineup.")
        starters = [record for record in roster if record["lineup_status"] == "starter"]
        active_shirts = {record["shirt_number"] for record in active}
        missing_active = sorted(active_shirts - lookup.keys())
        missing_starters = sorted(record["shirt_number"] for record in starters if record["shirt_number"] not in active_shirts)
        name_mismatches = [
            record["shirt_number"] for record in active
            if record["shirt_number"] in lookup and normalize_name(record["player"]) != normalize_name(lookup[record["shirt_number"]]["player"])
        ]
        for statistic, actual, expected in (
            ("lineup_starting_eleven", len(starters), 11),
            ("lineup_starting_goalkeeper", sum(record["position"] == "GK" for record in starters), 1),
            ("lineup_active_player_coverage", missing_active, []),
            ("lineup_starter_performance_coverage", missing_starters, []),
            ("lineup_player_names", name_mismatches, []),
        ):
            checks.append({
                "team": team, "statistic": statistic, "extracted": actual, "expected": expected,
                "status": "PASS" if actual == expected else "MISMATCH",
                "source": roster[0]["source"], "page": roster[0]["page"],
                "performance_page": active[0]["page"],
            })
    return checks


def validate_phases(records: list[dict]) -> list[dict]:
    """Check category coverage and individual percentages, not section sums."""
    if not records or len({record["team"] for record in records}) != 2:
        raise ValueError("Expected phases for two teams.")
    if len({(record["source"], record["page"]) for record in records}) != 1:
        raise ValueError("Phase records must reference the same source page.")
    checks = []
    for record in records:
        value = record["value"]
        valid = (
            isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and 0 <= value <= 100 and record["unit"] == "%"
        )
        checks.append({
            "team": record["team"], "statistic": "phase_percentage_range",
            "possession_state": record["possession_state"], "phase": record["phase"],
            "extracted": value, "unit": "%", "allowed_range": [0, 100],
            "status": "PASS" if valid else "MISMATCH",
            "source": record["source"], "page": record["page"],
        })
    expected = sorted(
        (state, re.sub(r"[^a-z0-9]+", "_", label.casefold()).strip("_"))
        for state, labels in PHASE_LABELS.items() for label in labels
    )
    for team in dict.fromkeys(record["team"] for record in records):
        team_records = [record for record in records if record["team"] == team]
        actual = sorted((record["possession_state"], record["phase"]) for record in team_records)
        checks.append({
            "team": team, "statistic": "phase_category_coverage",
            "extracted": actual, "expected": expected,
            "status": "PASS" if actual == expected else "MISMATCH",
            "source": team_records[0]["source"], "page": team_records[0]["page"],
        })
    return checks


def validate_match_metadata(metadata: dict, team_records: list[dict]) -> list[dict]:
    """Cross-check cover teams and scores against the ordered team summary."""
    if len(team_records) != 2:
        raise ValueError("Expected left and right team-summary records.")
    if any(record["source"] != metadata["source"] for record in team_records):
        raise ValueError("Cover and team summary must use the same PDF.")

    def normalize_team(name):
        name = unicodedata.normalize("NFKC", name).replace("\u2019", "'").replace("\u2018", "'")
        return " ".join(name.split()).casefold()

    checks = []
    for side, record in zip(("left", "right"), team_records):
        identity_matches = normalize_team(metadata[f"{side}_team"]) == normalize_team(record["team"])
        for statistic, actual, expected, passed in (
            ("match_cover_team_identity", metadata[f"{side}_team"], record["team"], identity_matches),
            ("match_cover_score", metadata[f"{side}_score"], record["goals"],
             metadata[f"{side}_score"] == record["goals"]),
        ):
            checks.append({
                "team": record["team"], "side": side, "statistic": statistic,
                "extracted": actual, "expected": expected,
                "status": "PASS" if passed else "MISMATCH",
                "source": metadata["source"], "page": metadata["page"],
                "summary_page": record["page"],
            })
    return checks


def validate_team_summary(summary: dict) -> list[dict]:
    """Check summary ranges, paired counts, rounded rates, and possession."""
    records = summary["records"]
    contest = summary["in_contest"]
    if len(records) != 2 or len({r["team"] for r in records}) != 2:
        raise ValueError("Expected summary records for two different teams.")
    if any((r["source"], r["page"]) != (contest["source"], contest["page"]) for r in records):
        raise ValueError("All summary values must reference the same source page.")

    checks = []
    for record in records:
        if not TEAM_SUMMARY_UNITS.keys() <= record.keys():
            raise ValueError("Incomplete team-summary record.")
        base = {key: record[key] for key in ("team", "source", "page")}
        invalid = [
            field for field in TEAM_SUMMARY_UNITS
            if not isinstance(record[field], (int, float))
            or isinstance(record[field], bool)
            or not math.isfinite(record[field]) or record[field] < 0
        ]
        checks.append({
            **base, "statistic": "team_summary_numeric_ranges",
            "invalid_fields": invalid, "status": "MISMATCH" if invalid else "PASS",
        })
        invalid_percentages = [
            field for field in ("pass_completion_pct", "possession_pct")
            if not 0 <= record[field] <= 100
        ]
        checks.append({
            **base, "statistic": "team_summary_percent_ranges",
            "invalid_fields": invalid_percentages,
            "status": "MISMATCH" if invalid_percentages else "PASS",
        })
        for statistic, actual, limit in (
            ("team_summary_passes_completed", record["passes_completed"], record["passes_attempted"]),
            ("team_summary_shots_on_target", record["attempts_on_target"], record["attempts_at_goal"]),
            ("team_summary_direct_pressures", record["defensive_pressures_direct"], record["defensive_pressures_total"]),
        ):
            checks.append({
                **base, "statistic": statistic, "extracted": actual,
                "expected": limit, "comparison": "at_most",
                "status": "PASS" if actual <= limit else "MISMATCH",
            })
        attempted, completed = record["passes_attempted"], record["passes_completed"]
        calculated = 100 * completed / attempted if attempted > 0 else (0.0 if completed == 0 else None)
        rate_matches = calculated is not None and abs(record["pass_completion_pct"] - calculated) <= 0.5 + 1e-6
        checks.append({
            **base, "statistic": "team_summary_pass_completion_rate",
            "extracted": record["pass_completion_pct"],
            "expected": round(calculated, 6) if calculated is not None else None,
            "tolerance_percentage_points": 0.5,
            "status": "PASS" if rate_matches else "MISMATCH",
        })

    possession_total = sum(record["possession_pct"] for record in records) + contest["value"]
    possession_matches = (
        math.isfinite(contest["value"]) and 0 <= contest["value"] <= 100
        and abs(possession_total - 100) <= 0.15 + 1e-6
    )
    checks.append({
        "statistic": "team_summary_possession_total",
        "extracted": round(possession_total, 6), "expected": 100,
        "tolerance_percentage_points": 0.15,
        "status": "PASS" if possession_matches else "MISMATCH",
        "source": contest["source"], "page": contest["page"],
    })
    return checks


def validate_distributions(
    records: list[dict],
    summary_page: dict,
    side: str,
) -> list[dict]:
    """Compare one team's player totals with its match summary."""
    if side not in {"left", "right"}:
        raise ValueError("side must be 'left' or 'right'.")

    if not records or len({r["team"] for r in records}) != 1:
        raise ValueError("Provide records for exactly one team.")

    if any(r["source"] != summary_page["source"] for r in records):
        raise ValueError("Player records and summary use different PDFs.")

    text = summary_page["text"]
    if "Match Summary - Key Statistics" not in text:
        raise ValueError("Expected the key-statistics summary page.")

    passes_pattern = (
        r"(\d+)\s*\((\d+)\)\s+Total Passes \(Complete\)"
        r"\s+(\d+)\s*\((\d+)\)"
    )

    checks = {
        "goals": (
            r"(\d+)\s+Goals\s+(\d+)",
            1 if side == "left" else 2,
        ),
        "passes_attempted": (
            passes_pattern,
            1 if side == "left" else 3,
        ),
        "passes_completed": (
            passes_pattern,
            2 if side == "left" else 4,
        ),
    }

    results = []

    for statistic, (pattern, group_number) in checks.items():
        extracted = sum(r[statistic] for r in records)
        match = re.search(pattern, text)
        expected = int(match.group(group_number)) if match else None

        if expected is None:
            status = "NOT_CHECKED"
        else:
            status = "PASS" if extracted == expected else "MISMATCH"

        results.append({
            "team": records[0]["team"],
            "statistic": statistic,
            "extracted": extracted,
            "expected": expected,
            "status": status,
            "source": summary_page["source"],
            "summary_page": summary_page["page"],
        })

    return results


def validate_zone_distances(records: list[dict]) -> list[dict]:
    """Check that five zone distances sum to each player's total."""
    if not records:
        raise ValueError("No physical records supplied.")

    checks = []

    for record in records:
        zone_total = sum(
            record[f"zone_{number}_distance_m"]
            for number in range(1, 6)
        )
        difference = abs(record["total_distance_m"] - zone_total)

        checks.append({
            "team": record["team"],
            "player": record["player"],
            "statistic": "zone_distance_sum",
            "difference_m": round(difference, 3),
            "tolerance_m": 0.3,
            "status": "PASS" if difference <= 0.3 + 1e-6 else "MISMATCH",
            "source": record["source"],
            "page": record["page"],
        })

    return checks


def validate_team_distance(
    records: list[dict],
    summary_page: dict,
    side: str,
) -> dict:
    """Compare player distances with the rounded team summary."""
    if side not in {"left", "right"}:
        raise ValueError("side must be 'left' or 'right'.")

    if not records or len({r["team"] for r in records}) != 1:
        raise ValueError("Provide physical records for exactly one team.")

    if any(r["source"] != summary_page["source"] for r in records):
        raise ValueError("Physical records and summary use different PDFs.")

    if "Match Summary - Key Statistics" not in summary_page["text"]:
        raise ValueError("Expected the key-statistics summary page.")

    pattern = (
        r"(\d+(?:\.\d+)?)\s*km\s+Total Distance Covered"
        r"\s+(\d+(?:\.\d+)?)\s*km"
    )
    match = re.search(pattern, summary_page["text"])

    extracted = sum(r["total_distance_m"] for r in records)
    tolerance = 50 + 0.05 * len(records)
    expected = None
    difference = None
    status = "NOT_CHECKED"

    if match:
        group = 1 if side == "left" else 2
        expected = float(match.group(group)) * 1000
        difference = abs(extracted - expected)
        status = "PASS" if difference <= tolerance + 1e-6 else "MISMATCH"

    return {
        "team": records[0]["team"],
        "statistic": "team_distance_total",
        "extracted": round(extracted, 1),
        "expected": expected,
        "unit": "m",
        "difference_m": round(difference, 3) if difference is not None else None,
        "tolerance_m": round(tolerance, 2),
        "status": status,
        "source": summary_page["source"],
        "summary_page": summary_page["page"],
    }


def validate_offers(records: list[dict]) -> list[dict]:
    """Check movement totals and received-offer bounds for one team."""
    if not records or len({r["team"] for r in records}) != 1:
        raise ValueError("Provide offer records for exactly one team.")
    if len({r["source"] for r in records}) != 1:
        raise ValueError("Offer records must come from one report.")

    fields = (
        "offers_in_front", "offers_in_between", "offers_out_to_in",
        "offers_in_to_out", "offers_in_behind", "offers_no_movement",
    )
    checks = []
    for record in records:
        movement_total = sum(record[field] for field in fields)
        total = record["total_offers"]
        comparisons = (
            ("offer_movement_total", movement_total, "equals", movement_total == total),
            ("offers_received_within_total", record["offers_received"], "at_most",
             record["offers_received"] <= total),
        )
        for statistic, actual, comparison, passed in comparisons:
            checks.append({
                "team": record["team"],
                "player": record["player"],
                "statistic": statistic,
                "extracted": actual,
                "expected": total,
                "comparison": comparison,
                "status": "PASS" if passed else "MISMATCH",
                "source": record["source"],
                "page": record["page"],
            })
    return checks


def validate_defensive(
    records: list[dict],
    summary_page: dict,
    side: str,
) -> list[dict]:
    """Check tackle bounds and team pressure totals."""
    if side not in {"left", "right"}:
        raise ValueError("side must be 'left' or 'right'.")

    if not records or len({r["team"] for r in records}) != 1:
        raise ValueError("Provide defensive records for exactly one team.")

    if any(r["source"] != summary_page["source"] for r in records):
        raise ValueError("Records and summary use different PDFs.")

    if "Match Summary - Key Statistics" not in summary_page["text"]:
        raise ValueError("Expected the key-statistics summary page.")

    checks = []

    for record in records:
        checks.append({
            "team": record["team"],
            "player": record["player"],
            "statistic": "tackles_won_within_made",
            "extracted": record["tackles_won"],
            "expected": record["tackles_made"],
            "comparison": "at_most",
            "status": (
                "PASS"
                if record["tackles_won"] <= record["tackles_made"]
                else "MISMATCH"
            ),
            "source": record["source"],
            "page": record["page"],
        })

    pattern = (
        r"(\d+)\s*\((\d+)\)\s+"
        r"Defensive Pressures Applied \(Direct Pressures\)"
        r"\s+(\d+)\s*\((\d+)\)"
    )
    match = re.search(pattern, summary_page["text"])
    first_group = 1 if side == "left" else 3

    totals = (
        (
            "defensive_pressures_total",
            sum(r["pressing_direct"] + r["pressing_indirect"] for r in records),
            first_group,
        ),
        (
            "defensive_pressures_direct",
            sum(r["pressing_direct"] for r in records),
            first_group + 1,
        ),
    )

    for statistic, extracted, group in totals:
        expected = int(match.group(group)) if match else None
        status = "NOT_CHECKED"
        if expected is not None:
            status = "PASS" if extracted == expected else "MISMATCH"

        checks.append({
            "team": records[0]["team"],
            "statistic": statistic,
            "extracted": extracted,
            "expected": expected,
            "status": status,
            "source": summary_page["source"],
            "summary_page": summary_page["page"],
        })

    return checks
