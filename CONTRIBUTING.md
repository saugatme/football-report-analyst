# Contributing

Thank you for contributing to Football Report Analyst.

## Development setup

1. Install Python 3.12, Git, and [uv](https://docs.astral.sh/uv/).
2. Run `uv sync` from the repository root.
3. Install local hooks with `uv run pre-commit install`.
4. Verify the setup with `uv run pytest`.

## Making a change

- Start from an issue and create a short-lived branch from `main`.
- Keep code under `src/football_report_analyst/` and tests under `tests/`.
- Add or update tests for behavior changes.
- Update the architecture documentation when a data contract or component boundary
  changes.
- Do not commit report datasets, model weights, generated indexes, local databases, or
  credentials.

Run the complete check suite before requesting review:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest
uv run pre-commit run --all-files
```

## Pull requests

Use a descriptive title and explain what changed, why it changed, how it was tested,
and any effect on data or experiment results. Keep pull requests small enough for a
teammate to review carefully. At least one teammate should approve a change before it
is squash-merged.

See [docs/team-workflow.md](docs/team-workflow.md) for branch naming, ownership, and the
definition of done.
