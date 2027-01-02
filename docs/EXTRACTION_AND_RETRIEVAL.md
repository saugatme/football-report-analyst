# Extraction and retrieval notes

## What is implemented

The local workflow captures every page of the six PDFs, extracts known structured
tables, prepares cited chunks, builds a SQLite index, retrieves evidence, and
computes supported player totals/rankings. Standard RAG embeds the chunks, retrieves
with BM25, embeddings, or both, and has a local Llama 3.1 8B answer with citations
(see "Standard RAG" below). Both models run locally through Ollama; no external API is called.

Run `python scripts/run_pipeline.py --build` or the build cell in
`notebook/04_retrieval.ipynb`. Captured page assets are cached by PDF checksum.

## Extraction coverage has two meanings

- **Page capture:** all 314 pages retain native text, word/block coordinates,
  rendered images, and native table cells where detection succeeds.
- **Semantic parsing:** 66 pages have custom structured parsers, six have partial
  lineup parsing, and 194 content pages retain raw layout/visual evidence.
- **Search eligibility:** 266 content pages are indexed; 42 section dividers and
  six blank pages are preserved but excluded from search.

Raw capture is not a claim that every chart relationship or event icon has been
understood. Automatically detected tables are marked `unverified_layout`.
Pass-network edges, plot symbols, formation relationships, and other visual-only
facts require the page image and a person, a future vision model, or a dedicated
semantic parser. The system must not invent those associations from text order.

## Source data and citations

Each `<report>_extraction.json` contains the match metadata, structured record
groups, `page_records`, units, and scoped validation results. Records preserve
their source PDF and one-based page number. Match ID, date, group, and stage are
carried into retrieval metadata.

Page-image paths are relative to the directory containing the extracted JSON:
`data/processed`. For example, resolve a returned `image_path` with
`project / "data/processed" / image_path`. The original PDFs remain the source of
truth. Generated images, caches, chunks, and SQLite files can be rebuilt locally.

## Chunking

`retrieval.py` keeps coherent team, player, phase, lineup, and match records
together. It retains readable text, original structured values, units, and
citation/filter metadata.

Longer page text uses 350-word windows and 40-word overlap without crossing page
boundaries. Detected tables use groups of eight rows with their detected headers.
These chunks are labelled as raw layout evidence requiring visual verification.
Validation logs are never treated as football evidence.

The JSONL corpus is `data/processed/retrieval_chunks.jsonl`.

## Indexing

`search.py` creates `data/processed/retrieval.sqlite3` with:

- A chunk store containing text, metadata, units, and original records.
- An FTS5 index using BM25 keyword ranking, English stemming, and diacritic handling.
- A typed numerical fact store for calculations.
- A match catalogue describing the indexed scope.

The index is rebuilt into a temporary database and replaced only after success.
Query values are bound parameters. Rebuilding does not append duplicate rows.
BM25 is lexical retrieval; it is not neural semantic search, and its scores are
not confidence probabilities. Embedding (dense) retrieval is described under
"Standard RAG" below.

## Retrieving evidence

`search(...)` accepts keywords and optional match/team/player/group/table filters.
`retrieve_question(...)` adds a small explicit English router for common examples:

- What was Germany's xG against Côte d'Ivoire?
- Who scored the most goals in Group E?
- How many goals did Kai Havertz score in Group E?
- Which player covered the most total distance in Group E?

Unrecognised wording falls back to keyword search. This is not a general-purpose
natural-language SQL agent. Ambiguous names, complicated conditions, or questions
about visual-only data should be reviewed rather than assumed to be understood.

## Numerical questions

`rank_players(...)` uses a whitelisted metric and the appropriate player table.
For example, goals come from distribution records and distance from physical
records. The same metric from another table is not added again.

SUM, MAX, and AVG are explicit operations. Ties at a ranking cutoff are retained.
Every result carries all contributing match/source/page references. Original
units are preserved; a generator must explain any requested unit conversion.

The current corpus is six Group E matches, not all World Cup matches. A request
for a tournament-wide leader is rejected when that scope is not covered.

## Router generation handoff

The router's retrieval result includes evidence, applied filters, corpus scope,
and a grounded prompt. Nothing in the router path sends that prompt to a model;
standard RAG (next section) uses its own prompt and generation step.

`prepare_generation_input(retrieved, processed)` also prepares deduplicated,
cited PNG image data URLs when raw evidence requires visual verification. It
does not transmit them. A vision-capable model is required for that payload;
missing images or an image-limit overflow block `ready_for_generation`.
Image paths are restricted to the configured evidence directory. Avoid printing
the full image data URLs; inspect image counts or use the notebook image cell.

The prompt requires source/page citations, scope qualification, and abstention
when evidence is insufficient. Raw chart evidence must be visually checked before
claiming a numeric relationship that has not been semantically extracted.

## Standard RAG

