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
from spectest.auto_definitions import split_operator, unparen
from spectest.auto_root_witnesses import propose_bodies, root_bodies
from spectest.auto_spatial_search import can_bind_fold
from spectest.heap_encoding import Unsupported
from spectest.qcp_import import assertion_parts, existential_names
from tools.benchmark import declaration_footprint as footprint, next_study, snapshot_study
from tools.benchmark import vc_transitions as vc
from tools.benchmark.effect_study import check, digest, read, sha, unique


def spatial_demand(goal):
    """Syntactic occurrence only. Different alternatives can use different binders."""
    return any(set(existential_names(part)) & set(re.findall(r"[A-Za-z_]\w*", part["spatial"]))
               for part in assertion_parts(goal))


def _choices(text, op):
    pending = [text]
    while pending:
        arm = unparen(pending.pop())
        parts = split_operator(arm, op)
        if parts:
            pending.extend(parts)
        else:
            yield arm


def root_shape(body):
    """Count syntax, not resource equivalence or a cause of proof failure.

    Compare each outer disjunct separately. Every pair of top-level assertion
    alternatives must exhibit the change. Count |-> including |->_ and the
    combined occurrences of *Array.full and *Array.seg, ignoring quoted text.
    Leave incomplete or nested entailments out of the comparable denominator.
    """
    body = re.sub(r'"[^"]*"|“[^”]*”', " quoted ", body)
    fewer = more = True
    try:
        for arm in _choices(body, r"\/"):
            pair = split_operator(arm, "|--")
            if not pair or arm.count("|--") != 1:
                return None
            left, right = (list(_choices(side, "||")) for side in pair)
            if any(not s or "||" in s for s in left + right):
                return None
            fewer &= min(s.count("|->") for s in left) > max(s.count("|->") for s in right)
            more &= max(map(_arrays, left)) < min(map(_arrays, right))
    except Unsupported:
        return None
    return fewer, more


def _arrays(text):
    return len(re.findall(r"\b\w*Array\.(?:full|seg)(?![\w'])", text))


def extract(source, delta, *, shape_table=None):
    table = []
    study = snapshot_study if delta["schema"] == snapshot_study.SCHEMA else next_study
    check(delta["summary"] == study.summarize(delta, table=table)
          and sha(source / "manifest.json") == delta["run"]["manifest_sha256"], "driver cohort")
    plan = {(r["suite"], r["task"], r["input"]): int(r["open_submitted"])
            for r in table if r["stage"] == "proof_only"}
    inventory = footprint.cohort(delta)
    counts = collections.defaultdict(collections.Counter)
    shapes = collections.defaultdict(collections.Counter)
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
            if shape_table is not None:
                for name in names:
                    result = root_shape(bodies[name])
                    fewer, more = result or (False, False)
                    shapes[arm].update(roots=1, comparable=int(result is not None),
                                       fewer_cells=int(fewer), more_arrays=int(more),
                                       both=int(fewer and more))
            proposed = set(propose_bodies(bodies))
            folds = {name for name, body in bodies.items() if can_bind_fold(body)}
            counts[key].update(queries=1, roots=len(names), spatial_ex=int(spatial_demand(item["goal"])),
                               tuple_roots=len(proposed), fold_roots=len(folds),
                               intersection=len(proposed & folds))
    check(counts.keys() == plan.keys() and all(counts[k]["queries"] == plan[k] for k in plan),
          "missing open queries")
    if shape_table is not None:
        shape_table.extend(dict(suite=s, task=t, input=i, arm=a, **shapes[s, t, i, a])
                           for s, t, i, a in sorted(shapes))
    return [dict(suite=s, task=t, input=i, arms=" ".join(sorted(arms[s, t, i])), **counts[s, t, i])
            for s, t, i in sorted(plan)]


def binding_inventory(source):
    """Count proposed splits, including arms that never reached the proof queue."""
    rows = {}
    for key, prov, case in vc.cases(source):
        guards = [g for g in case.get("vc_results", ()) if g.get("binding_guard")]
        state = case.get("instance") or {}
        check(len(guards) == state.get("binding_proposals", 0), "missing call guard")
        if not guards:
            continue
        goal, _ = vc.context(prov, case)
        names = [name for g in guards for name in g["proof_roots"]]
        roots = root_bodies(Path(case["vc"]["files"]["goal"]).read_bytes(), names)
        check(set(names) == roots.keys() and
              all(g["kind"] == "partial_solve" and g["proof_roots"] and
                  "SEP[" in g["path"] and "SEP[" in g["goal"] for g in guards),
              "missing split or original proof root")
        check(key not in rows, "duplicate call")
        rows[key] = dict(guards=len(guards), valid=sum(g["status"] == "VALID" for g in guards),
                         status=case["status"], goal_sha256=goal,
                         state_sha256=digest([state.get(k) for k in
                             ("initial_memory", "return_count", "return_value", "final_memory")]))
    return [dict(zip(("suite", "task", "input", "arm"), k), **rows[k]) for k in sorted(rows)]


def check_table(path, rows, write):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if write:
        with path.open("x") as out:
            out.write(buf.getvalue())
    check(path.read_text() == buf.getvalue(), "changed proof demand")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("delta", type=Path)
    p.add_argument("table", type=Path)
    p.add_argument("--shape-table", type=Path,
                   help="also compare cell and array occurrences across every alternative per arm")
    p.add_argument("--bindings", type=Path, help="include every call split with a binding guard")
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    shapes = [] if args.shape_table else None
    rows = extract(args.source, read(args.delta), shape_table=shapes)
    check_table(args.table, rows, args.write)
    if args.shape_table:
        check_table(args.shape_table, shapes, args.write)
    if args.bindings:
        check_table(args.bindings, binding_inventory(args.source), args.write)
    print(len(rows), "proof-only calls")
