import json
from pathlib import Path

from .reader import read_pdf, classify_page, extract_match_metadata, write_page_inventory
from .tables import (
    extract_distributions, extract_offers, extract_defensive, extract_team_summary,
    extract_phases_of_play,
    extract_lineups,
)
from .physical import extract_physical, PHYSICAL_UNITS
from .evidence import capture_pages
from .validation import (
    validate_distributions,
    validate_zone_distances,
    validate_team_distance,
    validate_offers,
    validate_defensive,
    validate_team_summary,
    validate_match_metadata,
    validate_phases,
    validate_lineups,
)


def extract_report(
    pdf_path: str | Path,
    output_dir: str | Path,
    *,
    left_team: str,
    right_team: str,
    summary_page: int,
    left_page: int,
    right_page: int,
    left_physical_page: int,
    right_physical_page: int,
    left_offers_page: int,
    right_offers_page: int,
) -> Path:
    """Extract match, team, and player data, validate selected facts, and save."""
    pdf_path = Path(pdf_path)
    pages = read_pdf(pdf_path)
    covers = [page for page in pages if classify_page(page)[0] == "match_cover"]
    if len(covers) != 1:
        raise ValueError("Expected exactly one match-report cover.")
    match_metadata = extract_match_metadata(covers[0])
    selected = (
        summary_page, left_page, right_page,
        left_physical_page, right_physical_page,
        left_offers_page, right_offers_page,
    )
    if any(not isinstance(p, int) or isinstance(p, bool) for p in selected):
        raise ValueError("Page numbers must be integers.")
    if any(p < 1 or p > len(pages) for p in selected):
        raise ValueError("A selected page is outside the report.")
    if len(set(selected)) != len(selected):
        raise ValueError("Selected pages must be distinct.")
    if not left_team.strip() or not right_team.strip():
        raise ValueError("Both team names are required.")
    if left_team.strip().casefold() == right_team.strip().casefold():
        raise ValueError("The two teams must be different.")

    distributions = []
    physical = []
    offers = []
    checks = []
    summary = pages[summary_page - 1]
    team_summary = extract_team_summary(summary, left_team, right_team)
    checks.extend(validate_team_summary(team_summary))
    checks.extend(validate_match_metadata(match_metadata, team_summary["records"]))
    phase_pages = [page for page in pages if classify_page(page)[0] == "phases_of_play"]
    if len(phase_pages) != 1:
        raise ValueError("Expected exactly one phases-of-play page.")
    phase_records = extract_phases_of_play(phase_pages[0], left_team, right_team)
    checks.extend(validate_phases(phase_records))
    lineup_pages = [page for page in pages if classify_page(page)[0] == "team_lineups"]
    if len(lineup_pages) != 1:
        raise ValueError("Expected exactly one team-lineups page.")
    lineup_records = extract_lineups(lineup_pages[0], left_team, right_team)
    teams = (
        (left_team, "left", left_page, left_physical_page, left_offers_page),
        (right_team, "right", right_page, right_physical_page, right_offers_page),
    )

    for team, side, distribution_page, physical_page, offers_page in teams:
        team_distributions = extract_distributions(pages[distribution_page - 1], team)
        team_physical = extract_physical(pages[physical_page - 1], team)
        team_offers = extract_offers(pages[offers_page - 1], team)

        checks.extend(validate_distributions(team_distributions, summary, side))
        checks.extend(validate_zone_distances(team_physical))
        checks.append(validate_team_distance(team_physical, summary, side))
        checks.extend(validate_offers(team_offers))

        expected_shirts = sorted(r["shirt_number"] for r in team_distributions)
        for table_type, table_records, table_page in (
            ("physical", team_physical, physical_page),
            ("offers", team_offers, offers_page),
        ):
            extracted_shirts = sorted(r["shirt_number"] for r in table_records)
            checks.append({
                "team": team,
                "statistic": f"{table_type}_player_coverage",
                "expected": expected_shirts,
                "extracted": extracted_shirts,
                "status": "PASS" if expected_shirts == extracted_shirts else "MISMATCH",
                "source": pdf_path.name,
                "distribution_page": distribution_page,
                "page": table_page,
            })

        distributions.extend(team_distributions)
        physical.extend(team_physical)
        offers.extend(team_offers)

    checks.extend(validate_lineups(lineup_records, distributions))
    performance_identities = {(record["team"], record["shirt_number"]) for record in distributions}
    for record in lineup_records:
        record["has_performance_record"] = (record["team"], record["shirt_number"]) in performance_identities

    # Find defensive tables by heading, preserving report order.
    defensive_pages = [
        page for page in pages
        if "Out of Possession" in page["text"]
        and any(word[4] == "Player" for word in page["words"])
    ]

    if len(defensive_pages) != 2:
        raise ValueError("Expected exactly two defensive player tables.")

    defensive = []

    for (team, side), page in zip(
        [(left_team, "left"), (right_team, "right")],
        defensive_pages,
    ):
        team_defensive = extract_defensive(page, team)
        checks.extend(validate_defensive(team_defensive, summary, side))

        reference = [
            record for record in distributions
            if record["team"] == team
        ]
        expected_shirts = sorted(r["shirt_number"] for r in reference)
        extracted_shirts = sorted(
            r["shirt_number"] for r in team_defensive
        )

        checks.append({
            "team": team,
            "statistic": "defensive_player_coverage",
            "expected": expected_shirts,
            "extracted": extracted_shirts,
            "status": (
                "PASS" if expected_shirts == extracted_shirts
                else "MISMATCH"
            ),
            "source": pdf_path.name,
            "distribution_page": reference[0]["page"],
            "page": page["page"],
        })

        defensive.extend(team_defensive)

    failed = [check for check in checks if check["status"] != "PASS"]
    if failed:
        raise ValueError(f"Validation incomplete or failed: {failed}")

    match_context = {
        "match_id": match_metadata["match_id"], "match_date": match_metadata["date"],
        "group": match_metadata["group"], "stage": match_metadata["stage"],
    }
    for records in (distributions, physical, offers, defensive, team_summary["records"], phase_records, lineup_records):
        for record in records:
            record.update(match_context)
    team_summary["in_contest"].update(match_context)

    page_records = capture_pages(pdf_path, output_dir)
    expected_pages = list(range(1, len(pages) + 1))
    actual_pages = [record["page"] for record in page_records]
    checks.append({
        "statistic": "page_capture_coverage", "extracted": actual_pages, "expected": expected_pages,
        "source": pdf_path.name, "status": "PASS" if actual_pages == expected_pages else "MISMATCH",
    })
    missing_images = [record["page"] for record in page_records if not (Path(output_dir) / record["image_path"]).is_file()]
    checks.append({
        "statistic": "page_capture_images", "missing_pages": missing_images,
        "source": pdf_path.name, "status": "PASS" if not missing_images else "MISMATCH",
    })
    if actual_pages != expected_pages or missing_images:
        raise ValueError("Incomplete page evidence capture; report output was not replaced.")
    for record in page_records:
        record.update(match_context)

    result = {
        "schema_version": "2.0",
        "source": pdf_path.name,
        "match_metadata": match_metadata,
        "page_records": page_records,
        "evidence_summary": {
            "captured_pages": len(page_records),
            "searchable_content_pages": sum(record["search_eligible"] for record in page_records),
            "structured_pages": sum(record["structured_support"] == "parser_available" for record in page_records),
            "partially_structured_pages": sum(record["structured_support"] == "partial_parser_available" for record in page_records),
            "raw_evidence_pages": sum(record["structured_support"] == "not_implemented" for record in page_records),
            "table_detection_errors": [record["page"] for record in page_records if record["table_detection_error"]],
            "chart_interpretation": "Visual evidence is preserved; unparsed chart relationships require visual verification.",
        },
        "phase_records": phase_records,
        "lineup_records": lineup_records,
        "phase_units": "%",
        "records": distributions,
        "physical_records": physical,
        "offer_records": offers,
        "defensive_records": defensive,
        "team_summary_records": team_summary["records"],
        "team_summary_units": team_summary["units"],
        "possession_in_contest": team_summary["in_contest"],
        "defensive_units": "count",
        "physical_units": PHYSICAL_UNITS,
        "offer_units": "count",
        "validation_scope": [
            "goals", "passes_attempted", "passes_completed",
            "zone_distance_sum", "physical_player_coverage", "team_distance_total",
            "offer_movement_total", "offers_received_within_total",
            "offers_player_coverage", "tackles_won_within_made",
            "defensive_pressures_total",
            "defensive_pressures_direct",
            "defensive_player_coverage",
            "team_summary_numeric_ranges", "team_summary_percent_ranges",
            "team_summary_passes_completed", "team_summary_shots_on_target",
            "team_summary_direct_pressures", "team_summary_pass_completion_rate",
            "team_summary_possession_total",
            "match_cover_team_identity", "match_cover_score",
            "phase_percentage_range", "phase_category_coverage",
            "lineup_starting_eleven", "lineup_starting_goalkeeper",
            "lineup_active_player_coverage", "lineup_starter_performance_coverage",
            "lineup_player_names",
            "page_capture_coverage", "page_capture_images",
        ],
        "validation": checks,
    }

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{pdf_path.stem}_extraction.json"
    output_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return output_path


