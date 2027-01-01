"""Replay frozen Auto groups in a single serial lane, in AB and BA order.

Run from a TeSpec checkout with the matching Rocq/QCP environment.
The cohort is the previous contexts-open.csv. The reports directory
is the archival, fully staged main_study output to which it refers.
No source paths, proof text, or compiler output enter the exported CSVs.
"""

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from spectest import auto_decide as decide, auto_parametric as parametric
from spectest.auto_post_views import checked_sizes
from spectest.auto_root_witnesses import root_bodies
from spectest.coq_objects import entry_dependency_cache

BUDGET = 20_000
SWITCH = "is_ground P; clear; observed_fact"
CONTROL = "is_ground P; idtac; observed_fact"
KEYS = ("suite", "task", "input", "branch", "mode", "kind")
ORDER = (("AB", "A"), ("AB", "B"), ("BA", "B"), ("BA", "A"))


def digest(b):
    return hashlib.sha256(b).hexdigest()


def read(p):
    return json.loads(Path(p).read_bytes())


def case_for(reports, suite, task, point, branch):
    task_info = read(reports / suite / task / "report.json")
    run = read(task_info["branches"][branch]["report"])
    return next(c for c in run["results"] if c["id"] == point)


def grouped(case):
    groups = defaultdict(list)
    for row in case["auto_route"]["results"]:
        if not row.get("artifact"):
            continue
        rec = read(row["artifact"])["input"]
        if key := decide.proof_group(rec):
            groups[key].append((row, rec))
    return groups


def select(reports, cohort):
    selected = []
    total = 0
    with cohort.open() as f:
        rows = [r for r in csv.DictReader(f) if r["stage"] == "proof_only"]
    for row in rows:
        point = (row["suite"], row["task"], row["input"])
        unknown = 0
        for branch in ("inline", "modular"):
            case = case_for(reports, *point, branch)
            raw = Path(case["vc"]["files"]["goal"]).read_bytes()
            for (mode, kind), pairs in grouped(case).items():
                n = sum(r["status"] == "UNKNOWN" for r, _ in pairs)
                unknown += n
                if not n:
                    continue
                names = [x for _, rec in pairs for x in rec["vc"]["proof_roots"]]
                bodies = root_bodies(raw, names)
                assert set(names) == bodies.keys()
                fam = list(parametric.families(bodies))
                divides = {k for k, v in bodies.items() if "÷" in v or "Z.quot " in v}
                exists = {k for k, v in bodies.items() if "EX " in v}
                if not fam and not divides.intersection(exists):
                    continue
                assert len(names) == len(pairs) == len(bodies)
                id_fields = dict(zip(KEYS, (*point, branch, mode, kind)))
                selected.append(dict(
                    **id_fields, original_unknown=n, vcs=len(pairs),
                    families=len(fam), members=sum(len(f.instances) for f in fam),
                    quotient_existentials=len(divides & exists),
                    goal_sha256=digest(raw),
                ))
        assert unknown == int(row["open_submitted"]), point
        total += unknown
    assert total == 444 and len(rows) == 24, "wrong comparison cohort"
    return sorted(selected, key=lambda s: (-s["quotient_existentials"] / s["vcs"],
                                         -s["original_unknown"], s["task"]))


def identifiers(log, count, sizes):
    """Additional per-root reporting after the stock whole-batch audit."""
    accepted = decide._verified_assumptions(log, count, sizes=sizes)
    preamble = "TESPEC_DECIDE_ASSUMPTIONS\n"
    section = log.split(preamble)[1]
    parts = section.split("TESPEC_LOCATE ")
    reports = parts[0].split("TESPEC_DECIDE_ROOT ")[1:]
    locate = "".join("TESPEC_LOCATE " + p for p in parts[1:])
    ids = []
    for report in reports:
        body = report.split("\n", 1)[1]
        single = preamble + "TESPEC_DECIDE_ROOT 0\n" + body + locate
        ids.append(decide._verified_assumptions(single, 1, sizes=sizes))
    assert sorted(set(x for row in ids for x in row)) == accepted
    return ids


