"""Inventory all continuation projections and recompile those using the new grammar.

--run compares full and projected modules requiring closed applications. --audit checks the portable
receipts against both published studies. Supplying --retries to --audit also
re-extracts all archived queries, including arms with no projected proofs.
Only --run invokes Rocq. Neither operation changes a call verdict.
"""
import argparse
import json
import math
import sys
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.auto_vc import path_record
from tools.benchmark import continuation_study as study, projection_origins as origins
from tools.benchmark.effect_study import check, digest, read, sha, unique

SCHEMA = "tespec-retry-origins/v1"


def checked_report(path, stamp):
    raw = path.read_bytes()
    check(sha256(raw).hexdigest() == stamp, path)
    return json.loads(raw)


def cohort(first, resumed):
    panel, data = study.baseline(first), read(resumed)
    check(data["schema"] == study.ADAPTIVE_SCHEMA and data["first_sha256"] == sha(first)
          and data["summary"] == study.summarize(data, panel, []), "adaptive continuation")
    header = dict(schema=SCHEMA, first_sha256=sha(first), resumed_sha256=sha(resumed),
                  binary_sha256=panel["fixed"]["binary_sha256"])
    jobs = {}
    for name, batch in data["batches"].items():
        for i, job in enumerate(batch["jobs"], 1):
            jobs[f"{name}/retry-{i}"] = (job["retry_sha256"], {k: batch["retry"][k] for k in job["inputs"]})
    return header, panel["fixed"], jobs


def queries(case):
    """Bind each compiler receipt to the native VC and archived Auto decision."""
    native = case.get("vc_results", [])
    items = unique(case.get("auto_route", {}).get("results", []), lambda d: d["vc_index"])
    check(items.keys() == {i for i, r in enumerate(native) if "auto_decision" in r}, "query inventory")
    receipts, proofs = [], []
    for i, item in sorted(items.items()):
        path = Path(item["artifact"])
        p = checked_report(path, item["sha256"])
        source = native[i].copy()
        status = origins.parent_status(case, source, item)
        source.pop("auto_decision")
        source["status"] = source.pop("original_status")
        check(p["input"] == path_record(case["target_layout"], source)
              and all(p[k] == item[k] for k in ("vc_index", "status", "reason", "certificate")), path)
        receipt = dict(index=i, sha256=item["sha256"])
        receipts.append(receipt)
        obj = p.get("compiler", {}).get("declarations", {})
        if "projection" in obj:
            check(status == p["status"] == "VALID" and p["certificate"] == "KERNEL_CHECKED"
                  and p["proof_roots"] == source["proof_roots"] and origins._valid_roots(p["proof_roots"])
                  and sha256(p["proof_program"].encode()).hexdigest() == p["proof_program_sha256"], path)
            receipt.update(roots=p["proof_roots"], program_sha256=p["proof_program_sha256"],
                           object_sha256=obj["object_sha256"])
            proofs.append(p)
    return receipts, proofs


def application_count(case, proofs):
    """Authenticate the entire recorded projection before testing prior eligibility.

    The old parser required either equality or entailment on each non-link
    body. Count the successful exceptions, including in omitted declarations.
    Use a fresh parse, independent of the two-entry production syntax cache.
    """
    raw, *_ = origins.prepare(case, proofs)
    syntax = origins.goal_module
    with patch.object(syntax, "_closed_application", wraps=syntax._closed_application) as calls:
        check(syntax._ranges(raw) is not None, "invalid projection grammar")
        return calls.call_count


def collect(retries, fixed, jobs, *, build=None, timeout=360):
    check(retries.is_dir() and {p.parent.relative_to(retries).as_posix() for p in retries.glob("*/*/*/job.json")}
          == jobs.keys(), "retry inventory")
    inventory, rows = [], []
    for folder, (stamp, expected) in sorted(jobs.items()):
        work = retries / folder
        path = work / "report.json"
        report, settings = checked_report(path, stamp), read(work / "job.json")["qcp"]
        check(report["provenance"]["binary_sha256"] == fixed["binary_sha256"]
              and study.receipts(work, report, settings, fixed, adaptive=True, retry=True) == expected, path)
        for mode in study.pair.ARMS:
            branch = Path(report["branches"][mode]["report"])
            fingerprint, = {r[mode]["report_sha256"] for r in expected.values()}
            data = checked_report(branch, fingerprint)
            cases = unique(data["results"], lambda c: c["id"])
            check(cases.keys() == expected.keys(), branch)
            for name, case in sorted(cases.items()):
                key = (*folder.split("/")[:2], name, mode)
                records, proofs = queries(case)
                entry = dict(arm=list(key), retry_sha256=stamp, report_sha256=expected[name][mode]["report_sha256"],
                             queries=records)
                inventory.append(entry)
                if proofs:
                    goal, _ = origins.context(data["provenance"], case)
                    comp = proofs[0]["compiler"]
                    entry["module"] = dict(module=comp["declarations"]["module"],
                                           goal_sha256=goal, manifest_sha256=sha(Path(case["vc"]["manifest"])),
                                           projected_sha256=comp["declarations"]["projection"]["source_sha256"],
                                           compiler_sha256=comp["sha256"])
                    entry["applications"] = application_count(case, proofs)
                    if build is not None and entry["applications"]:
                        rows.append(origins.verify_case(build, key, case, proofs, timeout))
    return inventory, rows


