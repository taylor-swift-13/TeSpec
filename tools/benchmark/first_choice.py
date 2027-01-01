"""Check the first proposal alone on every previously open CN-paired VC.

The diagnostic only removes fallback tactics. It cannot update a call verdict.
Use the original coverage archive, never a run selected for its new outcomes.
"""
import argparse
import csv
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad
from tools.benchmark import vc_transitions as vc
from tools.benchmark.effect_study import check, digest, read, sha, unique

PANEL = ROOT / "benchmark/comparison/trails/legacy.csv"
LIMIT = 20000
SEARCH = ad.fair_search


def first_only(search, roots, seconds, *, body=""):
    """Retain exactly one production solve clause, including its timeout."""
    script = SEARCH(search, roots, seconds, body=body)
    prefix, separator, _ = script.partition("] | ")
    check(seconds is None and separator and prefix.startswith("first [solve [timeout 1 (")
          and prefix.count("[") == prefix.count("]") + 2
          and ((script != search and prefix.startswith("first [solve [timeout 1 (exact "))
               or prefix.endswith("unshelve (local_check m mem))")), "unexpected first tactic")
    return prefix + "]]"


def pending(archive):
    with PANEL.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    summary = read(archive / "summary.json")
    binary = read(PANEL.with_suffix(".json"))["costs"]["latest"]["binary_sha256"]
    check(summary["binary_sha256"] == binary, "historical binary")
    tasks = unique((dict(p, task=t["task"]) for t in summary["trials"] for p in t["inputs"]),
                   lambda p: p["id"])
    check(tasks.keys() == {"entry_" + r["qcp_input_id"] for r in rows}, "archive inputs")
    seen = {}
    for row in rows:
        if row["latest_paired"] != "UNKNOWN":
            continue
        name = "entry_" + row["qcp_input_id"]
        old = (row["main_sha256"], row["entry_sha256"], row["latest_inline"], row["latest_modular"])
        if name in seen:
            check(old == seen[name], "different duplicated input")
            continue
        seen[name] = old
        work = archive / "runs" / tasks[name]["task"]
        driver = work / "inputs" / name
        pair = read(work / "report.json")
        point = unique(pair["results"], lambda r: r["id"])[name]
        check(point["status"] == "UNKNOWN" and pair["provenance"]["binary_sha256"] == binary
              and old == (sha(driver / "main.c"), sha(driver / "entry.json"),
                          point["inline"]["status"], point["modular"]["status"]), name)
        for arm in ("inline", "modular"):
            if point[arm]["status"] != "UNKNOWN":
                continue
            report = read(Path(pair["branches"][arm]["report"]))
            case = unique(report["results"], lambda r: r["id"])[name]
            goal, context = vc.context(report["provenance"], case)
            decisions = unique(case["auto_route"]["results"], lambda d: d["vc_index"])
            indices = [i for i, v in enumerate(case["vc_results"]) if v["status"] == "UNKNOWN"]
            check(case["status"] == "UNKNOWN" and indices, "unresolved arm without queries")
            for i in indices:
                source, item = case["vc_results"][i], decisions[i]
                path = Path(item["artifact"])
                obj = read(path)
                record = obj["input"]
                check(sha(path) == item["sha256"] and obj["vc_index"] == i and
                      vc.parent_status(case, source, item) == obj["status"] == "UNKNOWN" and
                      all(source[k] == record["vc"][k] for k in ("path", "goal", "kind", "proof_roots")),
                      "query binding")
                yield dict(input=name, arm=arm, index=i, goal=goal, query=digest([context, record]),
                           roots=source["proof_roots"]), case, record


def replay(archive):
    results = []
    for row, case, record in pending(archive):
        notes = {}
        tactics = []

        def capture(*args, **kwargs):
            tactics.append(first_only(*args, **kwargs))
            return tactics[-1]

        with patch.object(ad, "fair_search", capture):
            proof = ad.prove_original_decide(case, record, LIMIT, diagnostics=notes)
        if proof is None:
            row["pending"] = notes["reason"]
        else:
            program = proof["proof_program"]
            check(proof["proof_roots"] == row["roots"] and proof["goal_sha256"] == row["goal"]
                  and proof["certificate"] == "KERNEL_CHECKED"
                  and "abstract_context" not in proof["compiler"]
                  and len(tactics) == len(row["roots"]) and all(t in program for t in tactics),
                  "changed statement or tactic")
            row["choices"] = ["exact" if "(exact " in t else "local" for t in tactics]
            row.update(compiler=proof["compiler"]["sha256"], assumptions=proof["assumptions"],
                       script=proof["proof_program_sha256"])
        results.append(row)
    check(results, "no open queries in the archive")
    return dict(panel=sha(PANEL), limit_ms=LIMIT, queries=results)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("evidence", type=Path)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    data = replay(args.archive.resolve())
    if args.write:
        with args.evidence.open("x") as out:
            json.dump(data, out, sort_keys=True, indent=2)
            out.write("\n")
    check(read(args.evidence) == data, "changed first-choice replay")
    queries = data["queries"]
    print(sum("script" in r for r in queries), "checked out of", len(queries), "open queries")
