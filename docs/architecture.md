# Architecture and milestones

## Design principles

1. **Evidence first:** every answer must be traceable to a report and page.
2. **Structured computation:** SQL and calculator tools handle exact numeric work.
3. **Reproducible experiments:** model, prompt, retrieval settings, and dataset version
   are recorded for every evaluation run.
4. **Separation of concerns:** extraction, indexing, retrieval, generation, and evaluation
   remain independently testable.
5. **Start simple:** establish a measurable baseline before adding agentic or graph-based
   complexity.

## Target components

| Component | Responsibility | Expected output |
| --- | --- | --- |
| Ingestion | Download or register report PDFs and source metadata | Immutable source manifest |
| Extraction | Recover text, tables, figures, page boundaries, and layout | Normalized documents and tables |
| Chunking | Create retrieval units with match, team, section, and page metadata | Versioned chunk dataset |
| Structured store | Represent player/team match statistics | SQLite database |
| Retrieval | Embed, index, filter, and rank chunks | Evidence bundle with scores |
| Generation | Answer only from evidence using a fixed open-weight LLM | Answer and page citations |
| Tools | Execute SQL and arithmetic for exact questions | Auditable tool results |
| Evaluation | Run a frozen question set and compute metrics | Comparable experiment report |

## Proposed package boundaries

```text
football_report_analyst/
├── ingestion/      source acquisition and manifests
├── extraction/     layout-aware PDF and table parsing
├── indexing/       chunking, embeddings, and vector storage
├── retrieval/      filters, ranking, and evidence assembly
├── generation/     prompts, model adapters, and citations
├── tools/          SQL and calculator interfaces
└── evaluation/     datasets, runners, and metrics
```

Add these modules as vertical slices are implemented; avoid placeholder modules with no
behavior.

## Data contracts

Each extracted chunk should carry at least:

- a stable document and chunk identifier;
- match identifier and participating teams;
- section or table name when available;
- one or more source page numbers;
- extraction method and version; and
- source URL plus retrieval timestamp.

Structured statistics should use one row per player/team per match where practical,
with units and null semantics documented in the schema.

## Delivery milestones

1. **Dataset and baseline:** collect a small report set, define the question schema, and
   measure an LLM-only baseline.
2. **Extraction:** parse text and tables from one report reliably, with page provenance.
3. **Standard RAG:** index chunks, retrieve evidence, and generate cited answers.
4. **Evaluation:** freeze about 30 verified questions and report accuracy, recall@*k*,
   and citation correctness by question type.
5. **Agentic RAG:** add guarded SQL/calculator tools for exact numerical questions.
6. **GraphRAG (stretch):** model player, team, and match entities and compare it with the
   simpler systems.
7. **Demo and report:** provide a repeatable demonstration, result tables, limitations,
   and setup instructions.

## Key risks

| Risk | Mitigation |
| --- | --- |
| Tables extract incorrectly | Build golden extraction fixtures and validate totals |
| Retrieval finds the wrong match | Require match/team metadata filters and log evidence |
| LLM invents facts or citations | Constrain answers to evidence and verify cited pages |
| Comparisons are arithmetically wrong | Route exact operations through SQL/calculator tools |
| Scope grows too quickly | Treat agentic and GraphRAG paths as measured extensions |
| Reports or models cannot be redistributed | Store manifests and download instructions, not assets |
