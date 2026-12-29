"""Rebuild the paper's two paired experiments. No compiler or external checkout."""

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "benchmark"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_replay
import audit_runtime

CN = ROOT / "cn-qcp"
FE = ROOT / "formaleval"
OUT = ROOT / "comparison"
MODES = ("inline", "modular")


def check(ok, key):
    if not ok:
        raise ValueError(f"comparison mismatch: {key}")


def read(path):
    if path.suffix == ".jsonl":
        return list(map(json.loads, path.read_text().splitlines()))
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def unique(rows, *keys):
    items = {tuple(r[k] for k in keys): r for r in rows}
    check(len(items) == len(rows), keys)
    return items


def outcome(value):
    if value == "PASS":
        return "accept"
    if value in ("FAIL", "CRASH"):
        return "reject"
    return "open"


def pair_summary(rows, x, y):
    pairs = Counter((outcome(r[x]), outcome(r[y])) for r in rows)
    joint = sum(n for (a, b), n in pairs.items() if "open" not in {a, b})
    return {
        "inputs": len(rows),
        "cn_decided": sum(n for (a, _), n in pairs.items() if a != "open"),
        "qcp_decided": sum(n for (_, b), n in pairs.items() if b != "open"),
        "joint": joint,
        "different": joint - pairs["accept", "accept"] - pairs["reject", "reject"],
        "cn_qcp": {a + "_" + b: n for (a, b), n in pairs.items()},
    }


def legacy(auto):
    cn = read(CN / "replay/comparison.csv")
    qcp = unique(read(auto), "qcp_input_id", "strategy")
    previous = unique(read(CN / "auto-20261227.csv"), "qcp_input_id", "strategy")
    check(qcp.keys() == previous.keys(), "QCP matrix")
    changes = Counter()
    for k, a in qcp.items():
        b = previous[k]
        for name in (
            "group",
            "variant",
            "function",
            "input_sha256",
            "source_sha256",
            "expected",
            "expected_fault_code",
        ):
            check(b[name] == a[name], (name, k))
        if a["effective_status"] == "CRASH":
            check(a["fault_checked"] == "True", k)
        if b["effective_status"] != a["effective_status"]:
            changes[" ".join([k[1], b["effective_status"], a["effective_status"]])] += 1
    cases = read(CN / "cases.csv")
    pairs = unique(read(CN / "pairs.csv"), "pair_id")
    joined = []
    for c, r in zip(cases, cn, strict=True):
        key = c["pair_id"]
        p = pairs[key,]
        for name in (
            "group",
            "pair_id",
            "case_id",
            "scope",
            "input_sha256",
            "cn_function",
        ):
            check(c[name] == r[name], (name, key))
        x = {
            name: c[name]
            for name in (
                "group",
                "pair_id",
                "case_id",
                "scope",
                "qcp_input_id",
                "cn_function",
                "qcp_function",
            )
        }
        x.update(
            origin=p["cn_origin_kind"],
            cn=r["original_status"],
            adapted=r["compat_status"],
        )
        for mode in MODES:
            v = qcp[c["qcp_input_id"], mode]
            check(
                (v["group"], v["case"], v["function"], v["variant"], v["expected"])
                == (
                    c["group"],
                    c["case_id"],
                    c["qcp_function"],
                    p["qcp_variant"],
                    c["expected_tespec_" + mode],
                ),
                key,
            )
            check(
                p["qcp_sha256"]
                in (v["source_sha256"], v.get("original_source_sha256")),
                key,
            )
            x[mode] = v["effective_status"]
        joined.append(x)
    reviewed = [r for r in joined if r["scope"] == "source_reviewed"]
    stats = {
        "changes": changes,
        "reviewed_functions": len({(r["group"], r["cn_function"]) for r in reviewed}),
        "reviewed_groups": len({r["group"] for r in reviewed}),
        "reviewed_qcp_inputs": len({r["qcp_input_id"] for r in reviewed}),
    }
    for name, rows in (
        ("all", reviewed),
        ("original_cn", [r for r in reviewed if r["origin"] == "original_cn"]),
        (
            "constructed_paired",
            [r for r in reviewed if r["origin"] == "constructed_paired"],
        ),
    ):
        stats[name] = {
            f"{arm}_{mode}": pair_summary(rows, arm, mode)
            for arm in ("cn", "adapted")
            for mode in MODES
        }
        stats[name]["groups"] = len({r["group"] for r in rows})
        stats[name]["functions"] = len({(r["group"], r["cn_function"]) for r in rows})
        stats[name]["pairs"] = len({r["pair_id"] for r in rows})
        for col in ("cn", "adapted", *MODES):
            stats[name][col] = Counter(r[col] for r in rows)
    return joined, stats


