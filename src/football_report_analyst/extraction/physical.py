import math
import re

from .layout import get_player_rows


PHYSICAL_UNITS = {
    "total_distance_m": "m",
    "zone_1_distance_m": "m",
    "zone_2_distance_m": "m",
    "zone_3_distance_m": "m",
    "zone_4_distance_m": "m",
    "zone_5_distance_m": "m",
    "high_speed_runs": "count",
    "sprints": "count",
    "top_speed_kmh": "km/h",
}


def extract_physical(page_data: dict, team: str) -> list[dict]:
    """Parse the inspected nine-column physical-data layout."""
    location = f"{page_data['source']}, page {page_data['page']}"

    if "Physical Data" not in page_data["text"]:
        raise ValueError(f"{location}: not a physical-data page.")

    records = []
    column_count = len(PHYSICAL_UNITS)
    number_pattern = r"\d+(?:\.\d+)?"

    for row in get_player_rows(page_data):
        name_words = row[1:-column_count]
        values = [w[4] for w in row[-column_count:]]

        if (
            not name_words
            or any(re.fullmatch(number_pattern, w[4]) for w in name_words)
            or not all(re.fullmatch(number_pattern, v) for v in values)
        ):
            raise ValueError(f"{location}: unexpected physical-data row.")

        stats = {}
        for (field, unit), raw_value in zip(PHYSICAL_UNITS.items(), values):
            value = float(raw_value)
            if not math.isfinite(value):
                raise ValueError(f"{location}: non-finite {field}.")

            if unit == "count":
                if not value.is_integer():
                    raise ValueError(f"{location}: fractional {field}.")
                value = int(value)

            stats[field] = value

        records.append({
            "player": " ".join(w[4] for w in name_words),
            "shirt_number": int(row[0][4]),
            "team": team,
            **stats,
            "source": page_data["source"],
            "page": page_data["page"],
        })

    return records
