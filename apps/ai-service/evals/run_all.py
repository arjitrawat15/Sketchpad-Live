"""Run all evaluation suites and report aggregate results."""

from __future__ import annotations

import sys
import os
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("INTERNAL_API_KEY", "eval-key")
os.environ["AI_QUEUE_MODE"] = "sync"

from evals import board_describer_eval, rag_eval, diagram_eval, summary_eval

SUITES = [
    ("Board Describer", board_describer_eval),
    ("RAG Pipeline", rag_eval),
    ("Diagram Layout", diagram_eval),
    ("Summary", summary_eval),
]


def main():
    overall_passed = 0
    overall_failed = 0
    overall_total = 0
    suite_results = []

    start = time.time()

    for name, module in SUITES:
        try:
            res = module.run()
            passed = res["passed"]
            failed = res["failed"]
            total = res["total"]
        except Exception as exc:
            passed = 0
            failed = 1
            total = 1
            res = {"details": [{"name": "suite_error", "pass": False, "error": str(exc)}]}

        overall_passed += passed
        overall_failed += failed
        overall_total += total
        suite_results.append((name, res))

    elapsed = time.time() - start

    print("=" * 60)
    print("AI Layer Evaluation Report")
    print("=" * 60)

    for name, res in suite_results:
        passed = res.get("passed", 0)
        total = res.get("total", 0)
        status = "PASS" if passed == total else "FAIL"
        print(f"\n[{status}] {name}: {passed}/{total}")

        for d in res.get("details", []):
            icon = "  PASS" if d.get("pass") else "  FAIL"
            print(f"    [{icon}] {d['name']}")

    print("\n" + "=" * 60)
    print(f"Total: {overall_passed}/{overall_total} passed, {overall_failed} failed")
    print(f"Time:  {elapsed:.2f}s")
    print("=" * 60)

    return 0 if overall_failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
