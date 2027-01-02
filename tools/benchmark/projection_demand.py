"""Replay spatial quotation requests on archived Auto query receipts, without Rocq.

An invocation counts one reconstructed call to _compile_original. Charge
the original goal and UTF-8 suffix on every request. Calls and arms count
the fixed run and the extra retries separately. These are source volumes.
Process counts, solver outcomes and timings are outside this replay.
--verify replays the raw archive, --audit only checks the portable receipts,
their public cohort and the arithmetic.
"""
import argparse
import json
import sys
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_projection as projection
from spectest.auto_vc import path_record
from tools.benchmark import continuation_study as continuation, vc_transitions as vc, word_replay
from tools.benchmark.effect_study import check, digest, read, sha, unique

FIRST = ROOT / "paper/evidence/folds.json"
RETRY = FIRST.with_name("folds-resumed.json")
STAGES = ("fixed", "retry")


def cohort():
    panel, retry = continuation.baseline(FIRST), read(RETRY)
    check(retry["first_sha256"] == sha(FIRST) and retry["summary"] ==
          continuation.summarize(retry, panel, []), "continuation")
    expected = {}
    for r in panel["inputs"]:
        key = r["suite"], r["task"], r["input"]
        batch = retry["batches"].get(continuation.task(r), {})
        for stage, result in zip(STAGES, (r["repeat"], batch.get("results", {}).get(r["input"]))):
            if result:
                for arm in continuation.pair.ARMS:
                    expected[stage, *key, arm] = (r["runtime_sha256"], result[arm], result[arm + "_reason"])
    return panel, retry, expected


def attempts(source, panel, retry):
    for key, prov, case in word_replay.archived(source / "final", panel):
        yield ("fixed", *key), prov, case
    for name, batch in retry["batches"].items():
        for i, job in enumerate(batch["jobs"], 1):
            path = source / "retries" / name / f"retry-{i}" / "report.json"
            check(sha(path) == job["retry_sha256"], path)
            report = read(path)
            for arm in continuation.pair.ARMS:
                branch = report["branches"][arm]
                raw = Path(branch["report"])
                data = read(raw)
                cases = unique(data["results"], lambda c: c["id"])
                check(cases.keys() == set(job["inputs"]) and not branch["itp"].get("model_calls"), raw)
                stamp = sha(raw)
                for k, case in cases.items():
                    check(stamp == batch["retry"][k][arm]["report_sha256"], raw)
                    yield ("retry", *name.split("/"), k, arm), data["provenance"], case


def requested(obj):
    """Reconstruct auto_route.solve after checking ownership in extract.

    A kernel decision replaces the earlier status and supported flag, retaining
    only prior_reason. Exclude direct guard proofs and every supported heap
    outcome that can be deferred. An unsupported import is the remaining route.
    """
    if "prior_reason" not in obj:
        return obj["status"] == "UNKNOWN" and obj.get("supported") is False
    if "projection" in obj:
        return True
    check(obj["certificate"] == "KERNEL_CHECKED", "unexplained replaced decision")
    return obj["prior_reason"].partition(":")[0] not in {
        "result_projection", "counterexample_query_sat", "solver_unknown",
        "local_stack_frame_requires_original_obligation_check", "list_path_contradiction_not_established",
    }


def replay(case, record):
    """Run production _plan and all other preflight checks, trapping the exact payload."""
    contexts = []

    class Boundary(Exception):
        pass

    def capture(manifest, receipt, raw, suffix, deadline, **kwargs):
        raise Boundary(raw, suffix.encode())

    with patch.object(projection, "_check_context", lambda r, plans: contexts.append(plans)), \
            patch.object(projection, "_compile_original", capture):
        try:
            projection._project(case, record, 1)
        except Boundary as stop:
            raw, script = stop.args
        except (projection.Unsupported, SyntaxError) as exc:
            # Never count a malformed frozen goal or a missing file as an
            # ordinary plan rejection. Missing provenance must fail the audit.
            if contexts and str(exc) != "projection_scope_size":
                raise
            return None
        else:
            raise ValueError("missing projection boundary")
    plans, = contexts
    blocked = without_prop = ""
    try:
        projection._check_context(record, plans)
    except projection.Unsupported as exc:
        blocked = str(exc).partition(":")[0]
        # Attribute a rejection to PROP only if keeping LOCAL and direct
        # stores while blanking PROP restores import. Never solve this control.
        control = [(side, replace(b, pure=[]), idx, local, w) for side, b, idx, local, w in plans]
        try:
            projection._check_context(record, control)
        except projection.Unsupported as other:
            without_prop = str(other).partition(":")[0]
    return dict(goal_sha256=sha256(raw).hexdigest(), goal_bytes=len(raw),
                program_sha256=sha256(script).hexdigest(), program_bytes=len(script),
                blocked=blocked, without_prop=without_prop)


def request(case, obj):
    success = "projection" in obj
    check(success == (obj.get("decision_backend") == "rocq-reduction-and-heap"), "projection receipt")
    row = replay(case, obj["input"]) if requested(obj) else None
    if success:
        prior = obj["projection"]
        check(row and not row["blocked"] and obj["status"] == "VALID"
              and row["goal_sha256"] == prior["goal_sha256"]
              and row["program_sha256"] == sha256(prior["program"].encode()).hexdigest(),
              "lost or changed successful projection")
    if row:
        return dict(row, success=success)


