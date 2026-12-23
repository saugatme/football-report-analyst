"""One reproducible entry point for extraction, chunking, and local indexing."""
import argparse
import json
from pathlib import Path

from .extraction.pipeline import extract_corpus
from .retrieval import build_chunks
from .search import build_index, index_scope, retrieve_question


def build_project(project_dir: str | Path) -> dict:
    project_dir = Path(project_dir).resolve()
    processed = project_dir / "data" / "processed"
    extraction = extract_corpus(project_dir / "data" / "raw", processed)
    corpus = build_chunks(processed, processed / "retrieval_chunks.jsonl")
    index = build_index(corpus, processed / "retrieval.sqlite3")
    scope = index_scope(index)
    summary = {"extraction": extraction, "corpus": str(corpus), "index": str(index), "scope": scope,
               "backend": "SQLite FTS5/BM25 plus typed SQL facts; no embedding or LLM API calls"}
    (processed / "retrieval_build.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--build", action="store_true", help="Rebuild outputs, chunks, and search index.")
    parser.add_argument("--query", help="Retrieve grounded evidence for a question.")
    args = parser.parse_args(argv)
    if args.build:
        summary = build_project(args.project)
        print(json.dumps({"reports": summary["extraction"]["report_count"],
                          "captured_pages": summary["extraction"]["captured_pages"],
                          "chunks": summary["scope"]["chunk_count"], "facts": summary["scope"]["fact_count"]}, indent=2))
    if args.query:
        result = retrieve_question(args.project / "data/processed/retrieval.sqlite3", args.query)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    if not args.build and not args.query:
        parser.print_help()


if __name__ == "__main__":
    main()
