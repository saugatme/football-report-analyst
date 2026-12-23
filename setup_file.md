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
  -> SQLite keyword index + numerical fact store
  -> retrieved evidence or calculated statistics
  -> a grounded prompt, optionally with page images
```

**The last step currently prepares model input. It does not call an LLM.**
You do not need an API key to build, search, calculate rankings, or run the tests.
Embeddings and neural semantic search are not used in this baseline.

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
git clone --branch feature/pdf-extraction --single-branch https://github.com/saugatme/football-report-analyst.git
cd football-report-analyst
```

### Existing checkout

Open a terminal at the repository root, with your existing work saved, then:

```bash
git fetch origin
git switch feature/pdf-extraction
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

`PyMuPDF` reads/renders the PDFs and detects native tables. `ipykernel` provides
the notebook kernel. SQLite is included with Python; its FTS5 extension must be
available for full-text search. It is available in the tested environment.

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
| Chunks | 1,803 |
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
- Longer page text uses 350-word windows with 40-word overlap.
- Detected tables keep their headers and groups of rows.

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

An LLM-generation component is still a separate integration task. The prompt
requires citations, respects the indexed scope, and instructs the model to
abstain when evidence is insufficient. Raw chart relationships must not be guessed.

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
| `data/processed/retrieval_build.json` | Local build summary, including machine-specific paths |
| `data/processed/retrieval_evaluation.json` | Current real-corpus evaluation results |

Original data, extraction snapshots, chunk corpus, evaluation results, code, tests,
and notebooks are versioned. Page-image caches, SQLite files, local build summaries,
environments, and scratch files are regenerated locally and excluded from Git.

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

The current suite has 86 tests. The real-corpus evaluation checks 10 cases,
including xG lookups, scorer totals, distance rankings independently calculated
from the source JSON, citation/image availability, and unsupported-scope handling.
Expected current result: **86 tests pass and 10/10 evaluation cases pass**.

These are extraction/retrieval checks, not an evaluation of LLM answer quality.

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

For deeper implementation notes, see [docs/EXTRACTION_AND_RETRIEVAL.md](docs/EXTRACTION_AND_RETRIEVAL.md).
For the API reference and individual extraction example, see [SETUP.md](SETUP.md).
