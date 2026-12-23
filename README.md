# Football Report Analyst

We aim to answer natural-language questions about FIFA World Cup 2026 post-match
reports, with supporting statistics and citations to the original report pages.

> **Status:** PDF extraction is implemented and checked across six Group E
> reports. Retrieval, indexing, and model-based answer generation are planned.

## Extraction implemented so far

The Python modules read report text and word coordinates, extract structured
records, validate selected statistics, and save JSON with source-page citations.
Current extraction includes:

- Match metadata: teams, score, group, date, local kick-off time, and venue.
- Team key statistics and three-way possession, including in-contest possession.
- Phases of play, preserving the printed percentages as individual categories.
- Player distributions, offers/receptions, defensive statistics, and physical data.
- Lineup names, shirt numbers, printed positions, and starter/bench status.

Lineup pages are partially supported: formation diagrams and event charts remain
unparsed. Range, arithmetic, roster, and cross-page checks improve consistency;
they do not independently establish that every extracted value is correct.

The current inventory covers 314 pages: 66 have supported layouts, six have
partial lineup extraction, 48 are blank or section dividers, and 194 still need
extraction work. See `data/processed/page_inventory.csv` for the page-level list.

## The idea

Long match reports contain detailed player and team statistics. Retrieval-augmented
generation (RAG) could make this information easier to search, explain, and compare
across matches.

## Proposed system

The flow below reflects the project proposal. Only the extraction stage is
implemented. SQL, calculator tools, and agent routing are potential extensions.

```mermaid
flowchart LR
    PDF[Match-report PDFs] --> EX[Layout-aware extraction]
    EX --> CH[Metadata-tagged text chunks]
    EX --> DB[(SQLite statistics)]
    CH --> VX[(Vector index)]
    Q[Question] --> RT{Retrieval / optional agent}
    RT --> VX
    RT -.-> DB
    RT -.-> CALC[Optional calculator]
    VX --> LLM[Open-weight LLM]
    DB -.-> LLM
    CALC -.-> LLM
    LLM --> A[Answer with page citations]
```

## Starter data

Six Group E reports from the
[FIFA Training Centre](https://www.fifatrainingcentre.com/en/fifa-world-cup-2026/match-report-hub.php)
are included on this branch, including Germany–Curaçao: **314 pages, about 33 MB**.

The direct download links are in [data/sources.csv](data/sources.csv).
`data/raw/downloads.json` records the report filenames, source URLs, sizes, page
counts, and SHA-256 checksums. The six raw PDFs, extracted JSON files, and coverage
inventory are versioned with the code. The original project proposal stays local.

## Evaluation idea

The proposal suggests around 30 manually verified questions covering fact lookups,
calculations, and cross-match comparisons. We intend to compare answers with and
without retrieval, checking accuracy, retrieval recall, and citation correctness.
Agentic RAG and GraphRAG remain optional extensions.

## Repository

```text
README.md          Implemented scope and proposed RAG architecture
SETUP.md           Environment, notebook, API, and test instructions
requirements.txt   Python dependencies
src/football_report_analyst/extraction/
                   PDF reader, parsers, validation, and pipeline
tests/             Fixture-based parser and validation tests
notebook/          Learning, development, and extraction-runner notebooks
data/sources.csv   Links to the six reports
data/raw/          Report PDFs and download manifest
data/processed/    Extracted JSON and page inventory
```

Start with [SETUP.md](SETUP.md). Local environments, caches, and temporary
inspection files under `tmp/` are excluded from Git.
