"""Prepare cited, record-based passages for a later search index."""
import copy
import json
import math
import unicodedata
from pathlib import Path


RECORD_SECTIONS = {
    "match_metadata": "Match details",
    "team_summary_records": "Team statistics",
    "records": "Player passing and attacking statistics",
    "physical_records": "Player physical statistics",
    "offer_records": "Player offers and receptions",
    "defensive_records": "Player defensive statistics",
    "lineup_records": "Team lineup",
    "phase_records": "Phases of play",
    "possession_in_contest": "In-contest possession",
}
_IDENTITY_FIELDS = {
    "source", "page", "match_id", "match_date", "date", "group", "stage",
    "team", "player", "shirt_number", "left_team", "right_team",
    "phase", "label", "possession_state", "unit",
}
_LABELS = {
    "xg": "Expected goals (xG)", "total_distance_m": "Total distance",
    "top_speed_kmh": "Top speed", "possession_pct": "Possession",
    "pass_completion_pct": "Pass completion",
    "line_break_completion_pct": "Line-break completion",
    "zone_1_distance_m": "Zone 1 distance (0-7 km/h)",
    "zone_2_distance_m": "Zone 2 distance (7-15 km/h)",
    "zone_3_distance_m": "Zone 3 distance (15-20 km/h)",
    "zone_4_distance_m": "Zone 4 distance (20-25 km/h)",
    "zone_5_distance_m": "Zone 5 distance (25+ km/h)",
    "has_performance_record": "Present in performance table",
    "kickoff_local_time": "Local kick-off time",
}


def _normalize_name(value):
    value = unicodedata.normalize("NFKC", value).replace("\u2019", "'").replace("\u2018", "'")
    return " ".join(value.split()).casefold()


def _display(value):
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise ValueError("Chunks cannot contain non-finite numeric values.")
        return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)
    if not isinstance(value, str):
        raise ValueError("Expected scalar record values in the extracted schema.")
    return value


def _record_units(document, section, record):
    mapping = document.get({
        "team_summary_records": "team_summary_units",
        "physical_records": "physical_units",
    }.get(section, ""), {})
    result = {}
    for field, value in record.items():
        if field in _IDENTITY_FIELDS or isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if section in {"phase_records", "possession_in_contest"} and field == "value":
            unit = record["unit"]
        elif field in mapping:
            unit = mapping[field]
        elif field.endswith("_pct"):
            unit = "%"
        elif field.endswith("_m"):
            unit = "m"
        elif field.endswith("_kmh"):
            unit = "km/h"
        else:
            unit = "count"
        result[field] = unit
    return result


def _page_chunks(document, window=350, overlap=40):
    """Keep raw layout evidence distinct from validated structured records."""
    match = document["match_metadata"]
    chunks = []
    for page in document.get("page_records", []):
        if not page["search_eligible"]:
            continue
        if page["source"] != document["source"] or page["page"] < 1:
            raise ValueError("Invalid page-evidence citation.")
        metadata = {
            "source": page["source"], "page": page["page"],
            "match_id": match["match_id"], "match_date": match["date"],
            "group": match["group"], "stage": match["stage"],
            "left_team": match["left_team"], "right_team": match["right_team"],
            "page_type": page["page_type"], "image_path": page["image_path"],
            "requires_visual_verification": True,
            "structured_support": page["structured_support"],
        }
        prefix = (
            f"Match {match['match_id']}: {match['left_team']} vs {match['right_team']}. "
            f"Date: {match['date']}. Group: {match['group']}.\n"
            f"Page family: {page['page_type'].replace('_', ' ')}.\n"
        )
        citation = f"\nSource: {page['source']}, page {page['page']}."
        words = page["text"].split()
        starts = range(0, len(words), window - overlap) if words else [0]
        for part, start in enumerate(starts):
            body = " ".join(words[start:start + window])
            if not body:
                body = "Visual page evidence; inspect the linked page image."
            chunk_id = json.dumps([page["source"], "page_text", page["page"], part], separators=(",", ":"))
            chunks.append({
                "chunk_id": chunk_id,
                "text": prefix + "Raw page text; numeric associations may require visual verification.\n" + body + citation,
                "metadata": {**metadata, "record_type": "page_text", "part": part},
                "units": {}, "data": {"text": body, "source": page["source"], "page": page["page"]},
            })
            if start + window >= len(words):
                break
        for table in page.get("detected_tables", []):
            rows = table["rows"]
            header = " | ".join(str(value or "").replace("\n", " / ") for value in table.get("header", []))
            for start in range(0, len(rows), 8):
                selected = rows[start:start + 8]
                body = "\n".join(" | ".join(str(value or "").replace("\n", " / ") for value in row) for row in selected)
                chunk_id = json.dumps([page["source"], "layout_table", page["page"], table["table_id"], start], separators=(",", ":"))
                chunks.append({
                    "chunk_id": chunk_id,
                    "text": prefix + "Automatically detected table; header/cell interpretation is unverified.\n" + header + "\n" + body + citation,
                    "metadata": {**metadata, "record_type": "layout_table", "table_id": table["table_id"], "row_start": start, "bbox": table["bbox"]},
                    "units": {}, "data": {"header": table.get("header", []), "rows": selected, "source": page["source"], "page": page["page"]},
                })
    return chunks


