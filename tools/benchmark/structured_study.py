"""Rebuild paired declaration counts, or replay the public jobs with Rocq."""

import argparse
import csv
import hashlib
import io
import json
import shutil
import subprocess
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.comparison import FE, check, digest, read, unique
from tools.benchmark.finite_study import ARCHIVE, jsonl, load, sha

DEST = FE / "structured"
SUPPORT = ROOT / "runtime/tespec"
KEY = ("task", "id", "side")


def category(r):
    if r["status"] != "UNKNOWN":
        return "decided"
    k = r["reason"].split(":")[0]
    if k == "unsupported_finite_function":
        return "function"
    if k == "unsupported_binding_type":
        return "nested"
    if k in ("late_definition_import", "missing_definition_module"):
        return "context"
    return "budget" if k == "quantifier_expansion_budget" else "expression"


def prepare(a):
    from tools.benchmark.formaleval_qcp import build_index, prepare as export

    rows = build_index(a.root)
    check(rows == read(FE / "sources.jsonl"), "declaration population")
    out = a.batch / "qcp"
    out.mkdir(parents=True)
    with ProcessPoolExecutor(a.jobs) as pool:
        list(pool.map(export, [(a.root, out, r, a.binary, a.runtime) for r in rows]))
    (a.batch / "finite").mkdir()
    shutil.copyfile(ARCHIVE / "queries.jsonl", a.batch / "finite/queries.jsonl")
    subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("formaleval_jobs.py")),
            str(a.batch),
            "--root",
            str(a.root),
            "--runtime",
            str(a.runtime),
            "--binary",
            str(a.binary),
            "--jobs",
            str(a.jobs),
        ],
        check=True,
    )


def compile_proofs(a, scripts):
    """Independently recompile exactly the used modules, then check the graph."""
    from spectest import core

    out = a.batch / "checked"
    out.mkdir()
    flags = list(core._runtime_load_paths(a.runtime / "SeparationLogic"))
    graph = {}
    for item in scripts:
        for k, h in item["modules"].items():
            check(graph.setdefault(k, h) == h, k)
    files = []
    for k, h in graph.items():
        prefix, _, name = k.rpartition(".")
        dest = out
        if prefix:
            src = core._runtime_coq_module(k, a.runtime)
            dest = out / prefix.replace(".", "/")
            dest.mkdir(parents=True, exist_ok=True)
            if str(dest) not in flags:
                flags.extend(["-R", str(dest), prefix])
        else:
            src = a.root / "input/humaneval" / (name + ".v")
        check(src and sha(src) == h, k)
        files.append(Path(shutil.copyfile(src, dest / (name + ".v"))))

    def compile_file(path):
        result = subprocess.run(
            ["coqc", "-q", *flags, path.name],
            cwd=path.parent,
            capture_output=True,
            text=True,
            timeout=90,
        )
        check(result.returncode == 0, (path.name, result.stderr[-200:]))
        if path.stem.startswith("Checked_"):
            check(
                result.stdout.splitlines().count("Closed under the global context")
                == path.read_text().count("Print Assumptions "),
                path.name,
            )

    for name in ("GroundIntervals.v", "GroundRelations.v"):
        compile_file(Path(shutil.copyfile(SUPPORT / name, out / name)))
    for path in files:
        compile_file(path)
    targets = []
    for item in scripts:
        path = out / ("Checked_" + item["task"] + ".v")
        path.write_text(item["script"])
        targets.append(path)
    with ThreadPoolExecutor(a.jobs) as pool:
        list(pool.map(compile_file, targets))
    subprocess.run(
        ["coqchk", "-silent", *flags, *(p.stem for p in targets)], cwd=out, check=True
    )


