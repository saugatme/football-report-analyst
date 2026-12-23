def get_player_rows(
    page_data: dict,
    tolerance: float = 3.0,
) -> list[list[tuple]]:
    """Reconstruct single-line player rows in their printed order."""
    location = f"{page_data['source']}, page {page_data['page']}"
    words = page_data["words"]

    headers = [w for w in words if w[4] == "Player"]
    if len(headers) != 1:
        raise ValueError(f"{location}: expected one Player header.")

    header = headers[0]
    anchors = sorted(
        [
            w for w in words
            if w[4].isdigit()
            and w[2] < header[0]
            and w[1] > header[3]
        ],
        key=lambda w: w[1],
    )

    if not anchors:
        raise ValueError(f"{location}: no player rows detected.")

    shirts = [int(w[4]) for w in anchors]
    if len(shirts) != len(set(shirts)):
        raise ValueError(f"{location}: duplicate shirt numbers.")

    rows = []

    for anchor in anchors:
        row_y = (anchor[1] + anchor[3]) / 2
        row = sorted(
            [
                w for w in words
                if abs((w[1] + w[3]) / 2 - row_y) <= tolerance
            ],
            key=lambda w: w[0],
        )

        if row[0] != anchor:
            raise ValueError(f"{location}: unexpected row alignment.")

        rows.append(row)

    return rows
