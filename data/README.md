# Data directory

Only documentation and tiny, redistributable test fixtures belong in Git. Raw reports,
derived datasets, databases, embeddings, model weights, and experiment artifacts are
ignored because they may be large or subject to usage restrictions.

```text
data/
├── raw/         immutable source documents and a local manifest
├── interim/     extracted text, tables, and chunks
└── processed/   evaluation-ready datasets
```

Recommended rules:

1. Never edit files in `raw/` in place.
2. Record source URL, retrieval time, checksum, match identifier, and usage notes in a
   manifest.
3. Generate `interim/` and `processed/` data using versioned code.
4. Remove personal data, credentials, and machine-specific paths from shared metadata.
5. Keep page-level provenance through every transformation.

The `.gitkeep` files preserve the directory layout; their contents remain local.
