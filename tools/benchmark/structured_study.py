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
from graphlib import TopologicalSorter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.comparison import FE, check, digest, read, unique
from tools.benchmark.finite_study import ARCHIVE, jsonl, load, sha

LEGACY = FE / "structured"
OUTPUTS = FE / "outputs"
LIBRARIES = ("GroundIntervals.v", "GroundRelations.v")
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


def prepare(a, *, alternate=True):
    from tools.benchmark.formaleval_qcp import build_index, prepare as export

    rows = build_index(a.root)
    check(rows == read(FE / "sources.jsonl"), "declaration population")
    out = a.batch / "qcp"
    out.mkdir(parents=True)
    with ProcessPoolExecutor(a.jobs) as pool:
        list(pool.map(export, [(a.root, out, r, a.binary, a.runtime) for r in rows]))
    (a.batch / "finite").mkdir()
    shutil.copyfile(ARCHIVE / "queries.jsonl", a.batch / "finite/queries.jsonl")
    command = [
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
    ]
    subprocess.run(command, check=True)
    if alternate:
        subprocess.run([*command, "--alternate"], check=True)


def compile_proofs(a, scripts, *, extra=()):
    """Independently recompile exactly the used modules, then check the graph."""
    from spectest import core

    out = a.batch / "checked"
    out.mkdir()
    flags = list(core._runtime_load_paths(a.runtime / "SeparationLogic"))
    graph = {}
    for item in scripts:
        for k, h in item["modules"].items():
            check(graph.setdefault(k, h) == h, k)
    files = {}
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
        files[k] = Path(shutil.copyfile(src, dest / (name + ".v")))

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

    for name in (*LIBRARIES, "OutputWitnesses.v", *extra):
        compile_file(Path(shutil.copyfile(SUPPORT / name, out / name)))
    deps = TopologicalSorter(
        {
            name: set(core._coq_required_modules(path.read_text())) & files.keys()
            for name, path in files.items()
        }
    )
    deps.prepare()
    with ThreadPoolExecutor(a.jobs) as pool:
        while deps.is_active():
            layer = deps.get_ready()
            list(pool.map(compile_file, (files[k] for k in layer)))
            deps.done(*layer)
    targets = []
    for item in scripts:
        path = out / ("Checked_" + item.get("kind", "") + item["task"] + ".v")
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