def worker(reports, trial):
    fields = [trial[k] for k in KEYS]
    case = case_for(reports, *fields[:4])
    rows = grouped(case)[tuple(fields[4:])]
    raw = Path(case["vc"]["files"]["goal"]).read_bytes()
    assert digest(raw) == trial["goal_sha256"]
    assert parametric.TACTICS.count(SWITCH) == 1
    if trial["arm"] == "A":
        parametric.TACTICS = parametric.TACTICS.replace(SWITCH, CONTROL)
    else:
        assert trial["arm"] == "B"
    # Observe compiler inputs and output. Never feed them back as decisions.
    original = decide._compile_original
    partition = decide._proof_units
    current, captures = [], []

    def observe_units(*args, **kwargs):
        for group, roots, deadline in partition(*args, **kwargs):
            current[:] = roots
            yield group, roots, deadline

    def observe_compile(manifest, receipt, original_bytes, script, deadline, **kwargs):
        item = dict(roots=tuple(current), program_sha256=digest(script.encode()),
                    normalized_sha256=digest(script.replace(CONTROL, SWITCH).encode()),
                    projected_sites=script.count(CONTROL) + script.count(SWITCH))
        captures.append(item)
        log = original(manifest, receipt, original_bytes, script, deadline, **kwargs)
        item.update(log=log, compiler_sha256=kwargs["compiler_evidence"]["sha256"])
        return log

    decide._compile_original = observe_compile
    decide._proof_units = observe_units
    inputs = [v for _, v in rows]
    diagnostics = [{} for _ in inputs]
    with entry_dependency_cache():
        t = time.monotonic()
        results = decide.prove_original_batch(case, inputs, BUDGET, diagnostics=diagnostics)
        elapsed = time.monotonic() - t
    audit = {}
    for cap in captures:
        names = cap["roots"]
        if log := cap.get("log"):
            identities = identifiers(log, len(names), checked_sizes(case))
            checked = set(decide._batch_roots(log, names)) if len(names) > 1 else set(names)
        else:
            identities, checked = [[] for _ in names], set()
        for name, ids in zip(names, identities):
            audit[name] = dict(
                program_sha256=cap["program_sha256"], normalized_sha256=cap["normalized_sha256"],
                projected_sites=cap["projected_sites"], compiler_sha256=cap.get("compiler_sha256", ""),
                audit=("checked" if name in checked else "open") if cap.get("log") else "no_object",
                assumptions="|".join(ids),
            )
    trial_id = {k: trial[k] for k in (*KEYS, "order", "arm")}
    obligations = []
    for (row, rec), solution, note in zip(rows, results, diagnostics):
        root, = rec["vc"]["proof_roots"]
        details = audit.get(root, dict(program_sha256="", normalized_sha256="", projected_sites=0,
                                       compiler_sha256="", audit="not_started", assumptions=""))
        assert (details["audit"] == "checked") == bool(solution)
        if solution:
            assert solution["proof_program_sha256"] == details["program_sha256"]
            assert solution["goal_sha256"] == trial["goal_sha256"]
        reason = "checked" if solution else note["reason"]
        if not re.fullmatch("[a-zA-Z0-9_]+", reason):
            reason = "other"
        obligations.append(dict(**trial_id, vc=row["vc_index"], root=root, before=row["status"],
                                result="VALID" if solution else "UNKNOWN", reason=reason,
                                goal_sha256=trial["goal_sha256"], **details))
    recovered = sum(r["before"] == "UNKNOWN" and r["result"] == "VALID" for r in obligations)
    lost = sum(r["before"] == "VALID" and r["result"] == "UNKNOWN" for r in obligations)
    counts = Counter(r["result"] for r in obligations)
    summary = dict(**trial_id, budget_ms=BUDGET, wall_seconds=round(elapsed, 6), vcs=len(rows),
                   valid=counts["VALID"], unknown=counts["UNKNOWN"], recovered=recovered,
                   lost=lost, audited=sum(r["audit"] in ("checked", "open") for r in obligations),
                   objects=sum(bool(c.get("log")) for c in captures))
    return dict(summary=summary, roots=obligations)


def save(path, rows):
    if not rows:
        return
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path)
    parser.add_argument("cohort", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(args.reports, json.load(sys.stdin))))
        return
    args.output.mkdir(exist_ok=True, parents=True)
    selected = select(args.reports, args.cohort)
    print("Selected groups", len(selected), "VCs", sum(s["vcs"] for s in selected), flush=True)
    save(args.output / "cohort.csv", selected)
    trials, roots = [], []
    for spec in selected:
        for order, arm in ORDER:
            job = dict(spec, order=order, arm=arm)
            call = [sys.executable, "-B", str(Path(__file__)), str(args.reports),
                    str(args.cohort), str(args.output), "--worker"]
            child = subprocess.run(call, text=True, input=json.dumps(job),
                                   stdout=subprocess.PIPE, check=True)
            answer = json.loads(child.stdout)
            trials.append(answer["summary"])
            roots.extend(answer["roots"])
            save(args.output / "trials.csv", trials)
            save(args.output / "roots.csv", roots)
            print(spec["task"], spec["branch"], order, arm, trials[-1]["valid"],
                  "/", spec["vcs"], trials[-1]["wall_seconds"], flush=True)


if __name__ == "__main__":
    main()
