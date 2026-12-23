import re
import unicodedata

from .layout import get_player_rows


def extract_lineups(page_data: dict, left_team: str, right_team: str) -> list[dict]:
    """Read the outer roster columns; leave diagrams and event icons untouched."""
    location = f"{page_data['source']}, page {page_data['page']}"
    if "Match Summary - Teams" not in page_data["text"]:
        raise ValueError(f"{location}: expected the team-lineups page.")
    words = page_data["words"]
    titles = [word for word in words if word[4] == "Teams"]
    if len(titles) != 1:
        raise ValueError(f"{location}: expected one Teams title anchor.")

    def clean(text):
        return unicodedata.normalize("NFKC", text).translate(str.maketrans({
            "\u2010": "-", "\u2011": "-", "\u2013": "-", "\u2014": "-",
            "\u2019": "'", "\u2018": "'",
        }))

    def is_name(text):
        text = clean(text)
        return any(char.isalpha() for char in text) and all(
            char.isalpha() or char in "-'." for char in text
        )

    def normalize_name(text):
        return " ".join(clean(text).split()).casefold()

    if normalize_name(left_team) == normalize_name(right_team):
        raise ValueError("Two different teams are required.")
    width = page_data["width"]
    records = []
    seen = set()
    for side, team in (("left", left_team), ("right", right_team)):
        side_words = [
            word for word in words
            if ((word[0] + word[2]) / 2 < width / 3 if side == "left"
                else (word[0] + word[2]) / 2 > 2 * width / 3)
        ]
        starting = [word for word in side_words if word[4] == "STARTING"]
        substitutes = [word for word in side_words if word[4] == "SUBSTITUTES"]
        if len(starting) != 1 or len(substitutes) != 1 or starting[0][3] >= substitutes[0][1]:
            raise ValueError(f"{location}: ambiguous {side} lineup sections.")
        header_words = sorted(
            [word for word in side_words
             if word[1] > titles[0][3] and word[3] < starting[0][1] and is_name(word[4])],
            key=lambda word: word[0],
        )
        printed_team = " ".join(clean(word[4]) for word in header_words)
        if normalize_name(printed_team) != normalize_name(team):
            raise ValueError(f"{location}: {side} lineup team does not match {team!r}.")

        for anchor in sorted(side_words, key=lambda word: (word[1], word[0])):
            position = re.fullmatch(r"(\d{1,2})?(GK|DF|MF|FW)(\d{1,2})?", clean(anchor[4]))
            if not position:
                continue
            row_y = (anchor[1] + anchor[3]) / 2
            if row_y <= starting[0][3] or (position.group(1) and position.group(3)):
                raise ValueError(f"{location}: unexpected position anchor.")
            row = sorted(
                [word for word in side_words if abs((word[1] + word[3]) / 2 - row_y) <= 2],
                key=lambda word: word[0],
            )
            before = [word for word in row if word[2] <= anchor[0] + 0.5]
            after = [word for word in row if word[0] >= anchor[2] - 0.5]
            shirt = position.group(1) or position.group(3)
            if shirt is None:
                numbers = [word[4] for word in (before if side == "left" else after)
                           if re.fullmatch(r"\d{1,2}", word[4])]
                if len(numbers) != 1:
                    raise ValueError(f"{location}: could not isolate a {side} shirt number.")
                shirt = numbers[0]
            name_words = []
            for word in (after if side == "left" else reversed(before)):
                if not is_name(word[4]):
                    break
                name_words.append(clean(word[4]))
            if side == "right":
                name_words.reverse()
            identity = (team, int(shirt))
            if not name_words or int(shirt) < 1 or identity in seen:
                raise ValueError(f"{location}: missing name or duplicate/invalid shirt {shirt}.")
            seen.add(identity)
            records.append({
                "team": team, "player": " ".join(name_words),
                "shirt_number": int(shirt), "position": position.group(2),
                "lineup_status": "starter" if row_y < substitutes[0][1] else "bench",
                "source": page_data["source"], "page": page_data["page"],
            })
    if not records:
        raise ValueError(f"{location}: no lineup players detected.")
    return records


