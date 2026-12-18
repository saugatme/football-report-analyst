# Football Report Analyst

An evidence-grounded question-answering system for FIFA World Cup 2026 post-match
reports. The project combines layout-aware PDF extraction, structured match statistics,
retrieval-augmented generation (RAG), and page-level citations so analysts can compare
players and teams without manually searching long reports.

> **Project status:** foundation and research phase. The repository structure, quality
> gates, and evaluation plan are in place; the ingestion and RAG pipelines are the next
> implementation milestones.

## Why this project?

FIFA post-match reports contain useful statistics, but a single report can exceed 50
pages. Questions that span matches require both accurate retrieval and deterministic
calculation. This project tests where an LLM is useful and where structured tools are
more reliable.

## Planned system

```mermaid
flowchart LR
    PDF[Match-report PDFs] --> EX[Layout-aware extraction]
    EX --> CH[Metadata-tagged text chunks]
    EX --> DB[(SQLite statistics)]
    CH --> VX[(Vector index)]
    Q[Question] --> RT{Router / agent}
    RT --> VX
    RT --> DB
    RT --> CALC[Calculator]
    VX --> LLM[Open-weight LLM]
    DB --> LLM
    CALC --> LLM
    LLM --> A[Answer with page citations]
```

The baseline will retrieve top-*k* report chunks, filter by named teams or matches, and
ask a fixed open-weight model to answer only from the retrieved evidence. Optional
experiments add SQL and calculator tools, followed by a GraphRAG variant over players,
teams, and matches.

## Evaluation

Approximately 30 hand-verified questions will cover:

- single-fact lookups;
- calculations within one match; and
- comparisons or aggregations across matches.

The main metrics are answer accuracy, retrieval recall@*k*, and citation correctness.
Results will compare an LLM-only baseline, standard RAG, agentic RAG, and—time
permitting—GraphRAG.

## Repository layout

```text
.
├── .github/                 GitHub Actions and collaboration templates
├── data/                    Local data conventions (datasets stay out of Git)
├── docs/                    Architecture and team workflow
├── src/football_report_analyst/
│   └── ...                  Application package
├── tests/                   Automated tests
├── ProjectProposal.pdf      Original project proposal
└── pyproject.toml           Python tooling and project metadata
```

## Quick start

The project targets Python 3.12 and uses [uv](https://docs.astral.sh/uv/) for dependency
and environment management.

```bash
git clone <repository-url>
cd Football_RAG
uv sync
uv run pre-commit install
uv run pytest
```

Run all local quality checks before opening a pull request:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the branch and pull-request workflow.

## Documentation

- [Project proposal](ProjectProposal.pdf)
- [Architecture and milestones](docs/architecture.md)
- [Team workflow](docs/team-workflow.md)
- [Data handling](data/README.md)

## Data and attribution

The intended source material is FIFA World Cup 2026 post-match summary reports. Source
documents and generated artifacts are not committed to this repository. Every result
derived from a report should retain its source URL, match identifier, and page number.
The team is responsible for following FIFA's current content-reuse guidance and the
course's research requirements.

## Team

This is a three-person university project for **ID2223: Scalable Machine Learning and
Deep Learning**. Team ownership and work allocation are documented in
[docs/team-workflow.md](docs/team-workflow.md).
