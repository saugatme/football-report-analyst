"""One reproducible entry point for extraction, chunking, indexing, embeddings, and RAG answers."""
import argparse
import json
import sys
import time
from pathlib import Path

from .embeddings import StaleEmbeddingsError, build_embeddings
from .extraction.pipeline import extract_corpus
from .ollama_client import OllamaConfig, OllamaError
from .rag import RETRIEVERS, answer, answer_without_retrieval, project_paths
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
               "backend": "SQLite FTS5/BM25 plus typed SQL facts (this build step makes no model calls; "
                          "embeddings are built separately with --build-embeddings)"}
    (processed / "retrieval_build.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def build_project_embeddings(project_dir: str | Path) -> dict:
    paths = project_paths(Path(project_dir).resolve())
    config = OllamaConfig()

    def progress(done, total):
        print(f"\rEmbedding chunks with {config.embed_model}: {done}/{total}", end="", file=sys.stderr, flush=True)

    started = time.perf_counter()
    build_embeddings(paths["corpus"], paths["embeddings"], config=config, progress=progress)
    print(file=sys.stderr)
    return {"model": config.embed_model, "seconds": round(time.perf_counter() - started, 1),
            "output": str(paths["embeddings"] / "embeddings.npy")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--build", action="store_true", help="Rebuild outputs, chunks, and search index.")
    parser.add_argument("--build-embeddings", action="store_true",
                        help="Embed the chunk corpus with the local Ollama embedding model.")
    parser.add_argument("--query", help="Rule-based router: retrieve evidence (BM25 or SQL) without an LLM.")
    parser.add_argument("--answer", help="Standard RAG: retrieve chunks and generate an answer with the local LLM.")
    parser.add_argument("--retriever", choices=RETRIEVERS, default="hybrid", help="Retriever for --answer.")
    parser.add_argument("--top-k", type=int, default=5, help="Chunks passed to the LLM for --answer.")
    parser.add_argument("--no-retrieval", action="store_true", help="With --answer: ask the LLM with no context (baseline).")
    parser.add_argument("--show-prompt", action="store_true", help="With --answer: include the full prompt in the output.")
    args = parser.parse_args(argv)
    if not 1 <= args.top_k <= 50:
        parser.error("--top-k must be between 1 and 50.")
    if args.build:
        summary = build_project(args.project)
        print(json.dumps({"reports": summary["extraction"]["report_count"],
                          "captured_pages": summary["extraction"]["captured_pages"],
                          "chunks": summary["scope"]["chunk_count"], "facts": summary["scope"]["fact_count"]}, indent=2))
    if args.build_embeddings:
        try:
            print(json.dumps(build_project_embeddings(args.project), indent=2))
        except OllamaError as error:
            raise SystemExit(f"Error: {error}")
    if args.query:
        result = retrieve_question(args.project / "data/processed/retrieval.sqlite3", args.query)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.answer:
        try:
            if args.no_retrieval:
                result = answer_without_retrieval(args.answer)
            else:
                result = answer(args.project, args.answer, retriever=args.retriever, top_k=args.top_k)
        except (OllamaError, StaleEmbeddingsError) as error:
            raise SystemExit(f"Error: {error}")
        if not args.show_prompt:
            result.pop("prompt", None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    if not (args.build or args.build_embeddings or args.query or args.answer):
        parser.print_help()


if __name__ == "__main__":
    main()
