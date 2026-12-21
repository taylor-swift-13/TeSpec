#!/usr/bin/env python3
"""Inventory predicate dependencies of fixed jobs before running a benchmark."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from spectest.coq_objects import entry_dependency_cache
from spectest.predicate_imports import audit_job


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", nargs="+", type=Path, help="explicit job JSON files")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    jobs = list(dict.fromkeys(path.resolve() for path in args.jobs))
    if args.output.resolve() in jobs:
        parser.error("output cannot replace an input job")
    visibility = {}
    with entry_dependency_cache():
        records = [
            {"job": str(job), **audit_job(job, visibility=visibility)} for job in jobs
        ]
    reasons = Counter(
        reason for item in records for reason in {x["reason"] for x in item["issues"]}
    )
    result = {
        "schema": "qcp-predicate-audit/v1",
        "total": len(records),
        "eligible": sum(record["eligible"] for record in records),
        "excluded_by_reason": dict(sorted(reasons.items())),
        "jobs": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"{result['eligible']}/{len(records)} jobs passed predicate preflight")


if __name__ == "__main__":
    main()
