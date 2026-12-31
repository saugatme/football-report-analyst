"""Evaluate the local six-report corpus against known and independently summed facts.

    python scripts/evaluate_retrieval.py                      # rule-based router (BM25 + SQL), default
    python scripts/evaluate_retrieval.py --retriever hybrid   # standard-RAG retriever: bm25, dense or hybrid
"""
import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

project = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project / "src"))

from football_report_analyst.search import retrieve_question, search


def _table(match_id, table_type, must_contain):
    """Standard RAG searches whole-table chunks: the fact's table for that match, containing the value."""
    return lambda c: (c["metadata"].get("match_id") == match_id and c["metadata"].get("record_type") == "table"
                      and c["metadata"].get("table_type") == table_type and must_contain in c["text"])


# Standard-RAG retrieval cases: (question, predicate an answering chunk must satisfy).
RAG_CASES = (
    ("What was Germany's xG against Côte d'Ivoire?", _table(33, "team_summary_records", "Expected goals (xG) | 2.47 |")),
    ("What was Ecuador's xG against Curaçao?", _table(34, "team_summary_records", "Expected goals (xG) | 2.76 |")),
    ("What was Germany's low block percentage against Curaçao?", _table(10, "phase_records", "Low Block (%)")),
    ("Show the passing network for Germany against Côte d'Ivoire",
     lambda c: c["metadata"].get("match_id") == 33 and c["metadata"].get("page_type") == "passing_networks"),
)


def evaluate_rag_retriever(retriever: str, top_k: int = 5):
    """Recall@k for the standard-RAG retrievers (no SQL); writes a separate, untracked report."""
    from football_report_analyst.rag import retrieve
    cases = []
    for question, answers in RAG_CASES:
        result = retrieve(project, question, retriever=retriever, top_k=top_k)
        ranks = [rank for rank, chunk in enumerate(result["evidence"], 1) if answers(chunk)]
        cases.append({"case": question, "status": "PASS" if ranks else "FAIL",
                      "detail": {"first_answer_rank": ranks[0] if ranks else None, "filters": result["filters"]}})
    report = {"retriever": retriever, "top_k": top_k, "cases": cases,
              "passed": sum(c["status"] == "PASS" for c in cases), "total": len(cases),
              "scope": "Recall@k of standard-RAG retrieval on six Group E reports; not LLM answer quality"}
    output = project / "data/processed" / f"retrieval_evaluation_{retriever}.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{retriever} recall@{top_k}: {report['passed']}/{report['total']} passed. {output}")
    for case in cases:
        print(f"  {case['status']}  rank={case['detail']['first_answer_rank']}  {case['case']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--retriever", choices=("router", "bm25", "dense", "hybrid"), default="router")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    if args.retriever != "router":
        evaluate_rag_retriever(args.retriever, args.top_k)
        return
    processed = project / "data/processed"
    index = processed / "retrieval.sqlite3"
    cases = []

    def check(name, passed, detail):
        cases.append({"case": name, "status": "PASS" if passed else "FAIL", "detail": detail})

    for question, match_id, team, expected in (
        ("What was Germany's xG against Côte d'Ivoire?", 33, "Germany", 2.47),
        ("What was Ecuador's xG against Curaçao?", 34, "Ecuador", 2.76),
    ):
        result = retrieve_question(index, question)
        check(question, any(item["metadata"].get("match_id") == match_id
                           and item["metadata"].get("team") == team
                           and item["data"].get("xg") == expected for item in result["evidence"]),
              {"mode": result["mode"], "evidence_count": len(result["evidence"])})

    for question, player, expected in (
        ("Who scored the most goals in Group E?", "Deniz UNDAV", 3),
        ("How many goals did Kai Havertz score in Group E?", "Kai HAVERTZ", 2),
        ("How many goals did Havertz score against Ivory Coast?", "Kai HAVERTZ", 0),
    ):
        result = retrieve_question(index, question)
        check(question, any(item["data"]["player"] == player and item["data"]["value"] == expected
                            and item["data"]["sources"] for item in result["evidence"]),
              [item["data"] for item in result["evidence"]])

    # Independent aggregation over source JSON, not the SQLite fact store.
    distances = defaultdict(list)
    names = {}
    for path in processed.glob("*_extraction.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        for record in data["physical_records"]:
            key = (record["team"], record["shirt_number"])
            distances[key].append(record["total_distance_m"])
            names[key] = record["player"]
    totals = {key: math.fsum(values) for key, values in distances.items()}
    maximum = max(totals.values())
    expected_leaders = {names[key] for key, value in totals.items() if math.isclose(value, maximum, abs_tol=1e-6)}
    result = retrieve_question(index, "Which player covered the most total distance in Group E?")
    actual_leaders = {item["data"]["player"] for item in result["evidence"]}
    check("Distance SQL agrees with independent JSON aggregation",
          actual_leaders == expected_leaders and all(math.isclose(item["data"]["value"], maximum, abs_tol=1e-6) for item in result["evidence"]),
          {"players": sorted(actual_leaders), "metres": maximum})

    for question in ("Who scored most goals in Group F?", "Which player ran the most distance in the World Cup 2026?"):
        result = retrieve_question(index, question)
        check(question, result["mode"] == "insufficient_scope" and not result["evidence"], result["mode"])

    evidence = search(index, "passing networks", match_id=33, record_type="page_text", top_k=10)
    images_valid = any(item["metadata"].get("page_type") == "passing_networks"
                       and item["metadata"]["requires_visual_verification"]
                       and (processed / item["metadata"]["image_path"]).is_file() for item in evidence)
    check("Previously unsupported chart pages are retrievable with image evidence", images_valid, len(evidence))
    check("Unmatched keywords do not create an answer", not search(index, "zzzzunsupported987654"), "No matching chunks")

    report = {"cases": cases, "passed": sum(c["status"] == "PASS" for c in cases), "total": len(cases),
              "scope": "Six Group E reports; retrieval and arithmetic, not LLM answer quality"}
    output = processed / "retrieval_evaluation.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Retrieval evaluation: {report['passed']}/{report['total']} passed. {output}")
    if report["passed"] != report["total"]:
        for case in cases:
            if case["status"] != "PASS":
                print(case)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