def exclusions(batch):
    """Retain the original verdict. Vary only the footprint in a separate job."""
    from tools.contract_regression import check as run

    for path in sorted((batch / "public").glob("*/job.json")):
        task = path.parent.name
        serial = batch / "serial" / task / "report.json"
        report = load(serial if serial.exists() else path.parent / "report.json")
        rejected = {
            r["id"]: r
            for r in report["results"]
            if "law" in r and r["status"] == "FAIL"
        }
        if not rejected:
            continue
        job = load(path)
        out = batch / "controls" / task
        binds = [
            {k: v for k, v in r["bind"].items() if k != "memory"}
            for r in rejected.values()
        ]
        opened = run(job | {"binds": binds}, out / "open")
        for result in opened:
            ident = result["id"]
            original = rejected[ident]
            row = dict(
                task=task,
                id=ident,
                open=result["status"],
                negated=[
                    p["fact"]
                    for p in original.get("ground_evidence", {}).get("claims", [])
                    if p["status"] == "NO" and p["side"] == "require"
                ],
            )
            if result["status"] == "PASS":
                domain = dict(result["witness"]["initial_bytes"])
                b = original["bind"]
                subset = [c for c in b["memory"] if c["address"] in domain]
                row["outside"] = [c for c in b["memory"] if c["address"] not in domain]
                [trial] = run(
                    job | {"binds": [b | {"memory": subset}]},
                    out / ("restricted_" + ident),
                )
                row["restricted"] = trial["status"]
            yield row


def check_witness(result, layout):
    """The reduction must return the exact binding, including undefined bytes."""
    from spectest.contract_query import _snapshot
    from spectest.contract_footprint import UNINITIALIZED

    b, w = result["bind"], result["witness"]
    cells = _snapshot(b["memory"], layout)
    observed = w["initial_bytes"]
    expected = {addr: None if v == UNINITIALIZED else v for addr, v in cells.items()}
    check(
        w["args"] == b["args"]
        and w["values"] == b["values"]
        and len(observed) == len(expected)
        and dict(observed) == expected
        and w.get("return_value") == b.get("outcome", {}).get("return"),
        b["id"],
    )


def collect(a):
    from tools.benchmark.formaleval_jobs import bindings, timed_out
    from tools.benchmark.formaleval_qcp import build_index, proposed, qcp_job

    population = read(FE / "sources.jsonl")
    check(build_index(a.root) == population, "source index")
    engine = load(ARCHIVE / "engine.json")["binary_sha256"]
    check(sha(a.binary) == engine, "executor changed")
    baseline = read(ARCHIVE / "queries.jsonl")
    results, scripts = [], []
    for row in population:
        k = row["task"]
        case = a.batch / "qcp" / k
        source = load(case / "source/contracts/unbound/frontend.json")
        check(source["execution"] == "NOT_RUN", k)
        pts = proposed(a.root, row, source["contract"])
        check(pts == load(case / "plan.json")["points"], k)
        cohort = unique([r for r in baseline if r["task"] == k], "id", "side")
        requests = bindings(pts, cohort)
        check(len(requests) == len(cohort), k)
        if not requests:
            continue
        job = qcp_job(a.root, row, a.binary, a.runtime) | {
            "query": "contract",
            "binds": requests,
        }
        folder = a.batch / "public" / k
        paths = [folder]
        if timed_out(folder):
            paths.append(a.batch / "serial" / k)
        decisions = {}
        used = {}
        for i, path in enumerate(paths):
            report = load(path / "report.json")
            check(
                job == load(path / "job.json")
                and report["executor_sha256"] == engine
                and report["source_sha256"] == row["qcp"]["sha256"],
                k,
            )
            for b, r in zip(requests, report["results"], strict=True):
                check(b == r["bind"] and r["execution"] == "NOT_RUN", k)
                if r["status"] == "PASS":
                    check_witness(r, source["target_layout"])
                pair = b["id"].removesuffix("_answer"), (
                    "require" if "law" in b else "ensure"
                )
                item = decisions.setdefault(
                    pair, dict(task=k, id=pair[0], side=pair[1], binding=digest(b))
                )
                status = r["status"]
                item["retry" if i else "first"] = status
                item["reason"] = r.get("ground_attempt") or r["reason"]
                if proof := r.get("ground_evidence"):
                    check(
                        sha(SUPPORT / "GroundIntervals.v") == proof["support_sha256"]
                        and sha(SUPPORT / "GroundRelations.v")
                        == proof["relations_sha256"],
                        k,
                    )
                    script = path / proof["proof"]
                    check(sha(script) == proof["proof_sha256"], k)
                    item["proof"] = proof["proof_sha256"]
                    used[item["proof"]] = dict(
                        task=k, modules=proof["modules"], script=script.read_text()
                    )
                    for c in proof["claims"]:
                        sign = "~ " if c["status"] == "NO" else ""
                        check(
                            f"Example {c['theorem']} : {sign}({c['claim']})."
                            in used[item["proof"]]["script"].splitlines(),
                            k,
                        )
        check(decisions.keys() == cohort.keys() and len(used) <= 1, k)
        scripts.extend(used.values())
        results.extend(decisions.values())
    controls = list(exclusions(a.batch))
    compile_proofs(a, scripts)
    DEST.mkdir(exist_ok=True)
    for key, items in (
        ("queries", results),
        ("proofs", scripts),
        ("exclusions", controls),
    ):
        (DEST / (key + ".jsonl")).write_text(jsonl(items))


