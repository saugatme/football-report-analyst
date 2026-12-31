# Start here: data to retrieval

This guide is for a teammate starting from a fresh clone, and for understanding
what the notebooks are doing. Commands use repository-relative paths; there is
no required drive letter or clone-folder name.

## 1. What works today?

The current local pipeline is:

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
Ollama; only embeddings and answers need it (setup in section 4b). The older rule-based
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

### New checkout

```bash
git clone --branch dimitris --single-branch https://github.com/saugatme/football-report-analyst.git
cd football-report-analyst
```

### Existing checkout

Open a terminal at the repository root, with your existing work saved, then:

```bash
git fetch origin
git switch dimitris
git pull --ff-only
```

The six PDFs are already included in `data/raw/`; cloning this branch gets them.
You do not need to download another copy for a normal first run.

Data provenance is recorded in:

- `data/sources.csv`: match ID, teams, filename, and original FIFA download URL.
- `data/raw/downloads.json`: byte size, page count, download details, and SHA-256
  checksum for each PDF.

If a report must be downloaded again, use the URL and exact filename in
`data/sources.csv`, place it under `data/raw/`, and check it against the manifest.
The current corpus is six **Group E** matches, not the entire World Cup.

## 3. Create the Python environment

Use Python 3.11 or newer. Run these commands from the repository root.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### macOS or Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

`PyMuPDF` reads/renders the PDFs and detects native tables. `numpy` stores and
compares the chunk embeddings. `ipykernel` provides the notebook kernel. SQLite
is included with Python; its FTS5 extension must be available for full-text
search. It is available in the tested environment.

The explicit `.venv` commands below avoid accidentally using another Python
installation. In VS Code, select this same `.venv` as the notebook's kernel.

## 4. Build everything once

Choose the terminal route or the notebook route. They call the same Python code.

### Terminal route

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts/run_pipeline.py --build
```

macOS or Linux:

```bash
.venv/bin/python scripts/run_pipeline.py --build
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

For a first run, **Run All** follows this order. Historical notebooks retain
experiments and prototype file-writing cells; use `04_retrieval.ipynb` as the
current entry point. `03_extraction.ipynb` is useful for inspecting extraction.

## 4b. Set up standard RAG (local LLM)

This step is needed only for LLM answers (`--answer`). Steps 4 and 5 and the tests
work without it. Standard RAG currently runs from the terminal or from Python;
the notebooks do not have RAG cells yet.

**Before you start:** the two models are about 5 GB to download. Llama 3.1 8B
needs roughly 6 GB of free memory; on a GPU with less, it runs partly on the CPU
(about 20 seconds per answer on a 4 GB GPU). On a small laptop, you can use the
smaller `llama3.2:3b` instead (see the last step below).