def task_hits(rows, fn):
    counts = Counter(r["task"] for r in rows)
    hits = Counter(r["task"] for r in rows if fn(r))
    return [sum(hits.values()), len(hits), sum(hits[k] == n for k, n in counts.items())]


def assess(rows):
    a = {"points": len(rows), "tasks": len({r["task"] for r in rows})}
    for col in ("entry", "inline", "modular", "annotated", "cn", "diagnostic"):
        a[col] = Counter(r[col] for r in rows)
        a[col + "_decided"] = task_hits(rows, lambda r, c=col: outcome(r[c]) != "open")
    a["modular_to_annotated"] = Counter(
        r["modular"] + "_" + r["annotated"] for r in rows
    )
    if rows and all(r["cn"] for r in rows):
        for col in ("cn", "diagnostic", *MODES):
            a[col + "_detect"] = task_hits(rows, lambda r, c=col: r[c + "_detect"])
        for col in MODES:
            a[col + "_closed"] = task_hits(
                rows, lambda r, c=col: r[c + "_detect"] and r[c + "_closed_phases"]
            )
            a[col + "_original"] = pair_summary(rows, "cn", col)
            a[col + "_both"] = task_hits(
                rows, lambda r, c=col: r["cn_detect"] and r[c + "_detect"]
            )
            a[col + "_qcp_only"] = task_hits(
                rows, lambda r, c=col: not r["cn_detect"] and r[c + "_detect"]
            )
            a[col + "_negative"] = Counter(r["negative_" + col] for r in rows)
            a[col + "_missed"] = sum(
                r[col] == "PASS" and r["negative_" + col] == "PASS" for r in rows
            )
        a["both_tools_any"] = task_hits(
            rows,
            lambda r: r["cn_detect"] and (r["inline_detect"] or r["modular_detect"]),
        )
    return a


