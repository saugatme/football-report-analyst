# Football Report Analyst

**Teammates: start with [SETUP.md](SETUP.md)** for cloning, data, environment
setup, the full workflow, the evaluation, and a plain-language explanation.

We aim to answer natural-language questions about FIFA World Cup 2026 post-match
reports, with supporting statistics and citations to the original report pages.

> **Status:** Full-page evidence capture, structured extraction, chunking, local
> indexing, and retrieval are implemented for the six Group E reports. Standard RAG
> is connected: BM25, embedding, or hybrid retrieval feeds a local Llama 3.1 8B
> (through Ollama) that answers with page citations. The group's 11 evaluation
> questions have been run for every setup at top-k 5, 10 and 20, with automatic scores
> corrected by hand where needed (results under [Evaluation](#evaluation)). Chart interpretation still requires visual review where a custom semantic parser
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
model without context, as a baseline. Setup and commands are in [SETUP.md](SETUP.md#5-set-up-standard-rag-local-llm).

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

With retrieval, the model answers up to 4 of the 11 evaluation questions correctly
(5 with a 14B model), against 1 without; see [Evaluation](#evaluation).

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
correctness. Answers are read by hand where the automatic rules can misjudge them
(for example an answer that lists every match and so mentions the right teams);
every change to an automatic score is recorded with its reason in the run's
`overrides.json`.

**Results.** The main run used Llama 3.1 8B on a Colab T4 GPU with a 16,384-token
context (`data/eval/runs/colab-llama8b/`). Correct answers out of 11, with retrieval
recall as the number of the 10 answerable questions whose chunks contained every
needed fact:

| Setup | top-k 5 | top-k 10 | top-k 20 | Recall (all facts) at 5 / 10 / 20 |
|---|---:|---:|---:|---:|
| No retrieval | 1 | – | – | – |
| BM25 | 3 | 3 | 4 | 3 / 4 / 6 |
| Dense | 3 | 3 | 3 | 3 / 4 / 6 |
| Hybrid | 4 | 4 | 3 | 4 / 5 / 7 |

With Qwen 2.5 14B at top-k 10 (`data/eval/runs/colab-qwen14b/`), hybrid answers
5/11 correctly (BM25 3, dense 2). The same top-k 5 run on a laptop
(`data/eval/runs/local-k5/`) gave 3 / 2 / 4 for BM25 / dense / hybrid; the one-answer
difference for dense comes from different hardware, even at temperature 0.

What the results show:

- **Retrieval helps:** every RAG setup beats the no-retrieval baseline, which
  declines all 11 questions (correct only for the out-of-scope one).
- **More chunks find the evidence but do not improve answers.** From top-k 5 to 20,
  hybrid recall of all needed facts rises from 4/10 to 7/10 while correct answers
  stay at 3–4. The limit is now the model reading and combining the evidence,
  not retrieval.
- **Cross-match questions fail even with the evidence present.** With all six match
  results retrieved, no answer counts the wins correctly (Germany and Côte d'Ivoire,
  2 each). The group's top scorer and longest distance are never answered correctly.
- **Large tables are misread.** Only Qwen 14B finds the player who ran furthest in
  Germany vs Côte d'Ivoire; no setup names all five players with 100% pass completion.
- **Out-of-scope:** dense and hybrid retrieval answer the whole-World-Cup question
  from Group E data instead of declining, in every configuration and with both models.

Limitations: 11 questions (3–4 per category) show direction, not statistical
significance; the questions were also used while developing the chunking; hand
review changed 9 of Llama's 99 RAG scores and 8 of Qwen's 33, mostly answers that
list every match and so "mention" the right teams while concluding the wrong one.
Agentic RAG and GraphRAG remain optional extensions.

## Repository

```text
README.md          Implemented scope and proposed RAG architecture
SETUP.md           Setup, workflow, evaluation, API, and test instructions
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
notebook/          Extraction (03), build and retrieval (04), Colab evaluation (05)
data/sources.csv   Links to the six reports
data/raw/          Report PDFs and download manifest
data/processed/    Extracted JSON and page inventory
docs/EXTRACTION_AND_RETRIEVAL.md
                   Scope, data contracts, limitations, and Markdown notes
```

Start with [SETUP.md](SETUP.md). Local environments, caches, and temporary
inspection files under `tmp/` are excluded from Git.