def extract(source, panel, retry, expected):
    remaining = expected.copy()
    inventory, rows = [], []
    for key, prov, case in attempts(source, panel, retry):
        check(prov["binary_sha256"] == panel["fixed"]["binary_sha256"] and remaining.pop(key) ==
              (prov["runtime_source_sha256"], case["status"], case["reason"]), key)
        route = case.get("auto_route", {})
        native = case.get("vc_results", [])
        items = unique(route.get("results", []), lambda r: r["vc_index"])
        check(len(items) == route.get("attempted", 0) and items.keys() ==
              {i for i, v in enumerate(native) if "auto_decision" in v}, "decision inventory")
        for i, item in items.items():
            path = Path(item["artifact"])
            check(sha(path) == item["sha256"], path)
            obj = read(path)
            original = native[i].copy()
            vc.parent_status(case, original, item)
            original.pop("auto_decision")
            original["status"] = original.pop("original_status")
            check(all(obj.get(k) == item.get(k) for k in
                      ("status", "vc_index", "certificate", "reason", "decision_backend"))
                  and obj["input"] == path_record(case["target_layout"], original)
                  and any(route["proof_root_vc_indices"].get("proof_of_" + r) == i
                          for r in original["proof_roots"]), path)
            inventory.append(((*key, i), item["sha256"]))
            if row := request(case, obj):
                rows.append(dict(key=[*key, i], receipt_sha256=item["sha256"], **row))
    check(not remaining, "missing archived branch")
    queries = Counter(k[0] for k, _ in inventory)
    return dict(inventory_sha256=digest(sorted(inventory)), queries={s: queries[s] for s in STAGES},
                rows=sorted(rows, key=lambda r: r["key"]))


def totals(rows):
    goal = sum(r["goal_bytes"] for r in rows)
    script = sum(r["program_bytes"] for r in rows)
    return dict(invocations=len(rows), goal_bytes=goal, program_bytes=script, total_bytes=goal + script,
                calls=len({tuple(r["key"][:-2]) for r in rows}), arms=len({tuple(r["key"][:-1]) for r in rows}),
                successes=sum(r["success"] for r in rows))


def summarize(data, expected):
    rows = data["rows"]
    unique(rows, lambda r: tuple(r["key"]))
    check(continuation.valid_hash(data["inventory_sha256"]) and set(data["queries"]) == set(STAGES)
          and all(type(n) is int and n >= 0 for n in data["queries"].values()), "inventory")
    for row in rows:
        *arm, idx = row["key"]
        check(tuple(arm) in expected and type(idx) is int and idx >= 0
              and all(continuation.valid_hash(row[k + "_sha256"]) for k in ("receipt", "goal", "program"))
              and all(type(row[k]) is int and row[k] > 0 for k in ("goal_bytes", "program_bytes"))
              and isinstance(row["blocked"], str) and isinstance(row["without_prop"], str)
              and (row["blocked"] or not row["without_prop"]) and type(row["success"]) is bool
              and not (row["blocked"] and row["success"]), row["key"])
    result = {}
    for stage in (*STAGES, "cumulative"):
        part = [r for r in rows if stage == "cumulative" or r["key"][0] == stage]
        rejected = [r for r in part if r["blocked"]]
        queries = sum(data["queries"].values()) if stage == "cumulative" else data["queries"][stage]
        check(queries >= len(part), "more requests than queries")
        result[stage] = dict(queries=queries, receipts_sha256=digest(part),
                             before=totals(part), removed=totals(rejected),
                             after=totals([r for r in part if not r["blocked"]]),
                             restored_without_prop=sum(not r["without_prop"] for r in rejected),
                             reasons=dict(Counter(r["blocked"] for r in rejected)))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    p.add_argument("--source", type=Path, help="parent of final/, callbacks/ and retries/")
    mode = p.add_mutually_exclusive_group(required=True)
    for flag in ("write", "verify", "audit"):
        mode.add_argument("--" + flag, action="store_true")
    args = p.parse_args()
    panel, retry, expected = cohort()
    header = dict(schema="tespec-projection-demand/v1", first_sha256=sha(FIRST), retry_sha256=sha(RETRY),
                  runner_sha256=sha(Path(__file__)), projection_sha256=sha(Path(projection.__file__)),
                  importer_sha256=sha(Path(projection.qcp.__file__)))
    if args.audit:
        data = read(args.evidence)
        check(all(data[k] == v for k, v in header.items()), "header")
    else:
        if args.source is None:
            p.error("provide --source to replay the raw archive")
        data = dict(header, **extract(args.source, panel, retry, expected))
        data["summary"] = summarize(data, expected)
        if args.write:
            with args.evidence.open("x") as out:
                out.write(json.dumps(data, indent=2) + "\n")
        check(read(args.evidence) == data, "raw replay")
    check(data["summary"] == summarize(data, expected), "totals")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