PHASE_LABELS = {
    "in_possession": (
        "Build Up Unopposed", "Build Up Opposed", "Progression", "Final Third",
        "Long Ball", "Attacking Transition", "Counter Attack", "Set Piece",
    ),
    "out_of_possession": (
        "High Press", "Mid Press", "Low Press", "High Block", "Mid Block",
        "Low Block", "Recovery", "Defensive Transition", "Counter-press",
    ),
}


def extract_phases_of_play(page_data: dict, left_team: str, right_team: str) -> list[dict]:
    """Read printed category percentages without assuming a 100% partition."""
    location = f"{page_data['source']}, page {page_data['page']}"
    text = unicodedata.normalize("NFKC", page_data["text"])
    lines = [
        " ".join(line.split()).replace("\u2013", "-").replace("\u2014", "-")
        for line in text.splitlines() if line.strip()
    ]
    headers = [re.fullmatch(r"(.+?)\s+Phases of Play\s+(.+)", line, re.IGNORECASE) for line in lines]
    headers = [match for match in headers if match]
    if len(headers) != 1:
        raise ValueError(f"{location}: expected one phases-of-play team header.")

    def normalize_team(name):
        return " ".join(unicodedata.normalize("NFKC", name).replace("\u2019", "'").replace("\u2018", "'").split()).casefold()

    if normalize_team(left_team) == normalize_team(right_team):
        raise ValueError("Two different teams are required.")
    if tuple(normalize_team(name) for name in headers[0].groups()) != tuple(
        normalize_team(name) for name in (left_team, right_team)
    ):
        raise ValueError(f"{location}: phase-table teams do not match the configured order.")

    section_headers = {"in possession": "in_possession", "out of possession": "out_of_possession"}
    section = None
    sections = []
    seen = set()
    records = []
    for line in lines:
        if line.casefold() in section_headers:
            section = section_headers[line.casefold()]
            sections.append(section)
            continue
        if section is None:
            continue
        match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%\s+(.+?)\s+(\d+(?:\.\d+)?)\s*%", line)
        if not match:
            raise ValueError(f"{location}: unexpected phase row {line!r}.")
        labels = {label.casefold(): label for label in PHASE_LABELS[section]}
        label = labels.get(match.group(2).casefold())
        if label is None:
            raise ValueError(f"{location}: unknown phase {match.group(2)!r}.")
        phase = re.sub(r"[^a-z0-9]+", "_", label.casefold()).strip("_")
        key = (section, phase)
        if key in seen:
            raise ValueError(f"{location}: duplicate phase {label!r}.")
        seen.add(key)
        for team, value in ((left_team, match.group(1)), (right_team, match.group(3))):
            records.append({
                "team": team, "possession_state": section,
                "phase": phase, "label": label, "value": float(value), "unit": "%",
                "source": page_data["source"], "page": page_data["page"],
            })

    expected = {
        (state, re.sub(r"[^a-z0-9]+", "_", label.casefold()).strip("_"))
        for state, labels in PHASE_LABELS.items() for label in labels
    }
    if sections != list(PHASE_LABELS) or seen != expected:
        raise ValueError(f"{location}: missing phases or unexpected section order.")
    return records


DISTRIBUTION_COLUMNS = (
    "passes_attempted", "passes_completed", "pass_completion_pct",
    "switches_of_play", "crosses_attempted", "crosses_completed",
    "line_breaks_attempted", "line_breaks_completed",
    "line_break_completion_pct", "ball_progressions",
    "take_ons", "step_ins", "attempts_at_goal", "goals",
)

OFFERS_COLUMNS = (
    "total_offers",
    "offers_in_front",
    "offers_in_between",
    "offers_out_to_in",
    "offers_in_to_out",
    "offers_in_behind",
    "offers_no_movement",
    "offers_received",
)


