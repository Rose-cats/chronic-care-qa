"""Report reference-evidence coverage and routing time on a small fixed teaching set."""
import csv
import json
from math import ceil
from pathlib import Path
import statistics

from clinic import Clinic


def evaluate():
    clinic = Clinic()
    with Path("tests/cases.tsv").open(encoding="utf-8", newline="") as handle:
        cases = list(csv.DictReader(handle, delimiter="\t"))
    rows = []
    for case in cases:
        result = clinic.ask(case["question"])
        expected = set(filter(None, case["expected"].split(",")))
        retrieved = {row["id"] for row in result["documents"]}
        selected = {row["id"] for row in result["claims"]}
        first = result["documents"][0]["id"] if retrieved else ""
        rows.append({
            **case, "actual_status": result["status"], "top1": first,
            "retrieved": sorted(retrieved), "selected": sorted(selected),
            "reference_evidence_found": expected <= retrieved,
            "passed": case["status"] == result["status"] and expected <= selected,
            "generation": result["generation"], "elapsed_ms": result["elapsed_ms"],
        })
    timings = sorted(row["elapsed_ms"] for row in rows)
    educational = [row for row in rows if row["expected"]]
    summary = {
        "cases": len(rows), "passed": sum(row["passed"] for row in rows),
        "evidence_cases": len(educational),
        "evidence_hits": sum(row["reference_evidence_found"] for row in educational),
        "top1_hits": sum(row["top1"] in row["expected"].split(",") for row in educational),
        "p50_ms": statistics.median(timings), "p95_ms": timings[ceil(.95 * len(timings)) - 1],
        "graph": clinic.kg.mode, "generation": sorted({row["generation"] for row in rows}),
    }
    if clinic.kg.driver:
        clinic.kg.driver.close()
    return {"summary": summary, "rows": rows}


if __name__ == "__main__":
    results = evaluate()
    output = Path("results")
    output.mkdir(exist_ok=True)
    (output / "evaluation.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(results["summary"], ensure_ascii=False))
    for row in results["rows"]:
        if not row["passed"]:
            print("未通过：", row["question"], row["actual_status"], row["selected"])
