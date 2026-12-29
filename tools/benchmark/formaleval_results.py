"""Freeze checked input plans, declarations, observations and per-mode evidence."""

import argparse
import csv
import json
import shutil
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import core, qcp_import
from tools.benchmark.formaleval_annotated import _audit, annotated_index
from tools.benchmark.formaleval_annotated import _digest as digest
from tools.benchmark.formaleval_controls import negative
from tools.benchmark.formaleval_qcp import proposed
from tools.benchmark.formaleval_sources import DEFAULT_ROOT, build_index
from tools.qcp_regression import sha


def read(path):
    return json.loads(path.read_bytes())


def check(condition, context):
    if not condition:
        raise ValueError(f"evidence mismatch at {context}")


def collect_mode(folder, mode, source, executor, points, runtime):
    d = folder / mode
    actual = read(d / "actual.json")
    binds = [p["bind"] for p in points if "bind" in p]
    check(
        list(actual)
        == [b["id"] for b in binds] + [p["id"] for p in points if "blocked" in p],
        d,
    )
    for p in points:
        if "blocked" in p:
            check(
                actual[p["id"]]
                == {"status": "UNSUPPORTED_BIND", "reason": p["blocked"]},
                d,
            )
    if not binds:
        return actual
    file = d / "out/report.json"
    report = read(file)
    if mode == "entry":
        check(
            report["executor_sha256"] == executor and report["source_sha256"] == source,
            file,
        )
    else:
        job = d / "job.json"
        origin = report["provenance"]
        policy = report["vc_policy"]
        check(
            origin["binary_sha256"] == executor
            and origin["source_sha256"] == source
            and origin["job_sha256"] == sha(job),
            job,
        )
        check(
            read(job)["binds"] == binds and read(job)["qcp"]["timeout_seconds"] == 30,
            job,
        )
        runtime.add(origin["runtime_source_sha256"])
        check(
            len(runtime) == 1
            and policy["backend"] == "auto"
            and policy["execution_strategy"] == mode
            and policy["call_vc"]
            and policy["assertion_vc"]
            and policy["loop_unroll_limit"] == policy["call_depth_limit"] == 64
            and policy["smt_timeout_ms"] == 2000
            and policy["rocq_timeout_ms"] == 20000,
            job,
        )
    fingerprint = sha(file)
    for b, t in zip(binds, report["results"], strict=True):
        check(t["id"] == b["id"], file)
        a = actual[b["id"]]
        check(
            all(t[k] == v for k, v in a.items())
            and t["status"] == a["status"]
            and t["reason"] == a["reason"],
            file,
        )
        if mode == "entry":
            check(
                t["execution"] == "NOT_RUN"
                and t["bind"] == dict(b, law={"entry": True}),
                file,
            )
            check(
                sha(d / "out/contracts" / b["id"] / "frontend.json")
                == read(folder / "plan.json")["export"],
                file,
            )
        else:
            check(t["arguments"] == b["args"] and t["bindings"] == b["values"], file)
            returns = [v for v in t.get("vc_results", []) if v["kind"] == "return"]
            verified = []
            for v in returns:
                parts = qcp_import.assertion_parts(v["goal"])
                false = bool(parts) and all(
                    "prop_false" in qcp_import.split_top(b["pure"], ";") for b in parts
                )
                verified.append(
                    {
                        "status": v["status"],
                        "false_in_all_branches": false,
                        "goal_sha256": digest(v["goal"]),
                    }
                )
            a["returns"] = verified
            if a["status"] == "PASS":
                check(verified and all(v["status"] == "VALID" for v in verified), file)
            if t.get("generated_source_sha256"):
                check(
                    sha(Path(t["generated_source"])) == t["generated_source_sha256"],
                    file,
                )
        a["report_sha256"] = fingerprint
    return actual