def _result_sentence(match: dict) -> str:
    """State the result in words; the cover only prints the two scores."""
    left, right = match["left_team"], match["right_team"]
    left_score, right_score = match["left_score"], match["right_score"]
    if left_score > right_score:
        return f"Result: {left} won {left_score}-{right_score} against {right}; winner: {left}."
    if right_score > left_score:
        return f"Result: {right} won {right_score}-{left_score} against {left}; winner: {right}."
    return f"Result: {left} and {right} drew {left_score}-{right_score}; neither team won."


# Tables stored whole, in addition to one chunk per row: a question such as "who ran the
# most?" needs every row of a table, which separate row chunks rarely all reach the model.
PLAYER_TABLES = ("records", "physical_records", "offer_records", "defensive_records")


def _table_page(rows: list[dict], name: str) -> int:
    pages = {row["page"] for row in rows}
    if len(pages) != 1:
        raise ValueError(f"{name}: one table spans several pages.")
    return pages.pop()


def _column(document, section, rows, field):
    units = _record_units(document, section, rows[0])
    label = _LABELS.get(field, field.replace("_", " ").capitalize())
    unit = units.get(field)
    return f"{label} ({unit})" if unit in {"%", "m", "km/h"} else label


def _table_chunks(document: dict, match_title: str, page_images: dict) -> list[dict]:
    """One chunk per printed table, holding all its rows. Rows keep their printed order;
    nothing is sorted or totalled, so the model still has to read and compare the values."""
    match = document["match_metadata"]
    source = document["source"]
    teams = [match["left_team"], match["right_team"]]
    chunks = []

    def add(section, team, page, title, header, lines, players):
        metadata = {
            "record_type": "table", "table_type": section, "source": source, "page": page,
            "match_id": match["match_id"], "match_date": match["date"], "group": match["group"],
            "stage": match["stage"], "left_team": match["left_team"], "right_team": match["right_team"],
            "evidence_kind": "structured_table", "requires_visual_verification": False, "players": players,
        }
        if team is not None:
            metadata["team"] = team
            metadata["opponent"] = teams[1] if team == teams[0] else teams[0]
        if page in page_images:
            metadata["image_path"] = page_images[page]
        text = "\n".join([match_title, f"Full table: {title}.", header, *lines, f"Source: {source}, page {page}."])
        chunk_id = json.dumps([source, "table", section, team], ensure_ascii=False, separators=(",", ":"))
        # No units: the SQL fact store must not count these values a second time.
        chunks.append({"chunk_id": chunk_id, "text": text, "metadata": metadata, "units": {},
                       "data": {"header": header, "rows": lines, "source": source, "page": page}})

    for section in PLAYER_TABLES:
        for team in teams:
            rows = [row for row in document[section] if row.get("team") == team]
            if not rows:
                continue
            fields = [field for field, value in rows[0].items()
                      if field not in _IDENTITY_FIELDS and isinstance(value, (int, float)) and not isinstance(value, bool)]
            header = "Player (shirt) | " + " | ".join(_column(document, section, rows, field) for field in fields)
            lines = [f"{row['player']} ({row['shirt_number']}) | " + " | ".join(_display(row[field]) for field in fields)
                     for row in rows]
            add(section, team, _table_page(rows, section), f"{RECORD_SECTIONS[section]}, {team}, all players",
                header, lines, [row["player"] for row in rows])

    for team in teams:
        rows = [row for row in document["lineup_records"] if row.get("team") == team]
        if rows:
            lines = [f"{row['player']} ({row['shirt_number']}) | {row['position']} | {row['lineup_status']}"
                     for row in rows]
            add("lineup_records", team, _table_page(rows, "lineup_records"), f"Team lineup, {team}",
                "Player (shirt) | Position (GK goalkeeper, DF defender, MF midfielder, FW forward) | Status",
                lines, [row["player"] for row in rows])

    summary = {row["team"]: row for row in document["team_summary_records"]}
    if set(summary) == set(teams):
        first = summary[teams[0]]
        fields = [field for field, value in first.items()
                  if field not in _IDENTITY_FIELDS and isinstance(value, (int, float)) and not isinstance(value, bool)]
        lines = [f"{_column(document, 'team_summary_records', [first], field)} | "
                 f"{_display(summary[teams[0]][field])} | {_display(summary[teams[1]][field])}" for field in fields]
        contest = document.get("possession_in_contest")
        if contest:
            lines.append(f"In-contest possession (not assigned to either team): {_display(contest['value'])}%")
        add("team_summary_records", None, _table_page(list(summary.values()), "team_summary_records"),
            f"Team statistics, {teams[0]} vs {teams[1]}", f"Statistic | {teams[0]} | {teams[1]}", lines, [])

    phases = {}
    for row in document["phase_records"]:
        phases.setdefault((row["possession_state"], row["label"]), {})[row["team"]] = row["value"]
    if phases:
        lines = [f"{state.replace('_', ' ').capitalize()}: {label} (%) | "
                 f"{_display(values[teams[0]]) if teams[0] in values else '-'} | "
                 f"{_display(values[teams[1]]) if teams[1] in values else '-'}"
                 for (state, label), values in phases.items()]
        add("phase_records", None, _table_page(document["phase_records"], "phase_records"),
            f"Phases of play, {teams[0]} vs {teams[1]}", f"Phase | {teams[0]} | {teams[1]}", lines, [])
    return chunks


