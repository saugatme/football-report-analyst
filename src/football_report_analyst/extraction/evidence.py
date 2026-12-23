"""Capture every PDF page faithfully, including material without a custom parser."""
import hashlib
import json
from pathlib import Path

import pymupdf

from .reader import classify_page


_TABLE_FAMILIES = {
    "line_breaks", "passing_networks", "attempts_at_goal", "crosses_open_play",
    "offering_to_receive", "movement_to_receive", "defensive_actions", "set_plays",
}


def capture_pages(pdf_path: str | Path, output_dir: str | Path, scale: float = 2.0) -> list[dict]:
    """Preserve text, coordinates, native tables, and rendered chart evidence.

    Detected table cells are layout evidence, not independently validated facts.
    Asset paths are relative to output_dir. Cached capture is keyed by PDF bytes.
    """
    pdf_path, output_dir = Path(pdf_path), Path(output_dir)
    if scale <= 0:
        raise ValueError("Render scale must be positive.")
    digest = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    relative_dir = Path("page_assets") / pdf_path.stem
    assets = output_dir / relative_dir
    cache_path = assets / "capture.json"
    if cache_path.is_file():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        if (cached.get("version") == 1 and cached.get("source_sha256") == digest
                and cached.get("scale") == scale
                and all((output_dir / p["image_path"]).is_file() for p in cached.get("pages", []))
                and cached.get("pages")):
            return cached["pages"]

    assets.mkdir(parents=True, exist_ok=True)
    records = []
    with pymupdf.open(pdf_path) as report:
        for page_number, page in enumerate(report, start=1):
            text = page.get_text(sort=True)
            words = [list(word) for word in page.get_text("words", sort=True)]
            family, support = classify_page({"text": text, "words": words})
            image_path = relative_dir / f"page_{page_number:03d}.png"
            page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).save(str(output_dir / image_path))
            blocks = [
                {"bbox": list(block[:4]), "text": block[4], "block_number": block[5]}
                for block in page.get_text("blocks", sort=True) if block[6] == 0
            ]
            images = [
                {"bbox": list(image["bbox"]), "width": image["width"],
                 "height": image["height"], "xref": image.get("xref", 0)}
                for image in page.get_image_info(xrefs=True)
            ]
            tables = []
            table_error = None
            if family in _TABLE_FAMILIES:
                try:
                    finder = page.find_tables()
                    for index, table in enumerate(finder.tables):
                        tables.append({
                            "table_id": index, "bbox": list(table.bbox),
                            "header": list(table.header.names), "rows": table.extract(),
                            "cell_boxes": [list(cell) if cell is not None else None for cell in table.cells],
                            "interpretation_status": "unverified_layout",
                        })
                except Exception as error:
                    # Preserve the page and make detection failures visible.
                    table_error = f"{type(error).__name__}: {error}"
            records.append({
                "source": pdf_path.name, "page": page_number,
                "width": page.rect.width, "height": page.rect.height,
                "page_type": family, "structured_support": support,
                "search_eligible": support != "not_applicable",
                "text": text, "words": words, "text_blocks": blocks,
                "image_path": image_path.as_posix(), "embedded_images": images,
                "detected_tables": tables, "table_detection_error": table_error,
                "capture_status": "text_and_visual_evidence",
            })
    cache = {"version": 1, "source_sha256": digest, "scale": scale, "pages": records}
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    return records
