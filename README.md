# Football Report Analyst

**Teammates: start with [setup_file.md](setup_file.md)** for cloning, data,
environment setup, the full workflow, and a plain-language explanation.

We aim to answer natural-language questions about FIFA World Cup 2026 post-match
reports, with supporting statistics and citations to the original report pages.

> **Status:** Full-page evidence capture, structured extraction, chunking, local
> indexing, and retrieval are implemented for the six Group E reports. LLM answer
> generation is not connected. Chart interpretation still requires visual review
> where a custom semantic parser is unavailable.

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

All 314 pages are preserved as text, positioned words/blocks, and rendered images;
native PDF tables are also captured where detected. The 266 content pages are
searchable. Of these, 66 have custom structured parsers, six have partial lineup
parsing, and 194 are available as raw text/table/image evidence. The 48 blank or
divider pages are retained but excluded from search. Custom interpretation of
unparsed charts is still pending. The inventory keeps capture and semantic-parser
coverage separate instead of reporting raw capture as 100% structured extraction.

## Retrieval preparation

`src/football_report_analyst/retrieval.py` turns the extracted report JSON files
into a JSONL corpus. Coherent records stay together; longer page text uses
overlapping windows, and detected tables preserve rows and headers. Chunks retain
match context, units, original values, citations, and page-image references.
Validation logs are excluded. Raw layout evidence is explicitly marked as
requiring visual verification.

`search.py` builds SQLite FTS5/BM25 search and a typed numerical fact store.
Supported player totals and rankings use SQL with contributing citations.
An explicit English question router handles common lookups; other phrasing falls
back to keyword search. This is lexical retrieval, not embedding-based semantic
search. It prepares a grounded prompt without calling an LLM or paid API.

## The idea

Long match reports contain detailed player and team statistics. Retrieval-augmented
generation (RAG) could make this information easier to search, explain, and compare
across matches.

## Current workflow and next stage

The original proposal also allows embeddings and agent routing. The implemented
baseline uses local full-text retrieval and deterministic SQL calculations.

```mermaid
flowchart LR
    PDF[Match-report PDFs] --> EX[Text, tables, coordinates and page images]
    EX --> CH[Cited chunks and structured facts]
    CH --> IDX[(SQLite FTS5 and numerical facts)]
    Q[Question] --> RT[Explicit question router]
    RT --> IDX
    IDX --> E[Retrieved or calculated evidence]
    E --> P[Grounded prompt with citations]
    P -.-> LLM[LLM generation: not connected]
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
                   PDF reader, parsers, page evidence, validation, and pipeline
src/football_report_analyst/retrieval.py
                   Chunk generation
src/football_report_analyst/search.py
                   SQLite index, retrieval, SQL rankings, and prompt assembly
src/football_report_analyst/workflow.py
                   Complete batch orchestration
scripts/run_pipeline.py
                   Portable command-line entry point
tests/             Fixture-based parser and validation tests
notebook/          Learning, development, and extraction-runner notebooks
data/sources.csv   Links to the six reports
data/raw/          Report PDFs and download manifest
data/processed/    Extracted JSON and page inventory
docs/EXTRACTION_AND_RETRIEVAL.md
                   Scope, data contracts, limitations, and Markdown notes
```

Start with [setup_file.md](setup_file.md); [SETUP.md](SETUP.md) contains additional API examples. Local environments, caches, and temporary
inspection files under `tmp/` are excluded from Git.
