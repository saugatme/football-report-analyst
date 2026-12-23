# Running the extraction work

For the complete teammate walkthrough and conceptual explanation, start with
[setup_file.md](setup_file.md). This file is the shorter technical reference.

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

Open `notebook/03_extraction.ipynb` for extraction, or
`notebook/04_retrieval.ipynb` for the full build and retrieval workflow. Select
the `.venv` Python kernel.
Run the setup cell and then the main extraction cell, which starts with
`report_filename = ...` and calls `pipeline.extract_report(...)`.

The setup discovers the repository root, adds `src` to the import path, and
enables `%autoreload 2`. After editing Python modules, rerun the main extraction
cell to refresh `result`. Running the setup cell alone does not refresh results.

The full workflow can also run from the repository root without a notebook:

```bash
python scripts/run_pipeline.py --build
python scripts/run_pipeline.py --query "Who scored the most goals in Group E?"
```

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

The single-report pipeline locates cover, phases, lineup, and defensive pages by their inspected
headings. It rejects ambiguous page counts and saves only when implemented checks
pass. Rerunning replaces the selected report's generated JSON file. The batch
workflow discovers the remaining page mappings automatically.

Every page is captured under `data/processed/page_assets/<report>/` as a PNG and
layout data, with native table cells where detected. This first capture can take
several minutes. It is cached by source-PDF checksum for subsequent runs.

Output includes `match_metadata`, `team_summary_records`, `phase_records`,
`lineup_records`, player `records` for distributions, `physical_records`,
`offer_records`, `defensive_records`, `page_records`, units, and `validation` results. Each fact
retains its source filename and page. Record groups also carry match/date/group tags.

## Prepare retrieval chunks

Using the same project/import setup, turn the extracted reports into a JSONL
corpus without making model or embedding calls:

```python
from football_report_analyst.retrieval import build_chunks

chunk_path = build_chunks(
    project / "data/processed",
    project / "data/processed/retrieval_chunks.jsonl",
)
```

Each line contains a chunk ID, readable text, citation/filter metadata, units,
and the original structured record. Structured records stay together. Raw page
text uses 350-word windows with 40-word overlap; native table rows retain their
headers and page citations. Failed or incompletely validated report
files are rejected. The generated JSONL remains ignored under the current
processed-artifact rules and can be rebuilt from the versioned report outputs.
This function only prepares the corpus. Build and search the index with:

```python
from football_report_analyst.search import build_index, retrieve_question

index_path = build_index(chunk_path, project / "data/processed/retrieval.sqlite3")
retrieved = retrieve_question(index_path, "What was Germany's xG against Côte d'Ivoire?")
print(retrieved["prompt"])
```

SQLite must include FTS5 (available in the tested Python runtime). There are no
embedding/model downloads or API calls. Search is BM25 keyword retrieval with
metadata filters. Supported numerical rankings use the typed SQL fact store.
Question routing is explicit and limited, not a general natural-language SQL
engine. Inspect evidence and scope before sending the prompt to a generation model.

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

The fixture tests do not require the report PDFs and cover extraction, metadata,
inventory, page capture, chunk preparation, indexing, ranking, and question routing.
Full-corpus builds add page/image-coverage checks to the saved structured-data
checks, covering selected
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

Inventory statuses distinguish semantic-parser support from full-page evidence
capture. Remaining work includes custom interpretation of unparsed charts,
optional embedding retrieval, LLM generation, and broader question evaluation.