def table():
    old = unique(read(ARCHIVE / "queries.jsonl"), *KEY)
    previous = unique(read(ARCHIVE / "public.jsonl"), *KEY)
    new = unique(read(DEST / "queries.jsonl"), *KEY)
    check(old.keys() == previous.keys() == new.keys(), "cohort")
    proofs = {}
    counts = Counter()
    for obj in read(DEST / "proofs.jsonl"):
        script = obj["script"]
        h = hashlib.sha256(script.encode()).hexdigest()
        check(
            "Abort." not in script and "Admitted." not in script and h not in proofs, h
        )
        proofs[h] = obj["task"]
        pure = script.count("Print Assumptions ")
        conversion = script.count("exact Coq.Init.Logic.eq_refl.")
        check(pure + conversion == script.count("Example observed_"), h)
        counts.update(dict(pure=pure, conversions=conversion))
    rows = []
    for key, query in old.items():
        r = new[key]
        if "proof" in r:
            check(proofs[r["proof"]] == key[0], key)
        prev = previous[key]
        former = query["reduced"]
        rows.append(
            dict(
                task=key[0],
                id=key[1],
                side=key[2],
                group=category(former),
                previous_batch=former["status"],
                previous_public=prev.get("retry_status", prev["status"]),
                first=r["first"],
                retry=r.get("retry", ""),
                final=r.get("retry", r["first"]),
                reason=r["reason"],
            )
        )
    check(
        set(proofs) == {r["proof"] for r in new.values() if "proof" in r},
        "unused proof",
    )
    report = dict(
        proof_modules=len(proofs),
        proofs=dict(counts),
        retries=len({r["task"] for r in rows if r["retry"]}),
        support={
            k: sha(SUPPORT / k) for k in ("GroundIntervals.v", "GroundRelations.v")
        },
    )
    for side in ("require", "ensure"):
        points = [r for r in rows if r["side"] == side]
        stages = {
            s: dict(Counter(r[s] for r in points))
            for s in ("previous_batch", "previous_public", "first", "final")
        }
        report[side] = {
            **stages,
            "tasks_decided": len(
                {r["task"] for r in points if r["final"] != "UNKNOWN"}
            ),
            "transitions": dict(
                Counter(r["previous_batch"] + "->" + r["final"] for r in points)
            ),
            "groups": {
                g: dict(Counter(r["final"] for r in points if r["group"] == g))
                for g in sorted({r["group"] for r in points})
            },
        }
    excluded = unique(read(DEST / "exclusions.jsonl"), "task", "id")
    check(
        set(excluded)
        == {
            (r["task"], r["id"])
            for r in rows
            if r["side"] == "require" and r["final"] == "FAIL"
        },
        "exclusions",
    )
    for k, record in excluded.items():
        check(
            (record["open"] == "FAIL" and record["negated"])
            or (
                record["open"] == "PASS"
                and record["outside"]
                and record["restricted"] == "PASS"
            ),
            k,
        )
    csvfile = io.StringIO()
    writer = csv.DictWriter(csvfile, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return {
        "comparison.csv": csvfile.getvalue(),
        "summary.json": json.dumps(report, indent=2) + "\n",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("batch", "root", "runtime", "binary"):
        p.add_argument("--" + field, type=Path)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--run", action="store_true")
    a = p.parse_args()
    if a.batch or a.run:
        for field in ("batch", "root", "runtime", "binary"):
            if not getattr(a, field):
                p.error("missing --" + field)
            setattr(a, field, getattr(a, field).resolve())
        if a.run:
            prepare(a)
        collect(a)
    for name, value in table().items():
        path = DEST / name
        if a.batch:
            path.write_text(value)
        check(path.read_text() == value, name)
        if name == "summary.json":
            print(value)


if __name__ == "__main__":
    main()
