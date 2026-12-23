"""Evaluate the local six-report corpus against known and independently summed facts."""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

project = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project / "src"))

from football_report_analyst.search import retrieve_question, search


def main():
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
