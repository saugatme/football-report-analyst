# Football Report Analyst

A university project for **ID2223: Scalable Machine Learning and Deep Learning**.
We are building a system that answers questions about FIFA World Cup 2026 match
reports and cites the report pages supporting each answer.

**Status:** starter data and project plan ready. The RAG pipeline is next.

## The idea

```text
PDF reports → extract text with page numbers → split into chunks
            → embed and retrieve relevant chunks → LLM answer with citations
```

Start with standard RAG. Add SQLite/calculator tools for exact numerical questions
after the baseline works. Agentic RAG and GraphRAG are optional extensions.

## Start here

Install Python 3.12 and [uv](https://docs.astral.sh/uv/), then:

```bash
git clone https://github.com/saugatme/football-report-analyst.git
cd football-report-analyst
uv sync
uv run python scripts/download_data.py
```

The downloader fetches six Group E reports from FIFA, checks that they are readable
PDFs, and records page counts and checksums locally. Existing reports are verified
and reused. See [data/README.md](data/README.md) for sources.

## Layout

```text
data/                       Source list and local reports
scripts/download_data.py    Download the starter dataset
src/football_report_analyst/ Python package; pipeline to be implemented
docs/plan.md                What to build, in what order
docs/workflow.md            Team Git and GitHub workflow
docs/learning.md            RAG learning path and ChatGPT handoff
pyproject.toml + uv.lock    Reproducible Python environment
```

## How we work

Pick one small task, work on a branch, show an example result, and open a pull request
for a teammate to review. Follow the [plan](docs/plan.md) and
[workflow](docs/workflow.md).

Ruff is an optional helper: `uv run ruff check .` or `uv run ruff format .`.
There are no mandatory hooks, type checks, coverage gates, or CI workflows.

## Evaluation goal

Build about 30 manually checked questions across fact lookup, within-match calculation,
and cross-match comparison. Compare LLM-only and standard RAG using answer accuracy,
retrieval recall@k, and citation correctness. Keep the same model and question set
across comparisons; label optional experiments separately.

The proposal stays local as `ProjectProposal.pdf`. Raw reports, generated data, and
model weights also stay out of Git; teammates reproduce the downloads from the source
list. Attribute FIFA in derived results.
