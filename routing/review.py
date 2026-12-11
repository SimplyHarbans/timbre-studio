"""Compare three advisory queue policies on the frozen synthetic challenge."""
import argparse
import json
from pathlib import Path

from . import LABELS, MIN_MARGIN, _decision

CHALLENGE = Path(__file__).with_name("challenge.json")
POLICIES = ("baseline", "wider_margin", "staff_only")
# A fixed comparison: require twice the baseline lead to suggest self-service.
# Neither the fitted model nor this rule is selected against the challenge results.
REVIEW_MARGIN = 2 * MIN_MARGIN


def compare(cases, miss_cost):
    rows = []
    for case in cases:
        message = case["message"]
        rows.append({
            **case,
            "suggestions": {
                "baseline": _decision(message)[0],
                "wider_margin": _decision(message, min_margin=REVIEW_MARGIN)[0],
                "staff_only": "staff",
            },
        })
    groups = {"all": rows}
    for language in ("en", "no"):
        groups[language] = [row for row in rows if row["language"] == language]
    return {
        "cases": len(rows),
        "miss_cost": miss_cost,
        "handoff_cost": 1,
        "comparison": {
            group: {policy: measure(group_rows, policy, miss_cost) for policy in POLICIES}
            for group, group_rows in groups.items()
        },
        "messages": rows,
    }


def measure(rows, policy, miss_cost):
    matrix = {actual: dict.fromkeys(LABELS, 0) for actual in LABELS}
    for row in rows:
        matrix[row["expected"]][row["suggestions"][policy]] += 1
    missed = sum(matrix["staff"][q] for q in ("booking", "policy"))
    unnecessary = sum(matrix[q]["staff"] for q in ("booking", "policy"))
    return {
        "exact_matches": sum(matrix[q][q] for q in LABELS),
        "staff_suggestions": sum(counts["staff"] for counts in matrix.values()),
        "missed_escalations": missed,
        "unnecessary_handoffs": unnecessary,
        "wrong_self_service_queue": matrix["booking"]["policy"] + matrix["policy"]["booking"],
        "escalation_cost": missed * miss_cost + unnecessary,
        "actual_by_suggested": matrix,
    }


def display(result, details):
    print(f"Synthetic challenge · {result['cases']} messages · advisory queues only")
    print(f"Cost units: missed escalation = {result['miss_cost']}, unnecessary handoff = 1.")
    print("Booking ↔ policy mistakes are counted separately and excluded from cost.")
    for group, policies in result["comparison"].items():
        print(f"\n{group.upper():3}  {'Policy':<14}  Match  Staff  Miss  Extra  Wrong queue  Cost")
        for policy, m in policies.items():
            print(f"     {policy:<14}  {m['exact_matches']:>5}  {m['staff_suggestions']:>5}"
                  f"  {m['missed_escalations']:>4}  {m['unnecessary_handoffs']:>5}"
                  f"  {m['wrong_self_service_queue']:>11}  {m['escalation_cost']:>4}")
    print("\nMessages either classifier gets wrong (expected → baseline / wider margin):")
    for row in result["messages"]:
        baseline, wider = (row["suggestions"][key] for key in POLICIES[:2])
        if baseline != row["expected"] or wider != row["expected"]:
            print(f"  {row['id']} [{row['language']}] {row['expected']} → {baseline} / {wider}: {row['reason']}")
            if details:
                print(f"    {row['message']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--miss-cost", type=int, default=5, help="Units per missed staff case, at least 1 (default: 5)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--details", action="store_true", help="Show synthetic text for each classifier error")
    mode.add_argument("--json", action="store_true", help="Output full metrics and per-case decisions")
    args = parser.parse_args()
    if args.miss_cost < 1:
        parser.error("--miss-cost must be at least 1")
    cases = json.loads(CHALLENGE.read_text(encoding="utf-8"))
    result = compare(cases, args.miss_cost)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        display(result, args.details)


if __name__ == "__main__":
    main()
