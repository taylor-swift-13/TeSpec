"""Measure residual proof demand by complete C invocation, independent of tactic success."""
import argparse
import collections
import csv
import io
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.auto_root_witnesses import propose_bodies, root_bodies
from spectest.auto_spatial_search import can_bind_fold
from spectest.qcp_import import assertion_parts, existential_names
from tools.benchmark import declaration_footprint as footprint, next_study, snapshot_study
from tools.benchmark import vc_transitions as vc
from tools.benchmark.effect_study import check, digest, read, sha, unique


def spatial_demand(goal):
    """Syntactic occurrence only. Different alternatives can use different binders."""
    return any(set(existential_names(part)) & set(re.findall(r"[A-Za-z_]\w*", part["spatial"]))
               for part in assertion_parts(goal))


def extract(source, delta):
    table = []
    study = snapshot_study if delta["schema"] == snapshot_study.SCHEMA else next_study
    check(delta["summary"] == study.summarize(delta, table=table)
          and sha(source / "manifest.json") == delta["run"]["manifest_sha256"], "driver cohort")
    plan = {(r["suite"], r["task"], r["input"]): int(r["open_submitted"])
            for r in table if r["stage"] == "proof_only"}
    inventory = footprint.cohort(delta)
    counts = collections.defaultdict(collections.Counter)
    arms = collections.defaultdict(set)
    for arm, prov, case in vc.cases(source):
        key = arm[:3]
        if key not in plan or case["status"] != "UNKNOWN":
            continue
        arms[key].add(arm[-1])
        goal, context = vc.context(prov, case)
        raw = Path(case["vc"]["files"]["goal"]).read_bytes()
        receipts = unique(case["auto_route"]["results"], lambda r: r["vc_index"])
        for i, item in enumerate(case["vc_results"]):
            if item["status"] != "UNKNOWN":
                continue
            row = inventory.pop((*arm, i))
            receipt = receipts[i]
            path = Path(receipt["artifact"])
            record = read(path)["input"]
            names = item["proof_roots"]
            check(vc.parent_status(case, item, receipt) == "UNKNOWN" and sha(path) == receipt["sha256"]
                  and digest([context, record]) == row["before_identity"]
                  and row["original_goal_sha256"] == goal and names == row["roots"].split()
                  and record["vc"]["goal"] == item["goal"], "unbound query")
            bodies = root_bodies(raw, names)
            check(set(names) == bodies.keys(), "unparsed original proposition")
            proposed = set(propose_bodies(bodies))
            folds = {name for name, body in bodies.items() if can_bind_fold(body)}
            counts[key].update(queries=1, roots=len(names), spatial_ex=int(spatial_demand(item["goal"])),
                               tuple_roots=len(proposed), fold_roots=len(folds),
                               intersection=len(proposed & folds))
    check(counts.keys() == plan.keys() and all(counts[k]["queries"] == plan[k] for k in plan),
          "missing open queries")
    return [dict(suite=s, task=t, input=i, arms=" ".join(sorted(arms[s, t, i])), **counts[s, t, i])
            for s, t, i in sorted(plan)]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("delta", type=Path)
    p.add_argument("table", type=Path)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    rows = extract(args.source, read(args.delta))
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if args.write:
        with args.table.open("x") as out:
            out.write(buf.getvalue())
    check(args.table.read_text() == buf.getvalue(), "changed proof demand")
    print(len(rows), "proof-only calls")
