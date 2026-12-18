# Build plan

Work through these milestones in order. The sequence matters more than exact dates;
adjust it to the course deadline. Each milestone should produce something demonstrable.

Start with GitHub issues [#1: inspect the data](https://github.com/saugatme/football-report-analyst/issues/1),
[#2: extract and chunk](https://github.com/saugatme/football-report-analyst/issues/2),
and [#3: retrieve evidence](https://github.com/saugatme/football-report-analyst/issues/3).

| Step | Build | Learn | Done when |
| --- | --- | --- | --- |
| 1. Understand the data | Inspect Germany–Curaçao; write five questions with answers and pages | What source evidence looks like | Someone else can verify all five answers |
| 2. Extract | Use pdfplumber to save one record per PDF page | PDF text versus layout and tables | Text retains report ID and page; inspect difficult pages manually |
| 3. Chunk | Split text within pages, keeping metadata; start near 500 tokens with modest overlap | Chunk size, overlap, context limits | Each chunk links back to a real page; headings and tables remain understandable |
| 4. Retrieve | Embed chunks and rank by cosine similarity; start with a local saved matrix | Embeddings, semantic similarity, top-k | Print the top 3–5 chunks for each starter question and explain successes/failures |
| 5. Generate | Send retrieved chunks to one fixed open-weight model | Grounding, prompts, hallucinations | Answers cite actual pages and abstain when evidence is missing |
| 6. Evaluate | Expand to about 30 checked questions across all six matches | Retrieval versus answer failures | Save per-question evidence, answers, metrics, and configuration |
| 7. Numerical tools | Extract selected statistics into SQLite; add controlled calculations | Why retrieval alone struggles with aggregation | SQL/calculator results match manual checks |
| 8. Present | Build a small demo, result table, and limitations section | Communicating research | Another student can run the demo from the README |

For embedding and generation libraries, choose a concrete model and serving method
when reaching steps 4–5, based on the hardware available. Do not install a large model
stack before agreeing on that choice. Start without a RAG framework so the data flow
is visible; add one only if it solves a real problem.

## Parallel ownership

- **Data/extraction:** source files, page text, tables, metadata.
- **Retrieval/generation:** chunks, embeddings, ranking, model prompt.
- **Evaluation/demo:** questions, ground truth, metrics, demo.

The user can own retrieval/generation to learn RAG directly. Assign the other streams
with the team; if there are four people, split evaluation and demo. Pair briefly at
each interface rather than waiting until the end to integrate.

## First shared contract

Use simple JSONL records initially:

```json
{"document_id":"wc2026-m10","match_id":10,"page":3,"text":"..."}
```

Chunks add `chunk_id` and `teams`. Retrieval adds a similarity score. An answer carries
the IDs/pages of the evidence actually supplied to the model. Agree on these fields
before different people implement dependent components.

## Fair evaluation

Use roughly ten fact lookups, ten within-match calculations, and ten cross-match
comparisons. Develop prompts with the first five questions; keep the remaining final
questions separate from tuning and report that split. Ground truth includes an answer,
source report/page(s), question type, and numeric tolerance where needed.

Compare the same fixed model without context and with retrieved context. A third,
optional run with manually selected evidence can separate retrieval errors from model
errors. World Cup facts may already be known by the model: record its revision and do
not claim a no-context answer proves anything about retrieval.

Record accuracy by question type, whether supporting chunks were retrieved at k,
and whether cited pages support the answer. Save model ID, prompt, chunk settings,
top-k, source checksums, and Git commit beside results.

Agentic RAG and GraphRAG are stretch goals after these comparisons are complete.
