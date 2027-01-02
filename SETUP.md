# Setup and usage

This guide takes a teammate from a fresh clone to retrieved evidence, LLM answers,
and the evaluation, and explains what each step does. Commands use
repository-relative paths; there is no required drive letter or clone-folder name.
Implementation details are in [docs/EXTRACTION_AND_RETRIEVAL.md](docs/EXTRACTION_AND_RETRIEVAL.md).

## 1. What works today?

```text
Six report PDFs
  -> extracted statistics + full-page text/layout/images
  -> cited text chunks
  -> SQLite keyword index + numerical fact store + chunk embeddings
  -> retrieved chunks (BM25, embeddings, or both)
  -> an answer from a local LLM, with page citations
```

**Standard RAG answers questions with Llama 3.1 8B, running locally through Ollama.**
No API key is needed. Building, searching, SQL rankings, and the tests work without
Ollama; only embeddings and answers need it (section 5). The older rule-based
router (`--query`) still prepares evidence and a prompt without calling a model.

There are two important kinds of extraction:

- **Structured facts:** named fields such as player distance, team xG, goals,
  shirt numbers, or phases of play. These can be filtered and calculated.
- **Page evidence:** original text, word/block coordinates, detected table cells,
  and a rendered page image. This preserves charts and layouts even when their
  relationships have not been converted into named, verified facts.

All 314 pages are captured. Of the 266 content pages, 66 have custom structured
parsers, six have partial lineup parsing, and 194 retain raw layout/visual
evidence. The other 48 pages are blank or section dividers. Capturing a chart is
not the same as automatically understanding all of its plotted relationships.

## 2. Get the code and data

New checkout:

```bash
git clone --branch dimitris --single-branch https://github.com/saugatme/football-report-analyst.git
cd football-report-analyst
```

Existing checkout (with your own work saved):

```bash
git fetch origin
git switch dimitris
git pull --ff-only
```

The six PDFs are included in `data/raw/`; cloning this branch gets them.
Data provenance is recorded in:

- `data/sources.csv`: match ID, teams, filename, and original FIFA download URL.
- `data/raw/downloads.json`: byte size, page count, download details, and SHA-256
  checksum for each PDF.

If a report must be downloaded again, use the URL and exact filename in
`data/sources.csv`, place it under `data/raw/`, and check it against the manifest.
The corpus is six **Group E** matches, not the entire World Cup.

## 3. Create the Python environment

Use Python 3.11 or newer. Run these commands from the repository root.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

macOS or Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

`PyMuPDF` reads/renders the PDFs and detects native tables. `numpy` stores and
compares the chunk embeddings. `ipykernel` provides the notebook kernel. SQLite
is included with Python; its FTS5 extension must be available for full-text search.

The explicit `.venv` commands below avoid accidentally using another Python
installation. In VS Code, select this same `.venv` as the notebook's kernel.
Later examples show the Windows form; on macOS/Linux use `.venv/bin/python`.

## 4. Build everything once

Choose the terminal route or the notebook route. They call the same Python code.

### Terminal route

```powershell
.\.venv\Scripts\python.exe scripts/run_pipeline.py --build
```

The first build can take several minutes because it renders page images and
detects tables. Later builds reuse capture cached by the source PDF's checksum.
The current dataset produces:

| Item | Expected count |
|---|---:|
| Reports | 6 |
| Captured pages | 314 |
| Searchable content pages | 266 |
| Passing saved-data checks | 1,250 |
| Chunks | 1,875 |
| Numeric facts | 9,098 |

Counts describe the current dataset and implementation; adding reports or
changing chunking will change them. A passing check covers its stated condition,
not every possible interpretation of a PDF.

### Notebook route

Open **`notebook/04_retrieval.ipynb`**, select the `.venv` kernel, and run in order:

1. **Setup cell:** starts with `%load_ext autoreload`. It locates the project and
   imports modules. It does not extract data or refresh previous results.
2. **Build cell:** starts with `build = workflow.build_project(project)`. It runs
   extraction, chunking, and indexing, then prints the counts above.
3. **Question cell:** starts with `question = ...`. It searches the built index.
4. **Examples cell:** demonstrates scorer, player-total, and distance questions.
5. **Image cell:** displays a cited page when available.
6. **Handoff cell:** prepares a prompt and any required image attachments.

For a first run, **Run All** follows this order. `notebook/03_extraction.ipynb`
runs and inspects the extraction of one report. Standard RAG and the evaluation
run from the terminal (or Colab, section 7); the local notebooks have no RAG cells.