def _extract_integer_table(
    page_data: dict,
    team: str,
    columns: tuple[str, ...],
    heading: str,
) -> list[dict]:
    """Parse a known player-table schema containing counts/percentages."""
    location = f"{page_data['source']}, page {page_data['page']}"

    # Some PDFs extract the heading's "Offers" as "Ofers".
    text = page_data["text"].replace("Ofers", "Offers")
    if heading not in text:
        raise ValueError(f"{location}: expected {heading!r}.")

    records = []
    column_count = len(columns)

    for row in get_player_rows(page_data):
        name_words = row[1:-column_count]
        values = [word[4] for word in row[-column_count:]]

        if (
            not name_words
            or any(re.fullmatch(r"\d+%?", w[4]) for w in name_words)
            or not all(re.fullmatch(r"\d+%?", value) for value in values)
        ):
            raise ValueError(
                f"{location}: unexpected row for shirt {row[0][4]}."
            )

        stats = {}
        for column, value in zip(columns, values):
            if column.endswith("_pct") != value.endswith("%"):
                raise ValueError(
                    f"{location}: column alignment issue for {column}."
                )
            stats[column] = int(value.rstrip("%"))

        records.append({
            "player": " ".join(word[4] for word in name_words),
            "shirt_number": int(row[0][4]),
            "team": team,
            **stats,
            "source": page_data["source"],
            "page": page_data["page"],
        })

    return records


TEAM_SUMMARY_UNITS = {
    "goals": "count", "xg": "expected goals",
    "attempts_at_goal": "count", "attempts_on_target": "count",
    "passes_attempted": "count", "passes_completed": "count",
    "pass_completion_pct": "%", "line_breaks_completed": "count",
    "defensive_line_breaks": "count", "receptions_in_final_third": "count",
    "crosses": "count", "ball_progressions": "count",
    "defensive_pressures_total": "count", "defensive_pressures_direct": "count",
    "forced_turnovers": "count", "second_balls": "count",
    "total_distance_m": "m", "zone_4_distance_m": "m", "possession_pct": "%",
}