def observations(a, alternate=False):
    from tools.benchmark.formaleval_jobs import bindings, timed_out
    from tools.benchmark.formaleval_qcp import build_index, proposed, qcp_job

    population = read(FE / "sources.jsonl")
    check(build_index(a.root) == population, "source index")
    engine = load(ARCHIVE / "engine.json")["binary_sha256"]
    check(sha(a.binary) == engine, "executor changed")
    baseline = read(ARCHIVE / "queries.jsonl")
    results, scripts = [], []
    batch = a.batch / "alternate" if alternate else a.batch
    for row in population:
        k = row["task"]
        case = a.batch / "qcp" / k
        source = load(case / "source/contracts/unbound/frontend.json")
        check(source["execution"] == "NOT_RUN", k)
        pts = proposed(a.root, row, source["contract"])
        check(pts == load(case / "plan.json")["points"], k)
        cohort = unique([r for r in baseline if r["task"] == k], "id", "side")
        if alternate:
            cohort = {key: r for key, r in cohort.items() if key[1] == "ensure"}
        requests = bindings(pts, cohort, alternate=alternate)
        check(len(requests) == len(cohort), k)
        if not requests:
            continue
        job = qcp_job(a.root, row, a.binary, a.runtime) | {
            "query": "contract",
            "binds": requests,
        }
        folder = batch / "public" / k
        paths = [folder]
        if timed_out(folder):
            paths.append(batch / "serial" / k)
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
                if "outcome" in b and r["status"] == "FAIL":
                    check(
                        r["entry"] == "SAT"
                        and r["relation"] == "REJECTED"
                        and r["reason"] == "unexpected_transition",
                        (k, b["id"]),
                    )
                if r["status"] == "PASS":
                    check_witness(r, source["target_layout"])
                pair = b["id"].removesuffix("_answer"), (
                    "require" if "law" in b else "ensure"
                )
                item = decisions.setdefault(
                    pair, dict(task=k, id=pair[0], side=pair[1], binding=digest(b))
                )
                if "outcome" in b:
                    item["value"] = b["outcome"]["return"]
                    item["boolean"] = isinstance(
                        next(pt["expected"] for pt in pts if pt["id"] == pair[0]), bool
                    )
                    item["input"] = digest(
                        {k: v for k, v in b.items() if k != "outcome"}
                    )
                    item["entry"] = r["entry"]
                    item["relation"] = r["relation"]
                status = r["status"]
                item["retry" if i else "first"] = status
                item["reason"] = r.get("ground_attempt") or r["reason"]
                if proof := r.get("ground_evidence"):
                    check(
                        sha(SUPPORT / "GroundIntervals.v") == proof["support_sha256"]
                        and sha(SUPPORT / "GroundRelations.v")
                        == proof["relations_sha256"]
                        and sha(SUPPORT / "OutputWitnesses.v")
                        == proof["witnesses_sha256"],
                        k,
                    )
                    script = path / proof["proof"]
                    check(sha(script) == proof["proof_sha256"], k)
                    item["proof"] = proof["proof_sha256"]
                    used[item["proof"]] = dict(
                        task=k,
                        kind="alt_" if alternate else "",
                        modules=proof["modules"],
                        script=script.read_text(),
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
    return results, scripts


def isolated(a, alternatives):
    """Give each still-open control its own job. Never replace a batch verdict."""
    from tools.contract_regression import check as run

    results, scripts = [], {}
    for row in alternatives:
        if final(row) != "UNKNOWN":
            continue
        task = row["task"]
        job = load(a.batch / "alternate/public" / task / "job.json")
        [b] = [b for b in job["binds"] if digest(b) == row["binding"]]
        out = a.batch / "isolated" / task / row["id"]
        [r] = run(job | {"binds": [b]}, out)
        check(r["bind"] == b and r["execution"] == "NOT_RUN", task)
        if r["status"] == "FAIL":
            check(r["entry"] == "SAT" and r["relation"] == "REJECTED", task)
        if r["status"] == "PASS":
            data = load(
                a.batch / "qcp" / task / "source/contracts/unbound/frontend.json"
            )
            check_witness(r, data["target_layout"])
        item = {k: row[k] for k in (*KEY, "binding", "value")}
        item.update(status=r["status"], entry=r["entry"], relation=r["relation"])
        if proof := r.get("ground_evidence"):
            path = out / proof["proof"]
            h = sha(path)
            check(h == proof["proof_sha256"], task)
            for name, token in zip(
                (*LIBRARIES, "OutputWitnesses.v"),
                ("support", "relations", "witnesses"),
                strict=True,
            ):
                check(sha(SUPPORT / name) == proof[token + "_sha256"], task)
            item["proof"] = h
            scripts[h] = dict(
                task=task,
                kind="single_" + h[:12] + "_",
                modules=proof["modules"],
                script=path.read_text(),
            )
        results.append(item)
    return results, list(scripts.values())


def collect(a):
    fingerprint = {k: sha(SUPPORT / k) for k in (*LIBRARIES, "OutputWitnesses.v")}
    results, scripts = observations(a)
    alternatives, more = observations(a, alternate=True)
    controls = list(exclusions(a.batch))
    singles, single_proofs = isolated(a, alternatives)
    compile_proofs(a, scripts + more + single_proofs)
    for k, h in fingerprint.items():
        check(sha(SUPPORT / k) == sha(a.batch / "checked" / k) == h, k)
    OUTPUTS.mkdir(exist_ok=True)
    for key, items in (
        ("queries", results),
        ("proofs", scripts),
        ("exclusions", controls),
        ("alternatives", alternatives),
        ("alternative_proofs", more),
        ("isolated", singles),
        ("isolated_proofs", single_proofs),
    ):
        (OUTPUTS / (key + ".jsonl")).write_text(jsonl(items))


def audit(scripts, new):
    proofs = {}
    counts = Counter()
    for obj in scripts:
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
    check(
        set(proofs) == {r["proof"] for r in new.values() if "proof" in r},
        "unused proof",
    )
    for key, r in new.items():
        if "proof" in r:
            check(proofs[r["proof"]] == key[0], key)
    return dict(proof_modules=len(proofs), proofs=dict(counts))


def final(r):
    return r.get("retry", r["first"])


def table(dest=LEGACY):
    update = dest == OUTPUTS
    old = unique(read(ARCHIVE / "queries.jsonl"), *KEY)
    previous = unique(read(ARCHIVE / "public.jsonl"), *KEY)
    new = unique(read(dest / "queries.jsonl"), *KEY)
    check(old.keys() == previous.keys() == new.keys(), "cohort")
    libraries = LIBRARIES
    extra = {}
    if update:
        prev = unique(read(LEGACY / "queries.jsonl"), *KEY)
        alt = unique(read(dest / "alternatives.jsonl"), *KEY)
        check(
            prev.keys() == new.keys()
            and alt.keys() == {k for k in new if k[2] == "ensure"},
            "alternative cohort",
        )
        libraries += ("OutputWitnesses.v",)
        extra = audit(read(dest / "alternative_proofs.jsonl"), alt)
        single = unique(read(dest / "isolated.jsonl"), *KEY)
        check(
            set(single) == {key for key, t in alt.items() if final(t) == "UNKNOWN"},
            "isolated cohort",
        )
        for k, r in single.items():
            check(
                r["binding"] == alt[k]["binding"] and r["value"] == alt[k]["value"], k
            )
            if r["status"] == "FAIL":
                check(r["entry"] == "SAT" and r["relation"] == "REJECTED", k)
        extra["isolated"] = audit(read(dest / "isolated_proofs.jsonl"), single)
        extra["isolated"]["status"] = dict(
            Counter(r["status"] for r in single.values())
        )
        extra["boolean"] = sum(r["boolean"] for r in alt.values())
        extra["integer"] = len(alt) - extra["boolean"]
        extra.update(
            first=dict(Counter(r["first"] for r in alt.values())),
            status=dict(Counter(map(final, alt.values()))),
            retries=len({k[0] for k, r in alt.items() if "retry" in r}),
        )
    rows = []
    for key, query in old.items():
        r = new[key]
        former = query["reduced"]
        previous_public = previous[key].get("retry_status", previous[key]["status"])
        cols = {}
        if update:
            check(r["binding"] == prev[key]["binding"], key)
            former = dict(status=final(prev[key]), reason=prev[key]["reason"])
            previous_public = prev[key]["first"]
            cols = dict(
                value="",
                alternative="",
                alternative_status="",
                isolated=single.get(key, {}).get("status", ""),
            )
            if key in alt:
                t = alt[key]
                for record in (r, t):
                    if final(record) == "FAIL":
                        check(
                            record["entry"] == "SAT"
                            and record["relation"] == "REJECTED",
                            key,
                        )
                other = 1 - r["value"] if r["boolean"] else r["value"] + 1
                check(
                    t["input"] == r["input"]
                    and t["boolean"] == r["boolean"]
                    and t["value"] == other
                    and t["value"] != r["value"],
                    key,
                )
                cols.update(
                    value=r["value"],
                    alternative=t["value"],
                    alternative_status=final(t),
                )
        rows.append(
            dict(
                task=key[0],
                id=key[1],
                side=key[2],
                group=category(former),
                previous_batch=former["status"],
                previous_public=previous_public,
                first=r["first"],
                retry=r.get("retry", ""),
                final=r.get("retry", r["first"]),
                reason=r["reason"],
                **cols,
            )
        )
    report = dict(
        **audit(read(dest / "proofs.jsonl"), new),
        retries=len({r["task"] for r in rows if r["retry"]}),
        support={k: sha(SUPPORT / k) for k in libraries},
    )
    if update:
        report["alternatives"] = extra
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
    excluded = unique(read(dest / "exclusions.jsonl"), "task", "id")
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
    p.add_argument(
        "--outputs",
        action="store_true",
        help="check the paired answer and alternate-candidate study",
    )
    a = p.parse_args()
    dest = OUTPUTS if a.outputs or a.run or a.batch else LEGACY
    if a.batch or a.run:
        for field in ("batch", "root", "runtime", "binary"):
            if not getattr(a, field):
                p.error("missing --" + field)
            setattr(a, field, getattr(a, field).resolve())
        if a.run:
            prepare(a)
        collect(a)
    for name, value in table(dest).items():
        path = dest / name
        if a.batch:
            path.write_text(value)
        check(path.read_text() == value, name)
        if name == "summary.json":
            print(value)


if __name__ == "__main__":
    main()