def transfer():
    sources = unique(read(FE / "sources.jsonl"), "task")
    meta = json.loads((FE / "alignment.json").read_bytes())
    runtime = unique(read(FE / "runtime/runtime.jsonl"), "task", "id", "variant")
    summary = unique(read(FE / "cases.csv"), "task", "id")
    rows = []
    plans = defaultdict(list)
    seen = set()
    reasons = defaultdict(Counter)
    transitions = Counter()
    for rec in read(FE / "results.jsonl"):
        k = rec["task"]
        pt = rec["point"]
        a = rec["checks"]
        key = (k, pt["id"])
        check(key not in seen, key)
        seen.add(key)
        source = sources[k,]
        note = meta["cases"][k]
        check(note["source"] == source["qcp"]["sha256"], k)
        plans[k].append(pt)
        r = {
            "task": k,
            "id": pt["id"],
            "basis": pt["basis"],
            "input_sha256": digest(pt["args"]),
            "unbound": rec["unbound"]["status"],
            **{m: x["status"] for m, x in a.items()},
        }
        check(
            rec["input_sha256"] == r["input_sha256"]
            and all(r.get(col, "") == v for col, v in summary[key].items()),
            key,
        )
        check(
            a.keys()
            == (
                {
                    "entry",
                    "inline",
                    "modular",
                    "annotated",
                    "negative_inline",
                    "negative_modular",
                }
                if source["cn"]
                else {"entry", "inline", "modular", "annotated"}
            ),
            key,
        )
        r.update(
            cn="",
            diagnostic="",
            same="",
            proof_changed=note["proof_changed"],
            context_changed=note["context_changed"],
        )
        for mode in ("inline", "modular", "annotated"):
            reasons[mode][a[mode]["reason"]] += 1
        if a["modular"]["reason"] == "modular_loop_missing_invariant":
            transitions[a["annotated"]["reason"]] += 1
        if source["cn"]:
            q = source["cn"]
            check(
                q["signature"] == source["qcp"]["signature"] and note["negative"], key
            )
            r["same"] = q["same_body"] and q["same_helpers"]
            arm = runtime[(*key, "cn")]
            chosen = "ghost_native" if (*key, "ghost_native") in runtime else "cn"
            if runtime[(*key, chosen)]["reason"] == "compile_failed":
                chosen = "ghost_repaired" if chosen == "ghost_native" else "repaired"
            for col, t in (("cn", arm), ("diagnostic", runtime[(*key, chosen)])):
                check(
                    t["input_sha256"] == r["input_sha256"]
                    and t["source_sha256"] == q["sha256"]
                    and t["function"] == q["function"],
                    key,
                )
                r[col] = t["status"]
                r[col + "_detect"] = t["status"] == "PASS" and t["negative_false"]
            for col in MODES:
                neg = a["negative_" + col]
                r[col + "_return_refuted"] = any(
                    v["status"] == "INVALID" and v["false_in_all_branches"]
                    for v in neg.get("returns", [])
                )
                r[col + "_other_open"] = any(
                    v == "UNKNOWN"
                    for k, v in neg.get("phases", {}).items()
                    if k != "postcondition"
                )
                r[col + "_closed_phases"] = neg.get("phases") == {
                    "precondition": "SAT",
                    "execution": "PASS",
                    "safety": "PASS",
                    "annotations": "PASS",
                    "postcondition": "FAIL",
                }
                r[col + "_detect"] = (
                    a[col]["status"] == "PASS"
                    and bool(a[col]["returns"])
                    and all(v["status"] == "VALID" for v in a[col]["returns"])
                    and r[col + "_return_refuted"]
                    and neg["status"] == "FAIL"
                    and neg.get("phases", {}).get("postcondition") == "FAIL"
                )
        rows.append(r)
    check(summary.keys() == seen and len(plans) == len(sources), "missing input")
    check(
        {(k, i) for k, i, m in runtime if m == "cn"}
        == {(r["task"], r["id"]) for r in rows if r["cn"]},
        "CN pairing",
    )
    for k, points in plans.items():
        check(digest(points) == meta["cases"][k]["points"], k)
    obs = FE / "observations"
    atoms = read(obs / "atoms.jsonl")
    scripts = unique(read(obs / "proofs.jsonl"), "task")
    for r in atoms:
        check((r["task"], r["id"]) in seen, r)
        if r["status"] == "OPEN":
            check(not r["theorem"] and not r["proof_sha256"], r)
            continue
        text = scripts[r["task"],]["script"].encode()
        sign = {"YES": "", "NO": "~ "}[r["status"]]
        statement = f"Example {r['theorem']} : {sign}({r['claim']})."
        check(
            hashlib.sha256(text).hexdigest() == r["proof_sha256"]
            and statement in text.decode().splitlines(),
            r,
        )
    queries = unique(read(obs / "queries.jsonl"), "task", "id", "side")
    expected = {
        (k, p["id"], "require") for k, pts in plans.items() for p in pts if "bind" in p
    }
    expected.update(
        (r["task"], r["id"], "ensure") for r in atoms if r["side"] == "ensure"
    )
    check(expected == queries.keys(), "ground queries")
    for row in rows:
        for s in ("require", "ensure"):
            q = queries.get((row["task"], row["id"], s))
            if q:
                if s == "require":
                    check(row["entry"] == q["direct"]["status"], row)
                row[s + "_direct"] = q["direct"]["status"]
                row[s + "_plain"] = q["plain"]["status"]
                row[s + "_reduced"] = q["reduced"]["status"]
    pairs = [r for r in rows if r["cn"]]
    stats = {
        "all": assess(rows),
        "pairs": assess(pairs),
        "same": assess([r for r in pairs if r["same"]]),
        "other": assess([r for r in pairs if not r["same"]]),
        "proof_only": assess(
            [r for r in rows if r["proof_changed"] and not r["context_changed"]]
        ),
        "basis": Counter(r["basis"] for r in rows),
        "reasons": reasons,
        "missing_invariant_after_annotation": transitions,
        "plain": Counter(
            r["side"] + "_" + r["plain"]["status"] for r in queries.values()
        ),
        "ground": Counter(
            "_".join([t["side"], t["direct"]["status"], t["reduced"]["status"]])
            for t in queries.values()
        ),
        "intervals": sum(t["interval"] for t in atoms),
        "atoms": Counter(r["side"] + "_" + r["status"] for r in atoms),
        "unbound": Counter({r["task"]: r["unbound"] for r in rows}.values()),
    }
    return rows, stats


