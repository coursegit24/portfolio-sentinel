"""Score a Sentinel run against the golden planted-risk set, and compare with a rules-only baseline.

    python eval/run_eval.py runs/meridian.json eval/golden_meridian.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def score(run: dict, golden: dict) -> dict:
    rows, checks_total, checks_pass = [], 0, 0
    rules_status_hits = llm_status_hits = 0
    for pr in run["programs"]:
        g = golden["programs"].get(pr["program_id"])
        if not g:
            continue
        rv = pr["review"]
        cats = {r["category"] for r in rv.get("top_risks", [])}
        text = json.dumps(rv).lower() + " " + json.dumps(pr.get("charts", [])).lower()
        checks: dict[str, bool] = {}
        checks["status"] = rv.get("assessed_status") in g["accepted_status"]
        checks["mismatch"] = bool(rv.get("status_mismatch")) == g["status_mismatch"]
        if g.get("escalation") is not None:
            checks["escalation"] = bool(rv.get("escalation_required")) == g["escalation"]
        for group in g["must_find_categories"]:
            checks["risk:" + "|".join(group)] = bool(cats & set(group))
        if g.get("vision_signal_keywords"):
            checks["vision_signal"] = any(k in text for k in g["vision_signal_keywords"])
        rules_ok = pr["metrics"]["rules_rag"] in g["accepted_status"]
        rules_status_hits += rules_ok
        llm_status_hits += checks["status"]
        checks_total += len(checks)
        checks_pass += sum(checks.values())
        rows.append({"program": pr["program_id"], "rules_rag": pr["metrics"]["rules_rag"],
                     "reported": rv.get("reported_status"), "assessed": rv.get("assessed_status"),
                     "checks": checks})
    n = len(rows)
    return {
        "programs": rows,
        "checks_passed": checks_pass,
        "checks_total": checks_total,
        "score_pct": round(100 * checks_pass / checks_total, 1) if checks_total else 0,
        "status_accuracy_llm": f"{llm_status_hits}/{n}",
        "status_accuracy_rules_only": f"{rules_status_hits}/{n}",
        "pm_self_reported_accuracy": f"{sum(1 for r in rows if r['reported'] in golden['programs'][r['program']]['accepted_status'])}/{n}",
    }


def main() -> int:
    run_path = Path(sys.argv[1] if len(sys.argv) > 1 else "runs/meridian.json")
    gold_path = Path(sys.argv[2] if len(sys.argv) > 2 else "eval/golden_meridian.json")
    res = score(json.loads(run_path.read_text()), json.loads(gold_path.read_text()))
    for r in res["programs"]:
        marks = " ".join(f"{'PASS' if v else 'FAIL'}:{k}" for k, v in r["checks"].items())
        print(f"{r['program']:10s} PM={r['reported']:5s} rules={r['rules_rag']:5s} sentinel={r['assessed']:5s} | {marks}")
    print(f"\nChecks passed: {res['checks_passed']}/{res['checks_total']} ({res['score_pct']}%)")
    print(f"Status accuracy - PM self-report: {res['pm_self_reported_accuracy']}, rules only: {res['status_accuracy_rules_only']}, "
          f"Sentinel (LLM+rules): {res['status_accuracy_llm']}")
    out = run_path.with_suffix(".eval.json")
    out.write_text(json.dumps(res, indent=2))
    print(f"Saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