def summarize(jobs, inventory, rows):
    expected = {(*path.split("/")[:2], name, mode): (stamp, arm["report_sha256"])
                for path, (stamp, inputs) in jobs.items() for name, arms in inputs.items()
                for mode, arm in arms.items()}
    entries = unique(inventory, lambda e: tuple(e["arm"]))
    checked = unique(rows, lambda r: tuple(r["arm"]))
    check(entries.keys() == expected.keys(), "missing retry arms")
    count = proved = projected = 0
    for key, entry in entries.items():
        check((entry["retry_sha256"], entry["report_sha256"]) == expected[key], "retry provenance")
        items = unique(entry["queries"], lambda q: q["index"])
        count += len(items)
        proofs = [q for q in items.values() if "roots" in q]
        proved += len(proofs)
        check(all(type(i) is int and i >= 0 and study.valid_hash(q["sha256"])
                  and set(q) == ({"index", "sha256", "roots", "object_sha256", "program_sha256"}
                                 if "roots" in q else {"index", "sha256"}) for i, q in items.items())
              and bool(proofs) == ("module" in entry) == ("applications" in entry),
              "projection inventory")
        if not proofs:
            continue
        projected += 1
        count_app = entry["applications"]
        check(type(count_app) is int and count_app >= 0 and bool(count_app) == (key in checked)
              and all(study.valid_hash(v) for k, v in entry["module"].items() if k.endswith("_sha256"))
              and all(study.valid_hash(p[k]) for p in proofs for k in ("program_sha256", "object_sha256")),
              "grammar selection")
        if not count_app:
            continue
        row = checked.pop(key)
        check(all(origins._valid_roots(p["roots"]) for p in proofs)
              and row["proved_roots"] == len({r for p in proofs for r in p["roots"]})
              and row["recorded_objects"] == sorted({p["object_sha256"] for p in proofs})
              and row["proof_programs"] == sorted({p["program_sha256"] for p in proofs})
              and entry["module"] == {k: row[k] for k in ("module", "goal_sha256", "manifest_sha256",
                                                           "projected_sha256", "compiler_sha256")}, "proof receipts")
        hashes = [*row["recorded_objects"], *row["proof_programs"]]
        hashes.extend(row[k + "_sha256"] for k in ("context", "goal", "manifest", "projected",
                                                    "compiler", "resolution", "checks"))
        if "repeat_object_sha256" in row:
            hashes.append(row["repeat_object_sha256"])
        for side in ("full", "projected"):
            part = row[side]
            check(0 < part["seconds"] < math.inf, "build time")
            hashes.extend(part[k + "_sha256"] for k in ("glob", "wrapper", "object"))
        check(all(map(study.valid_hash, hashes)), "build receipts")
    check(not checked, "foreign projection")
    return dict(retry_jobs=len(jobs), retry_inputs=len({k[:3] for k in entries}), retry_arms=len(entries),
                queries=count, proof_receipts=proved, projected_arms=projected, **origins.summarize(rows))


def audit(data, header, jobs):
    check(data["payload_sha256"] == digest({k: v for k, v in data.items() if k != "payload_sha256"})
          and all(data[k] == v for k, v in header.items())
          and type(data["timeout_seconds"]) is int and data["timeout_seconds"] > 0, "identity")
    check(data["summary"] == summarize(jobs, data["inventory"], data["rows"]), "summary")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    p.add_argument("--first", type=Path, default=ROOT / "paper/evidence/indices.json")
    p.add_argument("--resumed", type=Path, default=ROOT / "paper/evidence/indices-resumed.json")
    p.add_argument("--retries", type=Path)
    p.add_argument("--build", type=Path)
    p.add_argument("--timeout", type=int, default=360)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--audit", action="store_true")
    args = p.parse_args()
    header, fixed, jobs = cohort(args.first, args.resumed)
    if args.run:
        if not args.retries or not args.build or args.timeout <= 0 or args.evidence.exists():
            p.error("--run requires --retries, --build, a positive timeout and a new evidence file")
        inventory, rows = collect(args.retries.resolve(), fixed, jobs, build=args.build.resolve(), timeout=args.timeout)
        data = dict(header, timeout_seconds=args.timeout, inventory=inventory, rows=rows,
                    summary=summarize(jobs, inventory, rows))
        data["payload_sha256"] = digest(data)
        audit(data, header, jobs)
        origins.write(args.evidence, data)
    else:
        data = read(args.evidence)
        audit(data, header, jobs)
        if args.retries:
            check(data["inventory"] == collect(args.retries.resolve(), fixed, jobs)[0], "raw evidence")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
