"""Download the starter reports: uv run python scripts/download_data.py."""

import csv
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import Request, urlopen

import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"


def inspect_pdf(path: Path) -> int:
    """Reject error pages and unreadable PDFs before accepting a download."""
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise ValueError(f"Not a PDF: {path.name}")
    with pdfplumber.open(path) as report:
        if not report.pages:
            raise ValueError(f"Empty report: {path.name}")
        return len(report.pages)


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    receipt = RAW / "downloads.json"
    records = json.loads(receipt.read_text()) if receipt.exists() else {}
    failures = 0
    with (ROOT / "data" / "sources.csv").open(encoding="utf-8", newline="") as manifest:
        for source in csv.DictReader(manifest):
            destination = RAW / source["filename"]
            temporary = destination.with_suffix(".pdf.part")
            try:
                downloaded = not destination.exists()
                if downloaded:
                    request = Request(
                        source["url"], headers={"User-Agent": "FootballReportAnalyst/0.1"}
                    )
                    with urlopen(request, timeout=90) as response:
                        payload = response.read()
                    temporary.write_bytes(payload)
                    pages = inspect_pdf(temporary)
                    temporary.replace(destination)
                else:
                    pages = inspect_pdf(destination)
                digest = hashlib.sha256(destination.read_bytes()).hexdigest()
                previous = records.get(source["filename"], {})
                records[source["filename"]] = {
                    **source,
                    "sha256": digest,
                    "pages": pages,
                    "bytes": destination.stat().st_size,
                    "downloaded_at_utc": (
                        datetime.now(UTC).isoformat()
                        if downloaded
                        else previous.get("downloaded_at_utc")
                    ),
                    "verified_at_utc": datetime.now(UTC).isoformat(),
                }
                receipt.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
                print(
                    f"{'Downloaded' if downloaded else 'Verified'} {destination.name}: {pages} pages"
                )
            except Exception as error:
                failures += 1
                print(f"Failed {source['filename']}: {error}", file=sys.stderr)
            finally:
                temporary.unlink(missing_ok=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