def chunk_document(document: dict) -> list[dict]:
    """Use each coherent record as one chunk, preserving raw facts and citation."""
    match = document["match_metadata"]
    if match["source"] != document["source"]:
        raise ValueError("Document and match metadata reference different sources.")
    match_title = (
        f"Match {match['match_id']}: {match['left_team']} vs {match['right_team']}. "
        f"Date: {match['date']}. Group: {match['group']}."
    )
    chunks = []
    seen = set()
    page_images = {page["page"]: page["image_path"] for page in document.get("page_records", [])}
    for section, title in RECORD_SECTIONS.items():
        rows = document[section]
        if section in {"match_metadata", "possession_in_contest"}:
            rows = [rows]
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"Missing records for {section}.")
        for record in rows:
            if record.get("source") != document["source"]:
                raise ValueError(f"{section}: source differs from its document.")
            page = record.get("page")
            if not isinstance(page, int) or isinstance(page, bool) or page < 1:
                raise ValueError(f"{section}: missing or invalid page citation.")
            for field, expected in (
                ("match_id", match["match_id"]), ("match_date", match["date"]),
                ("group", match["group"]), ("stage", match["stage"]),
            ):
                if field in record and record[field] != expected:
                    raise ValueError(f"{section}: inconsistent {field}.")
            metadata = {
                "record_type": section, "source": record["source"], "page": page,
                "match_id": match["match_id"], "match_date": match["date"],
                "group": match["group"], "stage": match["stage"],
                "left_team": match["left_team"], "right_team": match["right_team"],
                "evidence_kind": "structured_record", "requires_visual_verification": False,
            }
            if page in page_images:
                metadata["image_path"] = page_images[page]
            for field in ("team", "player", "shirt_number", "possession_state", "phase", "lineup_status", "position"):
                if field in record:
                    metadata[field] = record[field]
            if "team" in record:
                team = _normalize_name(record["team"])
                if team == _normalize_name(match["left_team"]):
                    metadata["opponent"] = match["right_team"]
                elif team == _normalize_name(match["right_team"]):
                    metadata["opponent"] = match["left_team"]
                else:
                    raise ValueError(f"{section}: team is not part of this match.")

            identity = [record["source"], section, record.get("team"), record.get("shirt_number"),
                        record.get("possession_state"), record.get("phase")]
            chunk_id = json.dumps(identity, ensure_ascii=False, separators=(",", ":"))
            if chunk_id in seen:
                raise ValueError(f"Duplicate record identity in {section}.")
            seen.add(chunk_id)
            units = _record_units(document, section, record)
            lines = [match_title, f"Record type: {title}."]
            if "team" in record:
                lines.append(f"Team: {record['team']}.")
            if "player" in record:
                lines.append(f"Player: {record['player']}; shirt number: {record['shirt_number']}.")
            if section == "phase_records":
                state = record["possession_state"].replace("_", " ")
                lines.append(f"{state.capitalize()}: {record['label']}: {_display(record['value'])}%.")
            elif section == "possession_in_contest":
                lines.append(f"In-contest possession: {_display(record['value'])}%.")
            else:
                for field, value in record.items():
                    if field in _IDENTITY_FIELDS:
                        continue
                    label = _LABELS.get(field, field.replace("_", " ").capitalize())
                    if field == "position":
                        position = {"GK": "goalkeeper", "DF": "defender", "MF": "midfielder", "FW": "forward"}.get(value, value)
                        displayed = f"{position} ({value})"
                    else:
                        displayed = _display(value)
                    unit = units.get(field)
                    lines.append(f"{label}: {displayed}{(' ' + unit) if unit else ''}.")
            if section == "match_metadata":
                lines.append(_result_sentence(record))
            lines.append(f"Source: {record['source']}, page {page}.")
            chunks.append({
                "chunk_id": chunk_id, "text": "\n".join(lines), "metadata": metadata,
                "units": units, "data": copy.deepcopy(record),
            })
    for chunk in _table_chunks(document, match_title, page_images) + _page_chunks(document):
        if chunk["chunk_id"] in seen:
            raise ValueError("Duplicate chunk identity.")
        seen.add(chunk["chunk_id"])
        chunks.append(chunk)
    return chunks


def build_chunks(input_dir: str | Path, output_path: str | Path) -> Path:
    """Create a deterministic JSONL corpus from the extracted report files."""
    paths = sorted(Path(input_dir).glob("*_extraction.json"))
    if not paths:
        raise ValueError("No extracted report JSON files found.")
    output_path = Path(output_path)
    if output_path.resolve() in {path.resolve() for path in paths}:
        raise ValueError("Chunk output cannot overwrite an input report.")
    chunks = []
    seen = set()
    for path in paths:
        document = json.loads(path.read_text(encoding="utf-8"))
        checks = document.get("validation", [])
        if not checks or any(check.get("status") != "PASS" for check in checks):
            raise ValueError(f"{path.name}: input report has failed or incomplete validation.")
        for chunk in chunk_document(document):
            if chunk["chunk_id"] in seen:
                raise ValueError("Duplicate chunk identity across input files.")
            seen.add(chunk["chunk_id"])
            chunks.append(chunk)
    # Serialize before replacing output so malformed input cannot leave a partial corpus.
    content = "".join(json.dumps(chunk, ensure_ascii=False, allow_nan=False) + "\n" for chunk in chunks)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return output_path