def collect(base, root, binary):
    rows = build_index(root)
    primary = base / "qcp"
    annotated = base / "annotated"
    controls = base / "neg"
    check(read(primary / "index.json") == rows, primary)
    other, proof = annotated_index(root, rows)
    _audit(
        argparse.Namespace(out=annotated, primary=primary, root=root, binary=binary),
        rows,
        other,
        proof,
    )
    executor = sha(binary)
    runtime = set()
    cases = []
    for r in rows:
        k = r["task"]
        q = r["qcp"]
        folder = primary / k
        alignment = proof["cases"][k]
        data = read(folder / "plan.json")
        expected = proposed(
            root, r, read(folder / "source/contracts/unbound/frontend.json")["contract"]
        )
        check(data["points"] == expected and alignment["points"] == digest(expected), k)
        direct = folder / "source/report.json"
        [entry] = read(direct)["results"]
        check(
            entry["execution"] == "NOT_RUN"
            and (entry["status"], entry["reason"]) == (data["entry"], data["reason"]),
            direct,
        )
        unbound = {s: entry[s] for s in ("status", "reason")} | {
            "report_sha256": sha(direct)
        }
        modes = {
            s: collect_mode(folder, s, data["source"], executor, expected, runtime)
            for s in ("entry", "inline", "modular")
        }
        modes["annotated"] = collect_mode(
            annotated / k,
            "modular",
            alignment["annotated"],
            executor,
            expected,
            runtime,
        )
        if r["cn"]:
            copy = controls / k
            mutation = negative((root / q["path"]).read_bytes().decode(), q)
            ms = sha256(mutation.encode()).hexdigest()
            check(
                ms == sha(copy / Path(q["path"]).name)
                and read(copy / "plan.json") == dict(data, source=ms),
                copy,
            )
            alignment["negative"] = ms
            for s in ("inline", "modular"):
                modes["negative_" + s] = collect_mode(
                    copy, s, ms, executor, expected, runtime
                )
        for point in expected:
            ident = point["id"]
            cases.append(
                {
                    "task": k,
                    "point": point,
                    "input_sha256": digest(point["args"]),
                    "unbound": unbound,
                    "checks": {s: t[ident] for s, t in modes.items()},
                }
            )
    [proof["runtime_source_sha256"]] = runtime
    return rows, proof, cases


def write(base, root, binary, out):
    rows, proof, cases = collect(base, root, binary)
    out.mkdir(exist_ok=True, parents=True)
    for key, items in (("sources", rows), ("results", cases)):
        (out / f"{key}.jsonl").write_text(
            "".join(
                json.dumps(i, ensure_ascii=False, separators=(",", ":")) + "\n"
                for i in items
            )
        )
    (out / "alignment.json").write_text(json.dumps(proof, indent=2) + "\n")
    fields = [
        "task",
        "id",
        "basis",
        "input_sha256",
        "unbound",
        "entry",
        "inline",
        "modular",
        "annotated",
        "negative_inline",
        "negative_modular",
    ]
    with (out / "cases.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        for c in cases:
            writer.writerow(
                {
                    "task": c["task"],
                    "id": c["point"]["id"],
                    "basis": c["point"]["basis"],
                    "input_sha256": c["input_sha256"],
                    "unbound": c["unbound"]["status"],
                    **{s: r["status"] for s, r in c["checks"].items()},
                }
            )
    src = base / "intervals"
    target = out / "observations"
    target.mkdir(exist_ok=True)
    records = src / "atoms.jsonl"
    shutil.copyfile(records, target / records.name)
    records_by_point = []
    for a, b in zip(
        (src / "queries.jsonl").read_text().splitlines(),
        (src / "plain/queries.jsonl").read_text().splitlines(),
        strict=True,
    ):
        x, y = json.loads(a), json.loads(b)
        check(all(x[k] == y[k] for k in ("task", "id", "side", "direct")), x)
        records_by_point.append(x | {"plain": y["reduced"]})
    (target / "queries.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in records_by_point)
    )
    generated = {}
    for r in map(json.loads, records.read_text().splitlines()):
        if r["theorem"]:
            name = "Observe_" + r["task"] + ".v"
            check(sha(src / name) == r["proof_sha256"], name)
            generated[r["task"]] = (src / name).read_text()
    (target / "proofs.jsonl").write_text(
        "".join(
            json.dumps({"task": k, "script": v}) + "\n"
            for k, v in sorted(generated.items())
        )
    )
    print(len(rows), "tasks", len(cases), "points")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--binary", type=Path, default=core.bundled_qcp_binary())
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    write(**vars(p.parse_args()))
