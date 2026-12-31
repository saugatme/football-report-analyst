# Football Report Analyst

**Teammates: start with [setup_file.md](setup_file.md)** for cloning, data,
environment setup, the full workflow, and a plain-language explanation.

We aim to answer natural-language questions about FIFA World Cup 2026 post-match
reports, with supporting statistics and citations to the original report pages.

> **Status:** Full-page evidence capture, structured extraction, chunking, local
> indexing, and retrieval are implemented for the six Group E reports. Standard RAG
> is connected: BM25, embedding, or hybrid retrieval feeds a local Llama 3.1 8B
> (through Ollama) that answers with page citations. The group's 11 evaluation
> questions run and are scored per setup (first local run: `data/eval/runs/local-k5/`).
> Chart interpretation still requires visual review where a custom semantic parser
> is unavailable.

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
back to keyword search. This router path prepares a grounded prompt without
calling a model.

## Standard RAG

Each extracted table is stored as one chunk with all its rows (a team's player
table, or the key statistics of both teams), and match results are stated in words.
`embeddings.py` embeds the chunks with `nomic-embed-text` and searches them by
cosine similarity. `rag.py` retrieves the top-k chunks with BM25, embeddings, or
both merged by reciprocal rank fusion (`hybrid`, the default), searching whole
tables, match results and raw page text, filtered by any match, team or group the
question names (a named player narrows the search to their team). Llama 3.1 8B
then answers from those chunks only and cites source pages. Both models run
locally through Ollama; no API key or paid service is needed. Standard RAG
deliberately does not use the SQL fact store, so numeric and cross-match
questions depend on what retrieval finds. A no-retrieval mode asks the same
model without context, as a baseline. Setup and commands are in [SETUP.md](SETUP.md#standard-rag-embeddings-and-answer-generation).

## The idea

Long match reports contain detailed player and team statistics. Retrieval-augmented
generation (RAG) could make this information easier to search, explain, and compare
across matches.

## Current workflow and next stage

There are two question paths. Standard RAG is the proposal's main pipeline. The
rule-based router, with exact SQL calculations and no model, is kept for comparison.
The proposal's optional agent (retrieval and SQL as LLM tools) and GraphRAG are
not implemented.

```mermaid
flowchart LR
    PDF[Match-report PDFs] --> EX[Text, tables, coordinates and page images]
    EX --> CH[Cited chunks and structured facts]
    CH --> IDX[(SQLite FTS5 and numerical facts)]
    CH --> EMB[(Chunk embeddings)]
    Q[Question] --> F[Match/team/player filters]
    F --> RET[BM25, dense or hybrid retrieval]
    IDX --> RET
    EMB --> RET
    RET --> LLM[Llama 3.1 8B via Ollama]
    LLM --> A[Answer with page citations]
    Q -.-> RT[Rule-based router: no LLM]
    RT -.-> IDX
```

Local evaluation (top-k 5, `data/eval/runs/local-k5/`): hybrid retrieval answers
4 of the 11 questions correctly, against 1/11 with no retrieval. Next: the same
evaluation at top-k 5, 10 and 20 on a Colab GPU with `notebook/05_colab_evaluation.ipynb`.

## Starter data

Six Group E reports from the
[FIFA Training Centre](https://www.fifatrainingcentre.com/en/fifa-world-cup-2026/match-report-hub.php)
are included on this branch, including Germany–Curaçao: **314 pages, about 33 MB**.

The direct download links are in [data/sources.csv](data/sources.csv).
`data/raw/downloads.json` records the report filenames, source URLs, sizes, page
counts, and SHA-256 checksums. The six raw PDFs, extracted JSON files, and coverage
inventory are versioned with the code. The original project proposal stays local.

## Evaluation

The group agreed on 11 questions (`data/eval/questions.json`), fewer than the
proposal's ~30: single-fact lookups, comparisons within one match, aggregations
across matches, and one out-of-scope question. Each expected answer was checked
against the PDFs. `scripts/run_evaluation.py` runs them through the no-retrieval
baseline and the BM25, dense and hybrid RAG setups, and scores answer accuracy
(correct / partial / abstained / wrong), retrieval recall@k and citation
correctness. Flagged answers are checked by hand, with recorded overrides. With
3–4 questions per category, results show direction, not statistical significance.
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
                   SQLite index, BM25 retrieval, SQL rankings, and the router
src/football_report_analyst/embeddings.py
                   Chunk embeddings and dense (cosine-similarity) retrieval
src/football_report_analyst/rag.py
                   Standard RAG: BM25/dense/hybrid retrieval and LLM answers
src/football_report_analyst/ollama_client.py
                   Local Ollama client and its environment-variable settings
src/football_report_analyst/workflow.py
                   Complete batch orchestration
scripts/run_pipeline.py
                   Portable command-line entry point
scripts/evaluate_retrieval.py
                   Router checks and retrieval recall per retriever
src/football_report_analyst/evaluation.py
                   Scoring rules for the evaluation questions
scripts/run_evaluation.py
                   Runs and scores the evaluation questions per setup
data/eval/         Evaluation questions and run results (settings and scores)
tests/             Fixture-based parser, validation, retrieval, and RAG tests
notebook/          Learning, development, and extraction-runner notebooks
data/sources.csv   Links to the six reports
data/raw/          Report PDFs and download manifest
data/processed/    Extracted JSON and page inventory
docs/EXTRACTION_AND_RETRIEVAL.md
                   Scope, data contracts, limitations, and Markdown notes
```

Start with [setup_file.md](setup_file.md); [SETUP.md](SETUP.md) contains additional API examples. Local environments, caches, and temporary
inspection files under `tmp/` are excluded from Git.
