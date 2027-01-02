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

Standard RAG (embeddings and LLM answers) has no notebook cells yet; run it from
the terminal or Python as described in "Standard RAG" below.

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

SQLite must include FTS5 (available in the tested Python runtime). This step makes
no model calls and needs no downloads. Search is BM25 keyword retrieval with
metadata filters. Supported numerical rankings use the typed SQL fact store.
Question routing is explicit and limited, not a general natural-language SQL
engine. This router prompt is not sent to a model; for LLM answers, use standard
RAG below.

## Standard RAG: embeddings and answer generation

Standard RAG retrieves chunks and has a local LLM answer from them. It does not use
the SQL fact store; the rule-based `--query` path above is kept for comparison.
Everything runs locally through [Ollama](https://ollama.com); no API key is needed.

1. Install Ollama, make sure it is running (the desktop app, or `ollama serve`), and
   download the two models (about 5 GB in total):

   ```bash
   ollama pull nomic-embed-text
   ollama pull llama3.1:8b
   ```

2. After building the search index (`--build`), embed the chunks. Run this again
   whenever `retrieval_chunks.jsonl` changes; the code refuses outdated embeddings.
   It writes `data/processed/embeddings.npy` and `embeddings_meta.json`, which are
   not tracked by git, so each teammate builds their own.

   ```bash
   python scripts/run_pipeline.py --build-embeddings
   ```

3. Ask questions:

   ```bash
   python scripts/run_pipeline.py --answer "What was Germany's xG against Côte d'Ivoire?"
   python scripts/run_pipeline.py --answer "..." --retriever bm25     # or dense, hybrid (default)
   python scripts/run_pipeline.py --answer "..." --top-k 8 --show-prompt
   python scripts/run_pipeline.py --answer "..." --no-retrieval      # baseline: LLM with no context
   ```

   On Windows, set `$env:PYTHONIOENCODING = "utf-8"` first if team names print garbled.

Retrievers: `bm25` is keyword search, `dense` is cosine similarity over embeddings,
and `hybrid` merges both rankings with reciprocal rank fusion. All three apply the
match, team, group or player filters that the question names.

Settings come from environment variables, so a teammate can use another machine
(for example Ollama on a Colab GPU) or another model without code changes:
`FRA_OLLAMA_URL` (default `http://localhost:11434`), `FRA_LLM_MODEL` (`llama3.1:8b`),
`FRA_EMBED_MODEL` (`nomic-embed-text`), `FRA_NUM_CTX` (`8192`), `FRA_NUM_PREDICT` (`2048`, the most tokens one answer may generate) and `FRA_TIMEOUT_S` (`900`).
Changing the embedding model requires rebuilding the embeddings.

From Python:

```python
from football_report_analyst.rag import answer, answer_without_retrieval, retrieve

result = answer(".", "What was the low block percentage for each team in Germany vs Curaçao?")
print(result["answer"], result["retrieved_pages"])
```

Retrieval recall for each retriever:

```bash
python scripts/evaluate_retrieval.py --retriever hybrid   # or bm25, dense; default: router
```

On a 4 GB GPU, Llama 3.1 8B runs partly on the CPU: expect roughly 20 seconds per
answer once the model is loaded, and longer for the first question.

## Evaluation

The group's 11 agreed questions are in `data/eval/questions.json`, each with its
expected answer (checked against the PDFs), a category (single fact, within one
match, across matches, out of scope) and the pages that hold the answer.

Run them through the setups and score the answers (needs the standard-RAG setup above):

```bash
python scripts/run_evaluation.py --run-id local-k5                    # 11 questions x 4 setups
python scripts/run_evaluation.py --ids easy-1,hard-4 --setups hybrid   # quick check
python scripts/run_evaluation.py --run-id local-k5 --top-k 5 10        # add top-k 10 to a run
python scripts/run_evaluation.py --run-id local-k5 --rescore           # rescore, no LLM calls
```

Set `FRA_MACHINE_LABEL` (for example `laptop-gtx1650` or `colab-t4`) to record where
a run was made. A run continues where it stopped if you rerun it with the same
`--run-id`, and refuses to mix answers from different models in one run.

To run the evaluation on a Colab GPU, open `notebook/05_colab_evaluation.ipynb` in
Colab (T4 runtime) and run its cells in order. It clones the `dimitris` branch, installs
Ollama and the models, rebuilds the index and embeddings, runs top-k 5, 10 and 20 with a
16,384-token context, and gives you a zip of the run folders to copy into
`data/eval/runs/` locally for review and `--rescore`.

Each run folder `data/eval/runs/<run-id>/` holds:

| File | Contents | In git |
|---|---|---|
| `answers.jsonl` | Every raw answer with its retrieved chunks | No |
| `review.md` | Answers laid out for checking by hand | No |
| `overrides.json` | Manual outcome changes, with reasons | Yes |
| `config.json`, `summary.json`, `summary.md` | Settings and scores | Yes |

Scoring rules (in `evaluation.py`):

- **Outcome:** `correct` when every expected item appears (numbers within a
  tolerance, names ignoring case and accents, every name in a tie); `partial` when
  some do; `abstained` when the model says it cannot answer, even if expected names
  appear in its reasoning; otherwise `wrong`. For the out-of-scope question,
  abstaining is correct.
- **Recall (any / all):** whether any / every evidence fact was among the retrieved
  chunks. Facts about one player count only if that player's chunk was retrieved.
- **Citation supported:** a page the answer cites holds an answer fact. This checks
  the page, not whether the value was read correctly.
- **Citation grounded:** every cited page was actually retrieved (none invented).

Automatic matching has blind spots, noted per question in `questions.json`: an
answer that names both teams always "mentions" the winner, and a lone "1" is easy
to match by accident. Read `review.md` (flagged answers first). To correct an
outcome, add it to `overrides.json` and rescore:

```json
{"easy-1|hybrid|k5": {"outcome": "wrong", "reason": "says Côte d'Ivoire won"}}
```

`summary.md` shows both automatic and final outcomes. With 11 questions (3–4 per
category), differences between setups show direction only; they are not
statistically significant.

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
inventory, page capture, chunk preparation, indexing, ranking, question routing,
and the RAG layer (embeddings, fusion, prompts) with Ollama replaced by fakes.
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
capture. Remaining work includes custom interpretation of unparsed charts and
scoring RAG answers on the agreed evaluation questions.
