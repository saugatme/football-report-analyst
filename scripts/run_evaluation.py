"""Run the agreed evaluation questions through the LLM setups and score the answers.

    python scripts/run_evaluation.py                                  # all questions, all 4 setups, top-k 5
    python scripts/run_evaluation.py --ids easy-1,hard-4 --setups hybrid   # quick check
    python scripts/run_evaluation.py --run-id my-run                   # resume an interrupted run
    python scripts/run_evaluation.py --run-id my-run --top-k 5 10      # add top-k 10 to a run
    python scripts/run_evaluation.py --run-id my-run --rescore         # rescore saved answers, no LLM calls

Each run lives in data/eval/runs/<run-id>/:
    answers.jsonl   every raw answer with its retrieved chunks (local only, not committed)
    review.md       answers laid out for checking by hand (local only)
    overrides.json  optional manual outcome changes, with reasons
    config.json, summary.json, summary.md   settings and scores (committed)

Set FRA_MACHINE_LABEL (e.g. laptop-gtx1650, colab-t4) to record where a run was made.
"""
import argparse
import datetime
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

project = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project / "src"))

from football_report_analyst.embeddings import StaleEmbeddingsError
from football_report_analyst.evaluation import (load_questions, render_markdown, render_review, result_key,
                                                score_record, summarize)
from football_report_analyst.ollama_client import OllamaConfig, OllamaError
from football_report_analyst.rag import RETRIEVERS, answer, answer_without_retrieval

SETUPS = ("no_retrieval", *RETRIEVERS)
COMPARED_SETTINGS = ("llm_model", "embed_model", "num_ctx")