def extract_corpus(input_dir: str | Path, output_dir: str | Path) -> dict:
    """Discover the inspected layouts and process every report in a directory."""
    input_dir, output_dir = Path(input_dir), Path(output_dir)
    paths = sorted(input_dir.glob("*.pdf"))
    if not paths:
        raise ValueError("No report PDFs found.")
    reports = []
    for path in paths:
        pages = read_pdf(path)
        families = {}
        for page in pages:
            family = classify_page(page)[0]
            families.setdefault(family, []).append(page)
        required = {"match_cover": 1, "team_summary": 1, "player_distributions": 2,
                    "player_physical": 2, "player_offers": 2}
        for family, count in required.items():
            if len(families.get(family, [])) != count:
                raise ValueError(f"{path.name}: ambiguous {family} pages.")
        match = extract_match_metadata(families["match_cover"][0])
        output = extract_report(
            path, output_dir, left_team=match["left_team"], right_team=match["right_team"],
            summary_page=families["team_summary"][0]["page"],
            left_page=families["player_distributions"][0]["page"],
            right_page=families["player_distributions"][1]["page"],
            left_physical_page=families["player_physical"][0]["page"],
            right_physical_page=families["player_physical"][1]["page"],
            left_offers_page=families["player_offers"][0]["page"],
            right_offers_page=families["player_offers"][1]["page"],
        )
        data = json.loads(output.read_text(encoding="utf-8"))
        reports.append({"source": path.name, "output": output.name, "match_id": match["match_id"],
                        "checks": len(data["validation"]), **data["evidence_summary"]})
    inventory = write_page_inventory(paths, output_dir / "page_inventory.csv")
    return {"reports": reports, "report_count": len(reports),
            "captured_pages": sum(r["captured_pages"] for r in reports),
            "searchable_content_pages": sum(r["searchable_content_pages"] for r in reports),
            "data_checks": sum(r["checks"] for r in reports), "inventory": str(inventory)}
