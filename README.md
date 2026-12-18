# Football Report Analyst

A university project for **ID2223: Scalable Machine Learning and Deep Learning**.

We aim to answer natural-language questions about FIFA World Cup 2026 post-match
reports, with supporting statistics and citations to the original report pages.

> **Status:** initial repository and starter data. The team has yet to decide the
> implementation tools, models, and runtime.

## The idea

Long match reports contain detailed player and team statistics. Retrieval-augmented
generation (RAG) could make this information easier to search, explain, and compare
across matches.

## Proposed system

The flow below reflects the project proposal. SQL, calculator tools, and agent routing
are potential extensions; the final architecture will be agreed by the team.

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
have been downloaded locally, including Germany–Curaçao: **314 pages, about 33 MB**.

The direct download links are in [data/sources.csv](data/sources.csv). Teammates can
download those PDFs into `data/raw/`. Reports and the original project proposal stay
local; GitHub contains the source list rather than the PDFs.

## Evaluation idea

The proposal suggests around 30 manually verified questions covering fact lookups,
calculations, and cross-match comparisons. We intend to compare answers with and
without retrieval, checking accuracy, retrieval recall, and citation correctness.
Agentic RAG and GraphRAG remain optional extensions.

## Repository

```text
README.md          Project overview and proposed flow
SETUP.md           Brief record of setup completed so far
data/sources.csv   Links to the starter reports
data/raw/          Local PDFs (ignored by Git)
```

See [SETUP.md](SETUP.md) for what has been done. Implementation and run instructions
will follow once the team agrees on the approach.
