# Team workflow

This project is maintained by three contributors. The workflow below keeps changes
reviewable and makes individual contributions visible without slowing down experiments.

## Initial ownership

Assign one primary owner and one reviewer to each stream. Rotate ownership when useful.

| Stream | Typical work | Primary | Reviewer |
| --- | --- | --- | --- |
| Data and extraction | reports, manifests, PDF/table parsing, validation | TBD | TBD |
| Retrieval and generation | chunking, embeddings, vector search, LLM integration | TBD | TBD |
| Evaluation and demo | question set, metrics, experiment tracking, presentation | TBD | TBD |

Shared architectural decisions and final experiment claims require agreement from the
whole team.

## GitHub workflow

1. Create or assign an issue with a clear outcome and acceptance criteria.
2. Branch from an up-to-date `main` using `feature/<issue>-short-name`,
   `fix/<issue>-short-name`, or `docs/<issue>-short-name`.
3. Keep commits focused and use imperative subjects, for example
   `Add page metadata to extracted chunks`.
4. Open a draft pull request early for visible progress.
5. Before requesting review, run the checks documented in the root README.
6. Require one teammate's approval and passing CI before squash-merging.
7. Delete the branch after merge and link experimental results back to the issue.

Avoid direct feature commits to `main`. Small documentation fixes may use the same pull
request process so the history remains consistent.

## Definition of done

A change is done when:

- its acceptance criteria are met;
- relevant tests and documentation are included;
- linting, formatting, type checking, and tests pass;
- generated data, models, and secrets are not committed;
- experiment-impacting changes record their configuration; and
- a teammate has reviewed the pull request.

## Experiment records

Every reported experiment should capture:

- Git commit SHA;
- dataset or manifest version;
- model identifier and revision;
- prompt version;
- chunking and retrieval parameters;
- random seed where applicable;
- hardware/runtime notes; and
- per-question outputs, citations, and aggregate metrics.

Large outputs belong in external storage or a future experiment tracker. Commit small
summaries and the scripts needed to reproduce them.
