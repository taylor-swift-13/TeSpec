"""Inspect the statement dependencies of every remaining blocked C-main entry.

The unit of compilation is a frozen declaration, shared by the two arms only
after each has passed the archive checks. The only term proved is P -> P.
--run invokes Rocq, --verify checks the archive, --audit uses published data.
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.auto_original_arm import _RUNTIME_PRELUDE_OBJECTS, _check_runtime_prelude
from spectest.certificates import goal_interface
from tools.benchmark import continuation_study as continuation, declaration_footprint as df
from tools.benchmark.effect_study import check, digest, read, sha, unique
from tools.benchmark.ground_rejections import instance
from tools.benchmark.paired_admissions import ARMS, audit_job

DATA = ROOT / "paper/evidence"
TABLE = DATA / "continuation-c-main.csv"
SNAPSHOT = DATA / "snapshot.json"
LEDGER = DATA / "trails-rejections.json"
BLOCK = "concrete_entry_unavailable"
SCHEMA = "tespec-entry-dependencies/v1"


def cohort(rows, ledger):
    """Select on the new outcome. Anchor original propositions independently."""
    prior = unique(ledger, lambda r: (r["task"], r["input"]))
    plan = {}
    for r in rows:
        if not any(r["joint_" + a + "_reason"] == BLOCK for a in ARMS):
            continue
        key = r["task"], r["input"]
        check(r["driver"] == "main" and r["selected"] == "False" and
              all(r[s + "paired"] == "UNKNOWN" and all(
                  r[s + a] == "UNKNOWN" and r[s + a + "_reason"] == BLOCK
                  for a in ARMS) for s in ("first_", "joint_")), "not a shared first entry")
        old = prior.pop(key, None)
        check(old and old["decision"] == "UNKNOWN" and all(
            old[k] == r[k] for k in ("main_sha256", "entry_sha256")), "unanchored entry")
        identity = {k: old[k] for k in ("root", "goal_sha256", "context_sha256",
                                        "binding_sha256", "generated_source_sha256")}
        root = old["root"]
        group = digest([root, old["goal_sha256"], old["context_sha256"]])
        item = plan.setdefault(group, dict(roots=[root], sizes={},
            program=digest(df.program([root], {})), calls=[]))
        item["calls"].append(dict(identity, **{k: r[k] for k in (
            "suite", "task", "input", "main_sha256", "entry_sha256", "source_sha256")}))
    check(plan, "no blocked calls")
    return plan


def published():
    panel = continuation.baseline(SNAPSHOT)
    resumed, table = read(DATA / "continuation.json"), []
    check(resumed["first_sha256"] == sha(SNAPSHOT)
          and resumed["summary"] == continuation.summarize(resumed, panel, table), "continuation")
    with TABLE.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    check(rows == [{k: str(v) for k, v in r.items()} for r in table], "changed call table")
    return dict(schema=SCHEMA, table=sha(TABLE), snapshot=sha(SNAPSHOT), ledger=sha(LEDGER),
                limit_seconds=df.LIMIT, verdict_changes=0,
                plan=cohort(rows, read(LEDGER)["inputs"])), panel


def selection(source, data, panel):
    fixed, run = panel["fixed"], read(source / "run.json")
    binary = fixed["binary_sha256"]
    check(run["without_hints"] and run["binary_sha256"] == binary
          and sha(source / "manifest.json") == panel["repeat"]["manifest_sha256"], "archive")
    jobs, audited, preludes = {}, set(), set()
    for group, m in data["plan"].items():
        for row in m["calls"]:
            work = source / row["suite"] / row["task"]
            if work not in audited:
                audit_job(work, read(work / "drivers.json"), binary, sha)
                audited.add(work)
            report = read(work / "report.json")
            name = row["input"]
            point = unique(report["results"], lambda x: x["id"])[name]
            driver = work / "inputs" / name
            check(report["provenance"]["source_sha256"] == row["source_sha256"]
                  and report["provenance"]["runtime_source_sha256"] == fixed["runtime_sha256"]
                  and sha(driver / "main.c") == row["main_sha256"]
                  and sha(driver / "entry.json") == row["entry_sha256"]
                  and point["replay"] == "CAPTURE" and point["status"] == "UNKNOWN", name)
            for arm in ARMS:
                path = Path(report["branches"][arm]["report"])
                case = unique(read(path)["results"], lambda x: x["id"])[name]
                key = instance(case, path.parent, report["function"], read(driver / "entry.json"))
                vc = case["vc"]
                goal = Path(vc["files"]["goal"])
                raw = goal.read_bytes()
                check(key.items() <= row.items() and not case.get("auto_guard_recheck")
                      and goal.name == "input_goal.v" and not df.checked_sizes(case)
                      and continuation.auto_only(point[arm]) and point[arm]["status"] == "UNKNOWN"
                      and point[arm]["reason"] == BLOCK
                      and goal_interface(raw.decode()) == [("proof_of_" + key["root"], key["root"])],
                      "entry statement or branch")
                for field in ("coq_dependencies", "generated_coq_dependencies", "runtime_dependencies"):
                    for dep in vc[field]:
                        check(sha(Path(dep.get("staged") or dep["source"])) == dep["sha256"]
                              and (not dep.get("compiled") or
                                   sha(Path(dep["compiled"])) == dep["compiled_sha256"]), "dependency")
                preludes.add(_check_runtime_prelude(Path(vc["qcip_root"])))
                first = jobs.setdefault(group, (vc, None, raw))
                check(first[2] == raw and first[0]["qcip_root"] == vc["qcip_root"], "different arms")
    check(len(preludes) == 1, "inconsistent runtime")
    return jobs, preludes.pop()


def summarize(plan, reports):
    check(reports.keys() == plan.keys(), "entry inventory")
    compilers, states, outside = set(), Counter(), Counter()
    for group, m in plan.items():
        r = reports[group]
        check(r["status"] == "compiled" and set(r) == {"status", "log", "compiler"}
              and re.fullmatch("[0-9a-f]{64}", r["compiler"])
              and r["log"].startswith(df.BEGIN), "incomplete audit")
        compilers.add(r["compiler"])
        info = df.inspect(r["log"], m["roots"], m["sizes"])[m["roots"][0]]
        check(info["status"] in ("allowed", "outside_policy"), "malformed transcript")
        count = len(m["calls"])
        states[info["status"]] += count
        for symbol in info.get("outside", []):
            outside[symbol] += count
    check(len(compilers) == 1, "toolchain")
    return dict(arms=len(ARMS) * sum(states.values()), compilations=len(plan),
                inputs=states, outside_names=outside, reports_sha256=digest(reports))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--source", type=Path)
    modes = parser.add_mutually_exclusive_group(required=True)
    for mode in ("run", "verify", "audit"):
        modes.add_argument("--" + mode, action="store_true")
    args = parser.parse_args()
    if not args.audit and not args.source:
        parser.error("--source must name the first run's final directory")
    data, panel = published()
    stored = None if args.run else read(args.evidence)
    if args.audit:
        data["prelude"] = stored["prelude"]
    else:
        jobs, data["prelude"] = selection(args.source.resolve(), data, panel)
    check(data["prelude"] in _RUNTIME_PRELUDE_OBJECTS, "runtime fingerprint")
    if args.run:
        check(not args.evidence.exists(), "supply a fresh output")
        data["reports"] = {k: df.compile_group(m, jobs[k]) for k, m in data["plan"].items()}
    else:
        data["reports"] = stored["reports"]
    data["summary"] = summarize(data["plan"], data["reports"])
    if args.run:
        with args.evidence.open("x") as out:
            json.dump(data, out, separators=(",", ":"))
            out.write("\n")
    else:
        check(data == stored, "changed entry evidence")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
