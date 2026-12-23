# Running the extraction work

Use Python 3.11 or newer. Run terminal commands from the repository root.
The six report PDFs and their current extracted outputs are included on this branch.

## Environment

On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

On macOS or Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Notebook workflow

Open `notebook/03_extraction.ipynb` and select the `.venv` Python kernel.
Run the setup cell and then the main extraction cell, which starts with
`report_filename = ...` and calls `pipeline.extract_report(...)`.

The setup discovers the repository root, adds `src` to the import path, and
enables `%autoreload 2`. After editing Python modules, rerun the main extraction
cell to refresh `result`. Running the setup cell alone does not refresh results.

The other notebooks retain the learning and development history. Some historical
cells contain local paths or write prototype module files; use the main runner's
setup and extraction cells for the current pipeline.

## Calling the API

This example runs from the repository root. Supply the correct page mappings for
the selected report; two reports have shifted player-table pages.

```python
import json
import sys
from pathlib import Path

project = Path.cwd()
sys.path.insert(0, str(project / "src"))

from football_report_analyst.extraction.pipeline import extract_report

output = extract_report(
    project / "data/raw/PMSR-M33-GER-V-CIV.pdf",
    project / "data/processed",
    left_team="Germany",
    right_team="Côte d'Ivoire",
    summary_page=3,
    left_page=42,
    right_page=44,
    left_physical_page=50,
    right_physical_page=51,
    left_offers_page=43,
    right_offers_page=45,
)
result = json.loads(output.read_text(encoding="utf-8"))
```

The pipeline locates cover, phases, lineup, and defensive pages by their inspected
headings. It rejects ambiguous page counts and saves only when implemented checks
pass. Rerunning replaces the selected report's generated JSON file.

Output includes `match_metadata`, `team_summary_records`, `phase_records`,
`lineup_records`, player `records` for distributions, `physical_records`,
`offer_records`, `defensive_records`, units, and `validation` results. Each fact
retains its source filename and page. Record groups also carry match/date/group tags.

## Tests

On Windows PowerShell:

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On macOS or Linux:

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
```

The fixture tests do not require local PDFs. The current suite has 48 tests. The
six saved report outputs contain 1,238 passing data checks, covering selected
arithmetic, ranges, identity, and roster relationships. These checks are scoped
to implemented parsers and do not certify every value or every page in a report.

## Refreshing the inventory

From Python with the same project/import setup:

```python
from football_report_analyst.extraction.reader import write_page_inventory

write_page_inventory(
    (project / "data/raw").glob("*.pdf"),
    project / "data/processed/page_inventory.csv",
)
```

Inventory statuses distinguish available parsers, partial lineup-page support,
unimplemented page families, and blank/divider pages. Remaining work includes
additional numeric and chart layouts, then retrieval, indexing, generation, and
question-answering evaluation.