1. Install [Ollama](https://ollama.com) and make sure it is running: open the
   Ollama app, or run `ollama serve` in a separate terminal.

2. Download the embedding model and the LLM:

   ```bash
   ollama pull nomic-embed-text
   ollama pull llama3.1:8b
   ```

3. Embed the chunks (after step 4). This takes several minutes. Redo it whenever
   `retrieval_chunks.jsonl` changes; the code tells you if the embeddings are outdated.

   Windows PowerShell:

   ```powershell
   .\.venv\Scripts\python.exe scripts/run_pipeline.py --build-embeddings
   ```

   macOS or Linux:

   ```bash
   .venv/bin/python scripts/run_pipeline.py --build-embeddings
   ```

4. Ask a first question.

   Windows PowerShell (the first line stops team names printing garbled):

   ```powershell
   $env:PYTHONIOENCODING = "utf-8"
   .\.venv\Scripts\python.exe scripts/run_pipeline.py --answer "What was Germany's xG against Côte d'Ivoire?"
   ```

   macOS or Linux:

   ```bash
   .venv/bin/python scripts/run_pipeline.py --answer "What was Germany's xG against Côte d'Ivoire?"
   ```

   **Expected:** the `answer` field says Germany's xG was **2.47** and cites
   `PMSR-M33-GER-V-CIV.pdf`, page 3. The wording can differ because the text is
   generated, but the number and page should match. `evidence` lists the 5
   retrieved chunks; `generation` shows the model and the time taken.

5. Optional: to use the smaller model, run `ollama pull llama3.2:3b`, then set the
   variable before asking questions: `$env:FRA_LLM_MODEL = "llama3.2:3b"` on
   Windows, or `export FRA_LLM_MODEL=llama3.2:3b` on macOS/Linux. Answers from
   the smaller model will be less reliable, so note which model you used when
   comparing results.

Section 6F explains what happens inside, and section 9 how to check retrieval.

## 5. Ask a question

In the notebook, edit the `question` string and rerun the **whole question cell**:

```python
question = "What was Germany's xG against Côte d'Ivoire?"
retrieved = search.retrieve_question(index_path, question)
```

The existing cell prints the evidence. It should include the match-33 team
summary, Germany's xG of 2.47, and the original filename/page citation.

Terminal example on Windows:

```powershell
.\.venv\Scripts\python.exe scripts/run_pipeline.py --query "Who scored the most goals in Group E?"
```

On macOS/Linux, use `.venv/bin/python` in place of the Windows executable.

Useful examples:

- `What was Ecuador's xG against Curaçao?`
- `Who scored the most goals in Group E?`
- `How many goals did Kai Havertz score in Group E?`
- `How many goals did Havertz score against Ivory Coast?`
- `Which player covered the most total distance in Group E?`

The question router supports explicit common patterns. Unrecognised wording
falls back to keyword search; it is not an unrestricted natural-language SQL
engine. Always inspect the mode, evidence, and scope.

To get a written answer from the local LLM instead, use `--answer "..."` in place
of `--query "..."`. That needs the setup in section 4b first.

## 6. What is happening inside?

### A. Extraction: turning a PDF into usable evidence

`extraction/reader.py` reads text and positions and identifies page families.
The table/physical parsers turn inspected layouts into structured records.
`validation.py` checks selected arithmetic, ranges, identities, and rosters.

`extraction/evidence.py` also captures every page, including layouts without a
custom parser. It preserves text, positioned words/blocks, native tables where
detected, and a PNG image. `pipeline.py` coordinates this for one or many reports.

For example, a team-summary record contains fields such as `team`, `xg`, `goals`,
`source`, and `page`. The filename and page are the citation, not extra model
knowledge. Dates, match IDs, group, and stage support later filtering.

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
The per-record chunks feed the SQL fact store used by the router; they are not
searched by standard RAG, because ~30 short single-player chunks would outrank
the one table that contains them all.

Every chunk has a stable ID, readable text, metadata, units, and original data.
Original numbers remain available for calculations. Validation logs are excluded
from evidence. Raw layout chunks are marked as requiring visual verification.

### C. Indexing: making those chunks searchable

`search.py` builds two complementary SQLite stores:

- **FTS5/BM25:** keyword search with stemming and diacritic handling. It ranks
  passages and supports match/team/player/group/table filters.
- **Typed facts:** numbers tied to metrics, units, players, matches, and citations.
  SQL can sum or rank these facts without asking an LLM to calculate them.

The index is rebuilt into a temporary database and replaces the old one only
after a successful build. Rebuilding does not append duplicate rows.
BM25 scores are ranking scores, not confidence probabilities or embeddings.

### D. Retrieval: choosing evidence for this question

The returned `mode` explains the route:

| Mode | Meaning |
|---|---|
| `keyword_search` | Relevant passages selected from the full-text index |
| `computed_player_facts` | A supported total/ranking calculated with SQL |
| `insufficient_scope` | The requested competition/group scope is not covered |

For Group E's top scorer, SQL sums player goals across the indexed matches and
keeps every contributing citation. It uses player distribution facts rather than
adding the same goals again from team summaries. Ties are retained.

A whole-World-Cup leader cannot be established from these six Group E reports.
The router rejects that broader scope instead of presenting a partial leader as
the tournament winner.

### E. Generation handoff: preparing what an LLM would receive

```python
model_input = search.prepare_generation_input(retrieved, processed)
```

This prepares a grounded prompt. Where raw evidence needs visual verification,
it also prepares deduplicated, cited page-image attachments for a vision-capable
model. It does not send anything to a model or API.

Inspect `ready_for_generation`, `requires_vision_model`, and
`unavailable_visual_evidence`. Do not print full image data URLs. Missing required
images or an image-limit overflow block readiness.

This handoff belongs to the router path. Standard RAG (section F) builds its own
text-only prompt and does not send page images: Llama 3.1 8B cannot read them.

### F. Standard RAG: retrieval plus a local LLM

Setup is in section 4b. Embeddings are built once: `embeddings.py` turns each
chunk's text into a vector with `nomic-embed-text` and saves them, together with a
fingerprint of the chunk file so outdated vectors are detected.

What happens for each question:

1. The team, match, group, or player names in the question become filters,
   the same ones the router uses.
2. The top 5 chunks are retrieved with `--retriever bm25` (keywords), `dense`
   (embedding similarity), or `hybrid` (both, merged; the default).
3. The chunks and question go to Llama 3.1 8B, which is told to answer only from
   them, cite source pages, and say "I don't know" when they are not enough.

Standard RAG does not use SQL. A question like "who ran the furthest" is answered
only from the 5 retrieved chunks, so it can be wrong when the leader's row is not
among them. That limitation is part of what the evaluation should measure.
`--no-retrieval` asks the same model with no context, as the baseline.

Other options: `--top-k 8` passes more chunks, and `--show-prompt` prints exactly
what the model received, which is the first thing to check when an answer is wrong.
Settings such as the Ollama address and model names are environment variables,
listed in [SETUP.md](SETUP.md#standard-rag-embeddings-and-answer-generation).

## 7. Files and variables you will see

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
| `data/processed/retrieval_evaluation_<retriever>.json` | Local recall results for `bm25`, `dense`, or `hybrid` |
| `data/eval/questions.json` | The 11 agreed evaluation questions with checked answers and pages |
| `data/eval/runs/<run-id>/` | One evaluation run: scores in git, raw answers local |
| `data/processed/retrieval_build.json` | Local build summary, including machine-specific paths |
| `data/processed/retrieval_evaluation.json` | Current real-corpus evaluation results |

Original data, extraction snapshots, chunk corpus, evaluation results, code, tests,
and notebooks are versioned. Page-image caches, SQLite files, embeddings, local
build summaries, per-retriever results, environments, and scratch files are
regenerated locally and excluded from Git.

| Notebook variable | What it contains |
|---|---|
| `build` in notebook 04 | Build totals and corpus scope |
| `retrieved` in notebook 04 | Evidence, route, filters, scope, and prompt for the last question |
| `model_input` in notebook 04 | Prepared text/image input; no API call |
| `result` in notebook 03 | One report's extracted JSON |

## 8. When should I rerun a cell?

| What changed? | What to run |
|---|---|
| Only the question | The question cell, then any image/handoff cells you want |
| PDFs or extraction/chunk/index code | The build cell, then the question cell |
| Kernel restarted | Setup, build, and question cells in order |
| You want to inspect a different report in notebook 03 | Its extraction cell, then inspection cells |
| A build changed `retrieval_chunks.jsonl` (for RAG) | `--build-embeddings` in the terminal, before the next `--answer` |

`%autoreload 2` refreshes edited modules before a notebook code cell runs. It does
not rerun an earlier cell, rebuild an index, or update an old `result` dictionary.

## 9. Verify the setup

Windows PowerShell:

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts/evaluate_retrieval.py
```

macOS/Linux:

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/evaluate_retrieval.py
```

The current suite has 101 tests. The RAG tests replace Ollama with fakes, so the
suite runs without it. The real-corpus evaluation checks 10 cases for the router,
including xG lookups, scorer totals, distance rankings independently calculated
from the source JSON, citation/image availability, and unsupported-scope handling.
Expected current result: **101 tests pass and 10/10 evaluation cases pass**.

After the section 4b setup, you can also check the standard-RAG retrievers. Each
run tests whether 4 known answers are among the top 5 retrieved chunks:

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_retrieval.py --retriever bm25
.\.venv\Scripts\python.exe scripts/evaluate_retrieval.py --retriever dense
.\.venv\Scripts\python.exe scripts/evaluate_retrieval.py --retriever hybrid
```

On macOS/Linux, use `.venv/bin/python` in place of the Windows executable.

Expected current results: **bm25 4/4, dense 2/4, hybrid 4/4**. Dense misses Ecuador's xG
and the low-block lookup; this is a known weakness of dense retrieval, not a setup
problem. If your numbers differ, check that you used `nomic-embed-text` and rebuilt
the embeddings after the last `--build`. Unlike the router check, these runs only
report the results; a failed case does not stop the script with an error.

These are extraction/retrieval checks, not an evaluation of LLM answer quality.

### Answer-quality evaluation

The group's 11 agreed questions, with checked answers, are in
`data/eval/questions.json`. To run them through all four LLM setups (no retrieval,
bm25, dense, hybrid) and score the answers:

```powershell
$env:FRA_MACHINE_LABEL = "laptop-yourname"
.\.venv\Scripts\python.exe scripts/run_evaluation.py --run-id my-run
```

On macOS/Linux: `FRA_MACHINE_LABEL=laptop-yourname .venv/bin/python scripts/run_evaluation.py --run-id my-run`.

This makes 44 LLM calls (11 questions × 4 setups): about 15 minutes on a 4 GB GPU.
If it stops, run the same command again and it continues. Results go to `data/eval/runs/my-run/`:
open `summary.md` for the scores, and `review.md` to read every answer. Answers
marked "review by hand" need a person to confirm the automatic score; record
corrections in `overrides.json` and rerun with `--rescore` (see
[SETUP.md](SETUP.md#evaluation) for the rules). Use `--ids easy-1,easy-2` to try
a couple of questions first.

**On Colab instead:** open `notebook/05_colab_evaluation.ipynb` in Colab with a T4 GPU
runtime and run the cells in order (about 40 minutes in total, including setup). It runs top-k 5, 10 and 20 and
ends with a zip of the results to copy into `data/eval/runs/` on your laptop.

## 10. Common problems

- **`NameError: result` or `retrieved`:** run the cell that creates that variable.
  Imports alone do not create an extraction/retrieval result.
- **`KeyError` for a new output field:** rerun the build/extraction cell before
  inspecting the old in-memory dictionary. Confirm the new Python file was saved.
- **`ModuleNotFoundError`:** check the selected `.venv` kernel and rerun setup.
  The scripts bootstrap `src` themselves; notebook setup adds it explicitly.
- **Index not found:** run the build first. A fresh clone does not include SQLite.
- **Image not found:** run the build to regenerate page assets from the PDFs.
- **`no such module: fts5`:** this Python's SQLite lacks FTS5; use a Python build
  that includes it, then recreate the environment.
- **No matching evidence:** inspect corpus scope and supported question patterns.
  Empty results are preferable to an unsupported answer.
- **`Cannot reach Ollama`:** start the Ollama app or run `ollama serve`.
- **`model ... is not downloaded`:** run the `ollama pull ...` command it shows.
- **`chunk corpus changed after the embeddings were built`:** run
  `--build-embeddings` again; this is expected after every `--build` that changes chunks.
- **Garbled team names in the terminal (Windows):** run
  `$env:PYTHONIOENCODING = "utf-8"` first.

For deeper implementation notes, see [docs/EXTRACTION_AND_RETRIEVAL.md](docs/EXTRACTION_AND_RETRIEVAL.md).
For the API reference and individual extraction example, see [SETUP.md](SETUP.md).