## 5. Set up standard RAG (local LLM)

This step is needed only for LLM answers (`--answer`) and the evaluation. Building,
the router and the tests work without it.

**Before you start:** the two models are about 5 GB to download. Llama 3.1 8B
needs roughly 6 GB of free memory; on a GPU with less, it runs partly on the CPU
(about 20–40 seconds per answer on a 4 GB GPU).

1. Install [Ollama](https://ollama.com) and make sure it is running: open the
   Ollama app, or run `ollama serve` in a separate terminal.

2. Download the embedding model and the LLM:

   ```bash
   ollama pull nomic-embed-text
   ollama pull llama3.1:8b
   ```

3. Embed the chunks (after section 4). This takes several minutes on a laptop.
   Redo it whenever `retrieval_chunks.jsonl` changes; the code refuses outdated
   embeddings. It writes `data/processed/embeddings.npy` and `embeddings_meta.json`,
   which are not tracked by git, so each teammate builds their own.

   ```powershell
   .\.venv\Scripts\python.exe scripts/run_pipeline.py --build-embeddings
   ```

4. Ask a first question (the first line stops team names printing garbled on Windows):

   ```powershell
   $env:PYTHONIOENCODING = "utf-8"
   .\.venv\Scripts\python.exe scripts/run_pipeline.py --answer "What was Germany's xG against Côte d'Ivoire?"
   ```

   **Expected:** the `answer` field says Germany's xG was **2.47** and cites
   `PMSR-M33-GER-V-CIV.pdf`, page 3. The wording can differ because the text is
   generated, but the number and page should match. `evidence` lists the
   retrieved chunks; `generation` shows the model, token counts and time taken.

Other options:

```powershell
.\.venv\Scripts\python.exe scripts/run_pipeline.py --answer "..." --retriever bm25   # or dense, hybrid (default)
.\.venv\Scripts\python.exe scripts/run_pipeline.py --answer "..." --top-k 10 --show-prompt
.\.venv\Scripts\python.exe scripts/run_pipeline.py --answer "..." --no-retrieval    # baseline: LLM with no context
```

`--show-prompt` prints exactly what the model received, which is the first thing
to check when an answer is wrong.

### Settings

Settings come from environment variables, so the same code runs on another machine
(for example Ollama on a Colab GPU) or with another model:

| Variable | Default | Meaning |
|---|---|---|
| `FRA_OLLAMA_URL` | `http://localhost:11434` | Ollama server |
| `FRA_LLM_MODEL` | `llama3.1:8b` | Answering model |
| `FRA_EMBED_MODEL` | `nomic-embed-text` | Embedding model (changing it requires `--build-embeddings`) |
| `FRA_NUM_CTX` | `8192` | Context window in tokens; top-k 20 needs 16384 |
| `FRA_NUM_PREDICT` | `2048` | Most tokens one answer may generate (stops a model that repeats itself) |
| `FRA_TIMEOUT_S` | `900` | Seconds per request |
| `FRA_MACHINE_LABEL` | `unspecified` | Recorded in evaluation runs, e.g. `laptop-gtx1650` |

Set one in PowerShell with `$env:FRA_LLM_MODEL = "llama3.2:3b"`, or on
macOS/Linux with `export FRA_LLM_MODEL=llama3.2:3b`. Note which model you used
when comparing results.

### From Python

```python
from football_report_analyst.rag import answer, answer_without_retrieval, retrieve

result = answer(".", "What was the low block percentage for each team in Germany vs Curaçao?")
print(result["answer"], result["retrieved_pages"])
```

## 6. Ask a question with the router (no LLM)

In notebook 04, edit the `question` string and rerun the **whole question cell**:

```python
question = "What was Germany's xG against Côte d'Ivoire?"
retrieved = search.retrieve_question(index_path, question)
```

The cell prints the evidence. It should include the match-33 team summary,
Germany's xG of 2.47, and the original filename/page citation. From the terminal:

```powershell
.\.venv\Scripts\python.exe scripts/run_pipeline.py --query "Who scored the most goals in Group E?"
```

Useful examples:

- `What was Ecuador's xG against Curaçao?`
- `Who scored the most goals in Group E?`
- `How many goals did Kai Havertz score in Group E?`
- `How many goals did Havertz score against Ivory Coast?`
- `Which player covered the most total distance in Group E?`

The router supports explicit common patterns. Unrecognised wording falls back to
keyword search; it is not an unrestricted natural-language SQL engine. Always
inspect the mode, evidence, and scope. For a written answer from the LLM instead,
use `--answer "..."` in place of `--query "..."` (section 5).

## 7. Evaluation

The group's 11 agreed questions are in `data/eval/questions.json`, each with its
expected answer (checked against the PDFs), a category (single fact, within one
match, across matches, out of scope) and the pages that hold the answer.
Results so far are summarised in the [README](README.md#evaluation).

### Run on your machine

```powershell
$env:FRA_MACHINE_LABEL = "laptop-yourname"
.\.venv\Scripts\python.exe scripts/run_evaluation.py --run-id my-run
```

This asks 11 questions × 4 setups (no retrieval, bm25, dense, hybrid) = 44 LLM
calls: about 20–30 minutes on a 4 GB GPU. Other forms:

```powershell
.\.venv\Scripts\python.exe scripts/run_evaluation.py --ids easy-1,hard-4 --setups hybrid   # quick check
.\.venv\Scripts\python.exe scripts/run_evaluation.py --run-id my-run --top-k 5 10          # add top-k 10
.\.venv\Scripts\python.exe scripts/run_evaluation.py --run-id my-run --rescore             # rescore, no LLM calls
```

A run continues where it stopped if you rerun it with the same `--run-id`, and
refuses to mix answers from different models or context sizes in one run.

### Run on Colab

Open `notebook/05_colab_evaluation.ipynb` in Colab (*File → Open notebook → GitHub*,
`saugatme/football-report-analyst`, branch `dimitris`), choose a T4 GPU runtime, and
run its cells in order. It installs Ollama and the models, rebuilds the index and
embeddings, checks them, and runs top-k 5, 10 and 20 with a 16,384-token context
(about 20 minutes of answers after 15 minutes of setup). Keep `USE_DRIVE = True`
so the run survives a disconnect. The last cell downloads a zip: copy its run
folders into `data/eval/runs/`, then review and rescore locally.

### Run folders

Each run folder `data/eval/runs/<run-id>/` holds:

| File | Contents | In git |
|---|---|---|
| `answers.jsonl` | Every raw answer with its retrieved chunks | No |
| `review.md` | Answers laid out for checking by hand | No |
| `overrides.json` | Manual outcome changes, with reasons | Yes |
| `config.json`, `summary.json`, `summary.md` | Settings and scores | Yes |

### Scoring rules (`evaluation.py`)

- **Outcome:** `correct` when every expected item appears (numbers within a
  tolerance, names ignoring case and accents, every name in a tie); `partial` when
  some do; `abstained` when the model says it cannot answer, even if expected names
  appear in its reasoning; otherwise `wrong`. For the out-of-scope question,
  abstaining is correct.
- **Recall (any / all):** whether any / every evidence fact was among the retrieved
  chunks. Facts about one player count only if a chunk holding that player was retrieved.
- **Citation supported:** a page the answer cites holds an answer fact. This checks
  the page, not whether the value was read correctly.
- **Citation grounded:** every cited page was actually retrieved (none invented).

Automatic matching has blind spots, noted per question in `questions.json`: an
answer that lists every match always "mentions" the winning teams, and a lone "1"
is easy to match by accident. Read `review.md` (flagged answers first, including
answers cut off at the token limit). To correct an outcome, add it to
`overrides.json` with a reason and rescore:

```json
{"easy-1|hybrid|k5": {"outcome": "wrong", "reason": "says Côte d'Ivoire won"}}
```

`summary.md` shows both automatic and final outcomes. With 11 questions (3–4 per
category), differences between setups show direction only; they are not
statistically significant.

## 8. Verify the setup

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts/evaluate_retrieval.py
```

On macOS/Linux: `PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v`.

The suite has 127 tests and does not need the PDFs or Ollama (the RAG tests use
fakes). `evaluate_retrieval.py` without options checks 10 router cases on the real
corpus: xG lookups, scorer totals, distance rankings calculated independently from
the source JSON, citation/image availability, and unsupported-scope handling.
Expected: **127 tests pass and 10/10 router cases pass**.

After section 5, check the standard-RAG retrievers. Each run tests whether 4
known answers are among the top 5 retrieved chunks:

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_retrieval.py --retriever bm25
.\.venv\Scripts\python.exe scripts/evaluate_retrieval.py --retriever dense
.\.venv\Scripts\python.exe scripts/evaluate_retrieval.py --retriever hybrid
```

Expected: **bm25 4/4, dense 2/4, hybrid 4/4**. Dense misses Ecuador's xG and the
low-block lookup; this is a known weakness of dense retrieval, not a setup problem.
If your numbers differ, check that you used `nomic-embed-text` and rebuilt the
embeddings after the last `--build`. These runs only report results; a failed case
does not stop the script with an error.

## 9. What is happening inside?

### A. Extraction: turning a PDF into usable evidence

`extraction/reader.py` reads text and positions and identifies page families.
The table/physical parsers turn inspected layouts into structured records.
`validation.py` checks selected arithmetic, ranges, identities, and rosters.
`extraction/evidence.py` also captures every page, including layouts without a
custom parser: text, positioned words/blocks, native tables where detected, and a
PNG image. `pipeline.py` coordinates this for one or many reports.

A team-summary record contains fields such as `team`, `xg`, `goals`, `source`, and
`page`. The filename and page are the citation, not extra model knowledge. Dates,
match IDs, group, and stage support filtering.

### B. Chunking: deciding what search can return

`retrieval.py` creates the JSONL corpus:

- Each coherent team, player, phase, or match record stays together.
- Each extracted table is also stored whole, as one chunk with all its rows: every
  team's four player tables and lineup, and the key-statistics and phases-of-play
  tables with both teams side by side (12 table chunks per report).
- The match-details chunk states the result in words, e.g. "Result: Germany won
  2-1 against Côte d'Ivoire; winner: Germany."
- Longer page text uses 350-word windows with 40-word overlap.
- Detected tables keep their headers and groups of rows.

Standard RAG searches the whole-table chunks, match details and raw page evidence.
The per-record chunks feed the SQL fact store used by the router; standard RAG does
not search them, because ~30 short single-player chunks would outrank the one table
that contains them all.

Every chunk has a stable ID, readable text, metadata, units, and original data.
Validation logs are excluded from evidence. Raw layout chunks are marked as
requiring visual verification.

### C. Indexing: making those chunks searchable

`search.py` builds two complementary SQLite stores:

- **FTS5/BM25:** keyword search with stemming and diacritic handling. It ranks
  passages and supports match/team/player/group/table filters.
- **Typed facts:** numbers tied to metrics, units, players, matches, and citations.
  SQL can sum or rank these facts without asking an LLM to calculate them.

The index is rebuilt into a temporary database and replaces the old one only
after a successful build. BM25 scores are ranking scores, not probabilities.

### D. Router retrieval: choosing evidence without an LLM

The returned `mode` explains the route:

| Mode | Meaning |
|---|---|
| `keyword_search` | Relevant passages selected from the full-text index |
| `computed_player_facts` | A supported total/ranking calculated with SQL |
| `insufficient_scope` | The requested competition/group scope is not covered |

For Group E's top scorer, SQL sums player goals across the indexed matches and
keeps every contributing citation; ties are retained. A whole-World-Cup leader
cannot be established from six Group E reports, so the router rejects that scope.

`search.prepare_generation_input(retrieved, processed)` prepares a grounded prompt
and, where raw evidence needs visual verification, cited page-image attachments for
a vision-capable model. It does not send anything to a model. Standard RAG builds
its own text-only prompt instead: Llama 3.1 8B cannot read images.

### E. Standard RAG: retrieval plus a local LLM

`embeddings.py` turns each chunk's text into a vector with `nomic-embed-text` and
saves them with a fingerprint of the chunk file, so outdated vectors are detected.
For each question:

1. The team, match, or group names in the question become filters (a named player
   narrows the search to their team).
2. The top-k chunks (default 5) are retrieved with `bm25` (keywords), `dense`
   (embedding similarity), or `hybrid` (both merged by reciprocal rank fusion; the default).
3. The chunks and question go to the LLM, which is told to answer only from them,
   cite source pages, and say "I don't know" when they are not enough.

Standard RAG does not use SQL: a question like "who ran the furthest in Group E"
is answered only from the retrieved chunks, so it fails when the needed tables are
not among them. `--no-retrieval` asks the same model with no context, as the baseline.

## 10. Python API reference

Run these from the repository root after `sys.path.insert(0, str(project / "src"))`
with `project = Path.cwd()`. `--build` does all of this for every report.

Extract one report (supply the page mappings; two reports have shifted player-table pages):

```python
from football_report_analyst.extraction.pipeline import extract_report

output = extract_report(
    project / "data/raw/PMSR-M33-GER-V-CIV.pdf", project / "data/processed",
    left_team="Germany", right_team="Côte d'Ivoire", summary_page=3,
    left_page=42, right_page=44, left_physical_page=50, right_physical_page=51,
    left_offers_page=43, right_offers_page=45,
)
```

It locates cover, phases, lineup, and defensive pages by their headings, rejects
ambiguous page counts, and saves only when the implemented checks pass. Output
includes `match_metadata`, `team_summary_records`, `phase_records`,
`lineup_records`, player `records`, `physical_records`, `offer_records`,
`defensive_records`, `page_records`, units, and `validation` results, each with
its source filename and page.

Build the chunks and the index, and query the router:

```python
from football_report_analyst.retrieval import build_chunks
from football_report_analyst.search import build_index, retrieve_question

chunk_path = build_chunks(project / "data/processed", project / "data/processed/retrieval_chunks.jsonl")
index_path = build_index(chunk_path, project / "data/processed/retrieval.sqlite3")
retrieved = retrieve_question(index_path, "What was Germany's xG against Côte d'Ivoire?")
```

Refresh the page inventory:

```python
from football_report_analyst.extraction.reader import write_page_inventory

write_page_inventory((project / "data/raw").glob("*.pdf"), project / "data/processed/page_inventory.csv")
```

## 11. Files and variables you will see

| File | Purpose |
|---|---|
| `data/raw/*.pdf` | Original reports |
| `data/raw/downloads.json` | Provenance and checksums |
| `data/processed/*_extraction.json` | Structured records, full-page evidence, validation |
| `data/processed/page_inventory.csv` | Page families, parser support, capture and image references |
| `data/processed/page_assets/` | Regenerated page images and capture cache |
| `data/processed/retrieval_chunks.jsonl` | One JSON object per chunk |
| `data/processed/retrieval.sqlite3` | Local search index and numerical fact store |
| `data/processed/embeddings.npy`, `embeddings_meta.json` | Chunk embeddings and the model/corpus they were built from |
| `data/processed/retrieval_evaluation.json` | Router check results |
| `data/processed/retrieval_evaluation_<retriever>.json` | Local spot-check results for `bm25`, `dense`, or `hybrid` |
| `data/eval/questions.json` | The 11 agreed evaluation questions with checked answers and pages |
| `data/eval/runs/<run-id>/` | One evaluation run: scores in git, raw answers local |
| `data/processed/retrieval_build.json` | Local build summary, including machine-specific paths |

Original data, extraction snapshots, the chunk corpus, evaluation questions and
scores, code, tests, and notebooks are versioned. Page images, SQLite files,
embeddings, build summaries, raw model answers and environments are regenerated
locally and excluded from Git.

| Notebook variable | What it contains |
|---|---|
| `build` in notebook 04 | Build totals and corpus scope |
| `retrieved` in notebook 04 | Evidence, route, filters, scope, and prompt for the last question |
| `model_input` in notebook 04 | Prepared text/image input; no API call |
| `result` in notebook 03 | One report's extracted JSON |

## 12. When should I rerun something?

| What changed? | What to run |
|---|---|
| Only the question | The question cell, then any image/handoff cells you want |
| PDFs or extraction/chunk/index code | The build cell (or `--build`), then the question cell |
| Kernel restarted | Setup, build, and question cells in order |
| You want to inspect a different report in notebook 03 | Its extraction cell, then inspection cells |
| A build changed `retrieval_chunks.jsonl` | `--build-embeddings`, before the next `--answer` or evaluation |

`%autoreload 2` refreshes edited modules before a notebook code cell runs. It does
not rerun an earlier cell, rebuild an index, or update an old `result` dictionary.

## 13. Common problems

- **`NameError: result` or `retrieved`:** run the cell that creates that variable.
- **`KeyError` for a new output field:** rerun the build/extraction cell before
  inspecting the old in-memory dictionary. Confirm the new Python file was saved.
- **`ModuleNotFoundError`:** check the selected `.venv` kernel and rerun setup; for
  the tests, set `PYTHONPATH` to `src` as in section 8.
- **Index not found:** run the build first. A fresh clone does not include SQLite.
- **Image not found:** run the build to regenerate page assets from the PDFs.
- **`no such module: fts5`:** this Python's SQLite lacks FTS5; use a Python build
  that includes it, then recreate the environment.
- **`Cannot reach Ollama`:** start the Ollama app or run `ollama serve`.
- **`model ... is not downloaded`:** run the `ollama pull ...` command it shows.
- **`chunk corpus changed after the embeddings were built`:** run
  `--build-embeddings` again; this is expected after every `--build` that changes chunks.
- **An evaluation run stops with an Ollama error:** rerun the same command; it
  continues from the saved answers.
- **Garbled team names in the terminal (Windows):** run
  `$env:PYTHONIOENCODING = "utf-8"` first.