def export(data):
    stream = io.StringIO()
    keys = list(dict.fromkeys(k for r in data for k in r))
    writer = csv.DictWriter(stream, keys, lineterminator="\n")
    writer.writeheader()
    writer.writerows(data)
    return stream.getvalue()


def declarations(frontends):
    base = ROOT.parent / "regression/qcp-398"
    contracts = unique(read(base / "contracts.csv"), "id")
    controls = unique(read(base / "cardinality/controls.csv"), "id")
    if frontends:
        signatures = []
        for (key,) in controls:
            data = (frontends / key / "contracts/unbound/frontend.json").read_bytes()
            h = hashlib.sha256(data).hexdigest()
            check(h == contracts[key,]["unbound_frontend.json_sha256"], key)
            c = json.loads(data)["contract"]
            signatures.append(
                {
                    "id": key,
                    "frontend": h,
                    "assertions": digest([c["require"], c["ensure"]]),
                }
            )
    else:
        signatures = read(OUT / "controls.csv")
    check(unique(signatures, "id").keys() == controls.keys(), "control IDs")
    for r in signatures:
        check(contracts[r["id"],]["unbound_frontend.json_sha256"] == r["frontend"], r)
    edits = ("flip_return", "flip_cell", "drop_cell")
    observed = [x for x in contracts.values() if x["observed"] == "ADMITTED"]
    eligible = [x for x in observed if any(x[k] for k in edits)]
    complete = [x for x in eligible if all(x[k] != "UNKNOWN" for k in edits)]

    def baseline(items):
        varied = {x["id"] for x in items if x["vary"] == "ADMITTED"}
        changed = {x["id"] for x in items if any(x[k] == "ADMITTED" for k in edits)}
        check(changed <= varied, "edited outcome missing from self-composition")
        return {
            "inputs": len(items),
            "edits": len(changed),
            "self_composition": len(varied),
        }

    pairs = unique(read(base / "review/pairs.csv"), "id")
    check(
        pairs.keys() == {k for k, v in contracts.items() if v["unbound"] == "ADMITTED"},
        "pair IDs",
    )

    def differences(field):
        return Counter(
            "return"
            if x[field] == "return"
            else "both"
            if "return" in x[field]
            else "storage"
            for x in pairs.values()
        )

    return signatures, {
        "observed": len(observed),
        "eligible": baseline(eligible),
        "decided_edits": baseline(complete),
        "controls": len(signatures),
        "distinct_assertions": len({r["assertions"] for r in signatures}),
        "differences": differences("difference"),
        "replayed_differences": differences("rerun_difference"),
    }


def evidence_hashes(auto):
    # Include the ground claims and the proof scripts, even if a change would
    # leave all aggregate counts identical. Each runtime has its own audit.
    files = [
        auto,
        FE / "inputs.json",
        FE / "witnesses.json",
        FE / "sources.jsonl",
        FE / "results.jsonl",
        FE / "cases.csv",
        FE / "alignment.json",
        *(
            FE / "observations" / name
            for name in ("queries.jsonl", "proofs.jsonl", "atoms.jsonl")
        ),
        CN / "replay/SHA256SUMS",
        FE / "runtime/manifest.json",
    ]
    return {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in files
    }