`embeddings.py` embeds each chunk's text with `nomic-embed-text`, using its
`search_document:` and `search_query:` task prefixes. The vectors are stored
normalized in `data/processed/embeddings.npy`. `embeddings_meta.json` records the
chunk order, the model, and a SHA-256 fingerprint of `retrieval_chunks.jsonl`.
Loading refuses outdated vectors (changed corpus or a different model) instead of
returning wrong matches. Search is an exact cosine-similarity scan, which at under
2,000 chunks takes milliseconds, so there is no vector database.

**What standard RAG searches.** `retrieval.py` stores each extracted table twice:
one chunk per row (feeding the SQL fact store) and one whole-table chunk with every
row in printed order (12 per report: each team's distributions, physical, offers,
defensive and lineup tables, plus key statistics and phases of play with both teams
side by side). Rows are not sorted or totalled, so the model still reads and compares
the values. Standard RAG searches only the whole tables, the match-details chunks
(which state the result in words, e.g. "Germany won 2-1 against Côte d'Ivoire") and
the raw page evidence. When both kinds were searchable, a question such as "which
player ran the most distance?" retrieved five of the ~30 single-player chunks, which
outranked the table holding them all (it ranked about 40th), so the model picked the
highest of five arbitrary players.

`rag.py` reuses the router's name detection (`detect_filters`) to turn match, team
and group names into the same filters for every retriever. A named player narrows
the search to their team; the player filter itself is dropped, since tables hold
every player:

- `bm25`: FTS5 keyword ranking.
- `dense`: cosine similarity over the filtered chunks.
- `hybrid` (default): the top 20 of each, merged by reciprocal rank fusion
  (score = sum of 1/(60 + rank)), with ties broken by chunk ID.

The top-k chunks (default 5) go to Llama 3.1 8B with a system prompt: answer only
from the evidence, state the answer first, cite source file and page, show numbers
used in comparisons, and say "I don't know" when the evidence is insufficient.
Generation uses temperature 0, a fixed seed, and a cap of 2,048 generated tokens
(`FRA_NUM_PREDICT`): in one Colab run Llama 3.1 8B repeated itself for ~24,000
tokens until the request timed out, while the longest other answer in any run was
about 1,250 tokens. Answers cut off at the cap are recorded and flagged for review.
Chunks that need visual
verification are sent as text with a warning, because the model cannot read the
page images. The output includes the retrieved chunks and pages, token counts,
timing, and a flag when the prompt may exceed the context window.

Standard RAG has no SQL path, by design: numeric and cross-match questions depend
on whether the needed rows are among the retrieved chunks. `answer_without_retrieval`
asks the same model without context, as the proposal's baseline.

Retrieval spot checks (`evaluate_retrieval.py --retriever`, four questions): BM25
and hybrid find the answering chunk in the top 5 for 4/4, dense for 2/4. Dense
misses one xG lookup and the low-block lookup, probably because every chunk repeats
the same match header, which makes chunks from one match look alike to the
embedding model.

## Answer evaluation

`data/eval/questions.json` holds the group's 11 agreed questions. Expected answers
are checked against the PDF page images; two differ from the group's first draft:
Intermediate 3 has five players at 100% pass completion (two of them on Côte
d'Ivoire's table, page 44), and Hard 5 is Gonzalo PLATA with 33,353.4 m. Easy 3's
"involvement" is the Goalkeeping Involvement chart (page 31), which exists only as
raw page text and names the team, not the goalkeeper.

Evidence facts can name a player. A player-table page holds one chunk per player,
so page-level recall would count a page as found when only another player's row
was retrieved.

`evaluation.py` scores with transparent rules rather than an LLM judge: numbers
within a tolerance after removing citation and label digits, whole-word names
ignoring accents, every name for ties, and refusal phrases. Its known blind spots
are recorded per question and resolved by hand through `overrides.json`, so every
change to an automatic score has a written reason.

Evaluation runs (results in the README):

| Run | Model | Machine | Context | top-k | Hand overrides |
|---|---|---|---:|---|---:|
| `local-k5` | Llama 3.1 8B | laptop, 4 GB GPU | 8,192 | 5 | 3 of 33 |
| `colab-llama8b` | Llama 3.1 8B | Colab T4 | 16,384 | 5, 10, 20 | 9 of 99 |
| `colab-qwen14b` | Qwen 2.5 14B | Colab T4 | 16,384 | 10 | 8 of 33 |

`local-k5-row-chunks` is the first local run, made before whole-table chunks were
added; it is kept for reference. Override counts are out of the RAG answers; the
no-retrieval answers needed none. At top-k 20 the largest prompt was about 12,600
tokens, inside the 16,384-token context, so no evidence was truncated.

## Notebook workflow

Keep the setup and build cells in `04_retrieval.ipynb`. After Python module edits,
rerun the build cell to refresh the corpus/index. Edit `question` and rerun the
retrieval cell to inspect evidence. The optional image cell opens a cited page.
The final prompt cell prepares generation input without making an API call.