def extract_team_summary(page_data: dict, left_team: str, right_team: str) -> dict:
    """Extract the inspected summary layout; retain in-contest separately."""
    location = f"{page_data['source']}, page {page_data['page']}"
    if "Match Summary - Key Statistics" not in page_data["text"]:
        raise ValueError(f"{location}: expected the key-statistics summary.")
    if not left_team.strip() or not right_team.strip():
        raise ValueError("Both team names are required.")
    if left_team.strip().casefold() == right_team.strip().casefold():
        raise ValueError("The two teams must be different.")

    lines = [
        " ".join(line.split()).replace("\u2013", "-").replace("\u2014", "-")
        for line in page_data["text"].splitlines() if line.strip()
    ]

    def values_for(pattern, label):
        matches = []
        for line in lines:
            match = re.fullmatch(pattern, line)
            if match:
                matches.append(match.groups())
        if len(matches) != 1:
            raise ValueError(f"{location}: expected one {label!r} row; found {len(matches)}.")
        return matches[0]

    integer = r"(\d+)"
    decimal = r"(\d+(?:\.\d+)?)"
    pair = r"(\d+)\s*\((\d+)\)"
    specs = (
        ("Goals", ("goals",), integer, "int"),
        ("xG (Expected Goals)", ("xg",), decimal, "float"),
        ("Attempts at Goal (On Target)", ("attempts_at_goal", "attempts_on_target"), pair, "int"),
        ("Total Passes (Complete)", ("passes_attempted", "passes_completed"), pair, "int"),
        ("Pass Completion %", ("pass_completion_pct",), decimal + r"\s*%", "float"),
        ("Completed Line Breaks", ("line_breaks_completed",), integer, "int"),
        ("Defensive Line Breaks", ("defensive_line_breaks",), integer, "int"),
        ("Receptions in the Final Third", ("receptions_in_final_third",), integer, "int"),
        ("Crosses", ("crosses",), integer, "int"),
        ("Ball Progressions", ("ball_progressions",), integer, "int"),
        ("Defensive Pressures Applied (Direct Pressures)",
         ("defensive_pressures_total", "defensive_pressures_direct"), pair, "int"),
        ("Forced Turnovers", ("forced_turnovers",), integer, "int"),
        ("Second Balls", ("second_balls",), integer, "int"),
        ("Total Distance Covered", ("total_distance_m",), decimal + r"\s*km", "km"),
        ("Zone 4 - Low Speed Sprinting: 20-25 km/h", ("zone_4_distance_m",), decimal + r"\s*km", "km"),
    )
    records = [
        {"team": team, "source": page_data["source"], "page": page_data["page"]}
        for team in (left_team, right_team)
    ]
    for label, fields, value_pattern, kind in specs:
        groups = values_for(
            value_pattern + r"\s+" + re.escape(label) + r"\s+" + value_pattern,
            label,
        )
        for side, record in enumerate(records):
            offset = side * len(fields)
            for field, raw in zip(fields, groups[offset:offset + len(fields)]):
                value = int(raw) if kind == "int" else float(raw)
                record[field] = round(value * 1000, 1) if kind == "km" else value

    possession = values_for(
        r"Total\s+" + decimal + r"\s*%\s+" + decimal
        + r"\s*%\s+" + decimal + r"\s*%\s+Total",
        "Possession",
    )
    records[0]["possession_pct"] = float(possession[0])
    records[1]["possession_pct"] = float(possession[2])
    return {
        "records": records,
        "in_contest": {
            "value": float(possession[1]), "unit": "%",
            "source": page_data["source"], "page": page_data["page"],
        },
        "units": dict(TEAM_SUMMARY_UNITS),
    }


def extract_distributions(page_data: dict, team: str) -> list[dict]:
    return _extract_integer_table(
        page_data,
        team,
        DISTRIBUTION_COLUMNS,
        "In Possession - Distributions",
    )


def extract_offers(page_data: dict, team: str) -> list[dict]:
    return _extract_integer_table(
        page_data,
        team,
        OFFERS_COLUMNS,
        "In Possession - Offers & Receptions",
    )

DEFENSIVE_COLUMNS = (
    "tackles_made", "tackles_won", "blocks", "interceptions",
    "pressing_direct", "pressing_indirect", "duels_won_aerial",
    "duels_won_physical", "possession_contests_won", "clearances",
    "loose_ball_receptions", "pushing_on", "pushing_on_into_pressing",
    "possession_regains", "possession_interrupted",
)


def extract_defensive(page_data: dict, team: str) -> list[dict]:
    """Parse the inspected out-of-possession player-table layout."""
    location = f"{page_data['source']}, page {page_data['page']}"
    if "Out of Possession" not in page_data["text"]:
        raise ValueError(f"{location}: expected an out-of-possession table.")

    records = []
    count = len(DEFENSIVE_COLUMNS)
    for row in get_player_rows(page_data):
        # A tackles cell such as '15 / 6' stores two counts.
        row_text = " ".join(word[4] for word in row)
        cells = re.sub(r"(\d+)\s*/\s*(\d+)", r"\1 \2", row_text).split()
        name_words = cells[1:-count]
        values = cells[-count:]

        if (
            not name_words
            or any(re.fullmatch(r"\d+", word) for word in name_words)
            or not all(re.fullmatch(r"\d+", value) for value in values)
        ):
            raise ValueError(f"{location}: unexpected defensive row.")

        records.append({
            "player": " ".join(name_words),
            "shirt_number": int(cells[0]),
            "team": team,
            **dict(zip(DEFENSIVE_COLUMNS, map(int, values))),
            "source": page_data["source"],
            "page": page_data["page"],
        })
    return records