def check_reports(auto, directory):
    """Verify all fresh jobs against the engine used for the transfer experiment."""
    meta = json.loads((FE / "alignment.json").read_bytes())
    for i, row in enumerate(read(auto)):
        d = directory / str(i)
        report = (d / "out/report.json").read_bytes()
        raw_job = (d / "job.json").read_bytes()
        job = json.loads(raw_job)
        check(hashlib.sha256(report).hexdigest() == row["report_sha256"], d)
        payload = json.loads(report)
        p = payload["provenance"]
        check(
            p["binary_sha256"] == meta["executor_sha256"]
            and p["runtime_source_sha256"] == meta["runtime_source_sha256"]
            and payload["layout"].get("original_job_sha256", p["job_sha256"])
            == hashlib.sha256(raw_job).hexdigest()
            == row["job_sha256"],
            d,
        )
        v = payload["vc_policy"]
        check(
            v["backend"] == "auto"
            and v["execution_strategy"] == row["strategy"]
            and v["call_vc"]
            and v["assertion_vc"]
            and v["loop_unroll_limit"] == v["call_depth_limit"] == 64
            and v["smt_timeout_ms"] == 2000
            and v["rocq_timeout_ms"] == 20000
            and job["qcp"]["timeout_seconds"] == 30,
            d,
        )


def build(auto, frontends=None):
    signatures, measures = declarations(frontends)
    a, counts = legacy(auto)
    b, extra = transfer()
    tasks = []
    for suite, rows in (("CN", a), ("FormalEval", b)):
        groups = defaultdict(list)
        for r in rows:
            groups[r.get("group", r.get("task"))].append(r)
        for k, items in sorted(groups.items()):
            scoped = (
                [x for x in items if x.get("scope") == "source_reviewed"]
                if suite == "CN"
                else [x for x in items if x["cn"]]
            )
            tasks.append(
                {
                    "suite": suite,
                    "task": k,
                    "inputs": len(items),
                    "paired_inputs": len(scoped),
                    "paired_targets": len({x.get("cn_function", k) for x in scoped}),
                    "cn_decided": sum(outcome(x["cn"]) != "open" for x in scoped),
                    **{
                        s + "_decided": sum(outcome(x[s]) != "open" for x in scoped)
                        for s in MODES
                    },
                }
            )
    stats = {
        "tasks": len(tasks),
        "declarations": measures,
        "inputs_sha256": evidence_hashes(auto),
        "targets": sum(r["paired_targets"] for r in tasks),
        "legacy": counts,
        "transfer": extra,
    }
    return {
        "summary.json": json.dumps(stats, sort_keys=True, indent=2) + "\n",
        "tasks.csv": export(tasks),
        "controls.csv": export(signatures),
        "legacy.csv": export(a),
        "transfer.csv": export(b),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    p.add_argument(
        "--frontends",
        type=Path,
        help="recheck control hashes against an exported declaration batch",
    )
    p.add_argument(
        "--reports",
        type=Path,
        help="also verify a paired_auto work directory against the archived report hashes",
    )
    args = p.parse_args()
    if args.reports:
        check_reports(OUT / "auto.csv", args.reports)
    if args.write and not args.frontends and not (OUT / "controls.csv").exists():
        p.error("initial archive requires --frontends")
    audit_replay.audit()
    audit_runtime.audit()
    artifacts = build(OUT / "auto.csv", args.frontends)
    for k, text in artifacts.items():
        path = OUT / k
        if args.write:
            path.write_text(text)
        else:
            check(path.read_text() == text, path)
    s = json.loads(artifacts["summary.json"])
    print(s["tasks"], "task groups,", s["targets"], "paired targets")
    print(
        "Legacy",
        s["legacy"]["all"]["adapted_inline"],
        s["legacy"]["all"]["adapted_modular"],
    )
    print(
        "FormalEval", s["transfer"]["pairs"]["points"], "pairs", s["transfer"]["atoms"]
    )


if __name__ == "__main__":
    main()
