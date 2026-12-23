import csv
import hashlib
import json
import re
import unicodedata
from collections.abc import Iterable
from datetime import date, time
from pathlib import Path

import pymupdf


def read_pdf(pdf_path: str | Path) -> list[dict]:
    """Read PDF text and positioned words, preserving page provenance."""
    pdf_path = Path(pdf_path)

    if not pdf_path.is_file():
        raise FileNotFoundError(pdf_path)

    pages = []

    with pymupdf.open(pdf_path) as document:
        for page_number, page in enumerate(document, start=1):
            pages.append({
                "source": pdf_path.name,
                "page": page_number,
                "width": page.rect.width,
                "height": page.rect.height,
                "text": page.get_text(sort=True),
                "words": page.get_text("words", sort=True),
            })

    return pages


def extract_match_metadata(page_data: dict) -> dict:
    """Read the cover's match identity, score, local date/time, and venue."""
    location = f"{page_data['source']}, page {page_data['page']}"
    text = unicodedata.normalize("NFKC", page_data["text"])
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    titles = [i for i, line in enumerate(lines) if line.casefold() == "post match summary report"]
    if len(titles) != 1:
        raise ValueError(f"{location}: expected one match-report cover title.")

    def find(pattern, label):
        matches = []
        for index, line in enumerate(lines):
            match = re.fullmatch(pattern, line, flags=re.IGNORECASE)
            if match:
                matches.append((index, match))
        if len(matches) != 1:
            raise ValueError(f"{location}: expected one {label}; found {len(matches)}.")
        return matches[0]

    _, score = find(r"(.+?)\s+(\d+)\s*[-\u2013\u2014]\s*(\d+)\s+(.+)", "score line")
    _, group = find(r"Group\s+([A-Z])\s*[-\u2013\u2014]\s*Match\s+(\d+)", "group/match line")
    _, date_match = find(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", "date line")
    kickoff_index, kickoff = find(r"(\d{1,2}):(\d{2})\s+Kick\s+Of{1,2}", "kick-off line")
    months = {
        name: number for number, name in enumerate(
            ("january", "february", "march", "april", "may", "june",
             "july", "august", "september", "october", "november", "december"),
            start=1,
        )
    }
    month = months.get(date_match.group(2).casefold())
    if month is None:
        raise ValueError(f"{location}: unknown month in cover date.")
    match_date = date(int(date_match.group(3)), month, int(date_match.group(1)))
    local_time = time(int(kickoff.group(1)), int(kickoff.group(2)))
    venue = " ".join(lines[kickoff_index + 1:titles[0]])
    if not venue:
        raise ValueError(f"{location}: missing venue after kick-off time.")
    match_id = int(group.group(2))
    if match_id < 1:
        raise ValueError(f"{location}: match number must be positive.")

    return {
        "match_id": match_id,
        "group": group.group(1).upper(),
        "stage": "group_stage",
        "date": match_date.isoformat(),
        "kickoff_local_time": local_time.isoformat(timespec="minutes"),
        "venue": venue,
        "left_team": score.group(1), "right_team": score.group(4),
        "left_score": int(score.group(2)), "right_score": int(score.group(3)),
        "source": page_data["source"], "page": page_data["page"],
    }


def classify_page(page_data: dict) -> tuple[str, str]:
    """Classify a page family; parser availability does not imply validation."""
    lines = [" ".join(line.split()) for line in page_data["text"].splitlines() if line.strip()]
    if not lines:
        return "blank", "not_applicable"

    def normalize(text):
        return text.casefold().replace("ofers", "offers").replace("ofering", "offering")

    header = normalize(" ".join(lines[:4]))
    has_player_header = any(word[4] == "Player" for word in page_data.get("words", []))
    if "match summary - teams" in header:
        return "team_lineups", "partial_parser_available"
    supported = (
        ("match summary - key statistics", "team_summary", False),
        ("phases of play", "phases_of_play", False),
        ("in possession - distributions", "player_distributions", True),
        ("in possession - offers & receptions", "player_offers", True),
        ("physical data", "player_physical", True),
        ("out of possession", "player_defensive", True),
    )
    for heading, page_type, needs_player_header in supported:
        if heading in header and (not needs_player_header or has_player_header):
            return page_type, "parser_available"

    first_line = normalize(lines[0])
    dividers = {"in possession", "out of possession", "goalkeeping", "set plays", "physical"}
    if not has_player_header and (first_line in dividers or first_line.startswith("individual data")):
        return "section_divider", "not_applicable"
    if "post match summary report" in normalize(" ".join(lines)):
        return "match_cover", "parser_available"

    unsupported = (
        ("in possession line height & team length", "possession_team_shape"),
        ("defensive line height & team length", "defensive_team_shape"),
        ("line breaks", "line_breaks"),
        ("passing networks", "passing_networks"),
        ("attempts at goal", "attempts_at_goal"),
        ("crosses (open play)", "crosses_open_play"),
        ("offering to receive", "offering_to_receive"),
        ("movement to receive", "movement_to_receive"),
        ("defensive actions", "defensive_actions"),
        ("defensive pressure", "defensive_pressure"),
        ("goalkeeping involvement", "goalkeeping_involvement"),
        ("goalkeeping distribution", "goalkeeping_distribution"),
        ("goal prevention", "goal_prevention"),
        ("aerial control", "aerial_control"),
        ("set plays", "set_plays"),
    )
    for heading, page_type in unsupported:
        if heading in header:
            return page_type, "not_implemented"
    return "unclassified", "not_implemented"


def write_page_inventory(pdf_paths: Iterable[str | Path], output_path: str | Path) -> Path:
    """Write all page families and current parser support to a CSV inventory."""
    paths = sorted(Path(path) for path in pdf_paths)
    output_path = Path(output_path)
    if not paths:
        raise ValueError("No report PDFs supplied; inventory was not written.")

    rows = []
    for path in paths:
        captures = {}
        cache_path = output_path.parent / "page_assets" / path.stem / "capture.json"
        if cache_path.is_file():
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
            if cache.get("source_sha256") == hashlib.sha256(path.read_bytes()).hexdigest():
                captures = {page["page"]: page for page in cache.get("pages", [])}
        for page in read_pdf(path):
            page_type, support = classify_page(page)
            captured = captures.get(page["page"], {})
            lines = [" ".join(line.split()) for line in page["text"].splitlines() if line.strip()]
            rows.append({
                "source": page["source"], "page": page["page"],
                "page_type": page_type, "support": support,
                "preview": " | ".join(lines[:3])[:240],
                "capture_status": captured.get("capture_status", "not_captured"),
                "image_path": captured.get("image_path", ""),
                "detected_tables": len(captured.get("detected_tables", [])),
                "visual_interpretation_pending": support in {"not_implemented", "partial_parser_available"},
            })

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=["source", "page", "page_type", "support", "preview",
                                                   "capture_status", "image_path", "detected_tables", "visual_interpretation_pending"])
        writer.writeheader()
        writer.writerows(rows)
    return output_path
