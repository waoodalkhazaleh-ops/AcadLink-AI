"""Evaluate the agent's routing decisions on a labeled question set.

    python evaluation/evaluate_routing.py
    python evaluation/evaluate_routing.py --show-errors

Each case says which route is correct:
answer / escalate / clarify / decline / small_talk / status_report.
"answer" accepts both ANSWER and ANSWER_WITH_CAVEAT.

Results depend on Parts 1-3; with the baselines they are a lower bound.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from agentic import AcademicAgent, InquiryStore  # noqa: E402
from agentic.baselines import (ExtractiveGenerator, KeywordAnalyzer,  # noqa: E402
                               KeywordRetriever)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROUTE = {"answer": "answer", "answer_with_caveat": "answer", "escalate": "escalate",
         "clarify": "clarify", "decline": "decline", "small_talk": "small_talk",
         "status_report": "status_report"}
LABELS = ["answer", "escalate", "clarify", "decline", "small_talk", "status_report"]


def run(cases, chunks_path):
    retriever = KeywordRetriever.from_jsonl(chunks_path)
    results = []
    for n, case in enumerate(cases):
        # fresh store per case so earlier cases do not influence later ones
        agent = AcademicAgent(KeywordAnalyzer(), retriever, ExtractiveGenerator(),
                              InquiryStore())
        resp = agent.handle(f"eval_{n}", case["question"])
        results.append({**case, "predicted": ROUTE[resp.action.value],
                        "action": resp.action.value, "flags": resp.flags})
    return results


def report(results, show_errors: bool) -> dict:
    total = len(results)
    correct = sum(r["predicted"] == r["expected"] for r in results)
    confusion = defaultdict(Counter)
    for r in results:
        confusion[r["expected"]][r["predicted"]] += 1

    def prf(label):
        tp = confusion[label][label]
        fp = sum(confusion[e][label] for e in LABELS if e != label)
        fn = sum(confusion[label][p] for p in LABELS if p != label)
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        f = 2 * p * r / (p + r) if p + r else 0.0
        return round(p, 3), round(r, 3), round(f, 3)

    print(f"Routing accuracy: {correct}/{total} = {correct / total:.1%}\n")
    print(f"{'route':<15}{'precision':>10}{'recall':>8}{'f1':>7}{'n':>5}")
    per_label = {}
    for label in LABELS:
        p, r, f = prf(label)
        n = sum(confusion[label].values())
        per_label[label] = {"precision": p, "recall": r, "f1": f, "n": n}
        print(f"{label:<15}{p:>10}{r:>8}{f:>7}{n:>5}")

    print("\nConfusion (rows = expected, columns = predicted):")
    print(" " * 15 + "".join(f"{l[:9]:>10}" for l in LABELS))
    for e in LABELS:
        print(f"{e:<15}" + "".join(f"{confusion[e][p]:>10}" for p in LABELS))

    if show_errors:
        print("\nErrors:")
        for r in results:
            if r["predicted"] != r["expected"]:
                print(f"  - {r['question']}  expected={r['expected']} got={r['action']} {r['flags']}")
    return {"accuracy": round(correct / total, 3), "per_route": per_label}


def main():
    root = HERE.parent
    default_chunks = root.parent / "preprocessing" / "output" / "chunks.jsonl"
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=HERE / "routing_cases.json")
    parser.add_argument("--chunks", type=Path,
                        default=default_chunks if default_chunks.exists()
                        else root / "examples" / "sample_chunks.jsonl")
    parser.add_argument("--show-errors", action="store_true")
    parser.add_argument("--save", type=Path, help="write metrics as JSON")
    args = parser.parse_args()

    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    print(f"cases: {len(cases)}   knowledge base: {args.chunks}\n")
    metrics = report(run(cases, args.chunks), args.show_errors)
    if args.save:
        args.save.write_text(json.dumps(metrics, ensure_ascii=False, indent=2),
                             encoding="utf-8")


if __name__ == "__main__":
    main()
