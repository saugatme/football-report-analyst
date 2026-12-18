# Starter data

Source: [FIFA Training Centre — 2026 Match Report Hub](https://www.fifatrainingcentre.com/en/fifa-world-cup-2026/match-report-hub.php).

The starter set is the complete six-match Group E, selected to include the proposal's
Germany–Curaçao example and support comparisons across repeated teams.
The exact report links are in [sources.csv](sources.csv).
The initial download was verified locally: six PDFs, 314 pages, approximately 33 MB.

| Match ID | Teams |
| --- | --- |
| 9 | Côte d'Ivoire — Ecuador |
| 10 | Germany — Curaçao |
| 33 | Germany — Côte d'Ivoire |
| 34 | Ecuador — Curaçao |
| 55 | Curaçao — Côte d'Ivoire |
| 56 | Ecuador — Germany |

Run `uv run python scripts/download_data.py` from the repository root.
Downloaded PDFs go in `data/raw/`. The local `downloads.json` records URL, download
time, SHA-256, byte size, and page count. A failed download exits with a nonzero status;
rerun to retry missing reports. PDFs are not uploaded to GitHub.

Use `data/interim/` for extracted text/chunks and `data/processed/` for prepared data.
Both are ignored. Keep raw documents unchanged, retain source/page metadata, and use
one-based PDF page numbers (including the cover) for citations.

Start by opening `PMSR-M10-GER-V-CUW-V2.pdf` and inspecting its tables yourself.
Do not treat plain-text extraction of a multi-column table as verified statistics.