def git_commit() -> str:
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=project, capture_output=True,
                                text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "scripts", "data/eval/questions.json"],
                               cwd=project, capture_output=True, text=True, check=True).stdout.strip()
        return commit + ("+uncommitted-changes" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def read_jsonl(path: Path) -> dict:
    records = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                records[result_key(record["question_id"], record["setup"], record["top_k"])] = record
    return records


def generate(question: dict, setup: str, top_k: int, config: OllamaConfig) -> dict:
    if setup == "no_retrieval":
        result = answer_without_retrieval(question["question"], config=config)
        evidence, filters = None, None
    else:
        result = answer(project, question["question"], retriever=setup, top_k=top_k, config=config)
        evidence = [{"source": item["source"], "page": item["page"], "chunk_id": item["chunk_id"],
                     "record_type": item["record_type"], "player": item["player"],
                     "players": item["players"], "score": item["score"]}
                    for item in result["evidence"]]
        filters = result["filters"]
    return {"question_id": question["id"], "setup": setup, "top_k": top_k, "question": question["question"],
            "answer": result["answer"], "evidence": evidence, "filters": filters, "generation": result["generation"],
            "created": datetime.datetime.now().isoformat(timespec="seconds")}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--questions", type=Path, default=project / "data/eval/questions.json")
    parser.add_argument("--setups", default=",".join(SETUPS), help=f"Comma-separated, from: {', '.join(SETUPS)}")
    parser.add_argument("--top-k", type=int, nargs="+", default=[5], help="One or more top-k values for the RAG setups.")
    parser.add_argument("--ids", help="Comma-separated question ids (default: all).")
    parser.add_argument("--run-id", help="Run folder name; reuse it to resume or extend a run.")
    parser.add_argument("--rescore", action="store_true", help="Only rescore saved answers; make no LLM calls.")
    args = parser.parse_args()

    setups = [setup.strip() for setup in args.setups.split(",") if setup.strip()]
    unknown = sorted(set(setups) - set(SETUPS))
    if unknown:
        parser.error(f"Unknown setups: {unknown}. Choose from {SETUPS}.")
    if any(not 1 <= k <= 50 for k in args.top_k):
        parser.error("--top-k values must be between 1 and 50.")
    questions = load_questions(args.questions)
    by_id = {question["id"]: question for question in questions}
    selected = questions
    if args.ids:
        wanted = [qid.strip() for qid in args.ids.split(",") if qid.strip()]
        missing = sorted(set(wanted) - set(by_id))
        if missing:
            parser.error(f"Unknown question ids: {missing}")
        selected = [by_id[qid] for qid in wanted]

    if args.rescore and not args.run_id:
        parser.error("--rescore needs --run-id.")
    run_id = args.run_id or datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    run_dir = project / "data/eval/runs" / run_id
    answers_path, config_path = run_dir / "answers.jsonl", run_dir / "config.json"
    if args.rescore and not answers_path.is_file():
        raise SystemExit(f"No saved answers in {run_dir}.")
    run_dir.mkdir(parents=True, exist_ok=True)

    ollama = OllamaConfig()
    current = {"llm_model": ollama.llm_model, "embed_model": ollama.embed_model, "num_ctx": ollama.num_ctx}
    if config_path.is_file():
        config = json.loads(config_path.read_text(encoding="utf-8"))
        changed = [key for key in COMPARED_SETTINGS if config.get(key) != current[key]]
        if changed and not args.rescore:
            raise SystemExit(f"Run {run_id} was made with different settings ({', '.join(changed)}); "
                             "start a new run instead of mixing them.")
    else:
        config = {"run_id": run_id, **current, "num_predict": ollama.num_predict, "machine": os.environ.get("FRA_MACHINE_LABEL", "unspecified"),
                  "git_commit": git_commit(), "python": platform.python_version(), "system": platform.system(),
                  "started": datetime.datetime.now().isoformat(timespec="seconds"),
                  "questions_file": args.questions.relative_to(project).as_posix()
                  if args.questions.is_relative_to(project) else str(args.questions)}

    records = read_jsonl(answers_path)
    if not args.rescore:
        jobs = [(question, setup, 0 if setup == "no_retrieval" else k)
                for question in selected for setup in setups
                for k in ([0] if setup == "no_retrieval" else args.top_k)]
        jobs = list(dict.fromkeys((q["id"], s, k) for q, s, k in jobs))
        todo = [job for job in jobs if result_key(*job) not in records]
        print(f"Run {run_id}: {len(jobs) - len(todo)} answers already saved, {len(todo)} to generate.", flush=True)
        config.setdefault("setups", [])
        config["setups"] = sorted(set(config["setups"]) | set(setups), key=SETUPS.index)
        config["top_k"] = sorted(set(config.get("top_k", [])) | set(args.top_k))
        config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
        with answers_path.open("a", encoding="utf-8") as stream:
            for number, (qid, setup, k) in enumerate(todo, 1):
                try:
                    record = generate(by_id[qid], setup, k, ollama)
                except (OllamaError, StaleEmbeddingsError) as error:
                    raise SystemExit(f"Stopped after {number - 1} answers (saved; rerun with --run-id {run_id} "
                                     f"to continue): {error}")
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                stream.flush()
                records[result_key(qid, setup, k)] = record
                outcome = score_record(by_id[qid], record)["auto_outcome"]
                print(f"[{number}/{len(todo)}] {qid:15} {setup:12} k={k:<2} {outcome:9} "
                      f"{record['generation'].get('total_seconds', 0):6.1f}s", flush=True)
        config["finished"] = datetime.datetime.now().isoformat(timespec="seconds")
        config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")

    overrides_path = run_dir / "overrides.json"
    overrides = json.loads(overrides_path.read_text(encoding="utf-8")) if overrides_path.is_file() else {}
    unknown_overrides = sorted(set(overrides) - set(records))
    if unknown_overrides:
        print(f"Warning: overrides for answers not in this run are ignored: {unknown_overrides}")
    scores = [score_record(by_id[record["question_id"]], record, overrides)
              for record in records.values() if record["question_id"] in by_id]
    scores.sort(key=lambda s: ([q["id"] for q in questions].index(s["question_id"]), SETUPS.index(s["setup"]), s["top_k"]))
    summary = summarize(scores)
    (run_dir / "summary.json").write_text(json.dumps({"config": config, **summary, "scores": scores},
                                                     ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "summary.md").write_text(render_markdown(summary, config, questions), encoding="utf-8")
    (run_dir / "review.md").write_text(render_review(scores, records, by_id), encoding="utf-8")
    print(f"\nScored {len(scores)} answers. Summary: {run_dir / 'summary.md'}\nReview by hand: {run_dir / 'review.md'}")
    for row in summary["setups"]:
        overall = row["overall"]
        print(f"  {row['setup']:12} k={row['top_k']:<2} correct {overall['correct']}/{overall['n']}  "
              f"partial {overall['partial']}  abstained {overall['abstained']}  wrong {overall['wrong']}")


if __name__ == "__main__":
    main()
