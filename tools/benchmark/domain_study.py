"""Unbound declaration audit. A model is an independent input to the query."""

import argparse
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.structured_study import (
    FE,
    check,
    load,
    read,
    jsonl,
    compile_proofs,
    sha,
)

DOMAIN = FE / "domain"


def models():
    return {(r["suite"], i): r for r in load(DOMAIN / "models.json") for i in r["ids"]}


def questions(suite, number, catalog=None):
    out = [dict(id="integer", check="unique_return")]
    if suite == "formal" and any(
        int(r["task"][1:4]) == number and r["observe"] == "truth"
        for r in read(FE / "uniqueness/observations.jsonl")
    ):
        out.append(dict(id="truth", check="unique_return", observe="truth"))
    model = (models() if catalog is None else catalog).get((suite, number))
    if model:
        out.append(dict(id="intent", check="refines", model=model["model"]))
    return out


def tasks(a):
    from tools.benchmark.formaleval_jobs import qcp_job

    for row in read(FE / "sources.jsonl"):
        t = row["task"]
        yield (
            "formal",
            int(t[1:4]),
            t,
            a.batch / "qcp" / t / "source",
            qcp_job(a.root, row, a.binary, a.runtime),
        )
    for folder in sorted(
        a.regression.glob("[0-9]*/job.json"), key=lambda p: int(p.parent.name)
    ):
        job = load(folder)
        yield (
            "regression",
            int(folder.parent.name),
            job["function"],
            folder.parent,
            job,
        )


def execute(pair):
    from tools.contract_regression import check as run

    path, job = pair
    if not (path / "report.json").is_file():
        rows = run(job, path)
        print(path.parent.name, path.name, *[r["status"] for r in rows], flush=True)
    else:
        check(load(path / "job.json") == job, str(path))


def plans(a, catalog=None):
    for s, i, t, p, job in tasks(a):
        c = load(p / "contracts/unbound/frontend.json")["contract"]
        if c["return_type"] in ("int32", "int64"):
            yield (
                a.batch / "domain" / s / str(i),
                job | dict(query="contract", binds=questions(s, i, catalog)),
            )


def launch(a, catalog=None):
    with ProcessPoolExecutor(a.jobs) as pool:
        list(pool.map(execute, plans(a, catalog)))


def collect(a, catalog=None):
    """Save every signed query, including failures. Keep the other return types in the denominator."""
    catalog = models() if catalog is None else catalog
    rows = []
    proofs = {}
    for s, i, t, p, job in tasks(a):
        src = load(p / "contracts/unbound/frontend.json")
        check(src["execution"] == "NOT_RUN", t)
        ty = src["contract"]["return_type"]
        entry = dict(suite=s, id=i, name=t, type=ty, source=sha(Path(job["source"])))
        rows.append(entry)
        if ty not in ("int32", "int64"):
            entry.update(excluded="return_type")
            continue
        folder = a.batch / "domain" / s / str(i)
        bs = questions(s, i, catalog)
        check(load(folder / "job.json") == job | dict(query="contract", binds=bs), t)
        report = load(folder / "report.json")
        check(
            report["source_sha256"] == entry["source"]
            and report["executor_sha256"] == sha(a.binary),
            t,
        )

        def proof(path, receipt, kind):
            key = receipt["proof_sha256"]
            script = path / receipt["proof"]
            check(sha(script) == key, t)
            item = dict(
                task=t, kind=kind, modules=receipt["modules"], script=script.read_text()
            )
            proofs[key] = item
            return key

        for b, r in zip(bs, report["results"], strict=True):
            check(
                r["execution"] == "NOT_RUN"
                and r["bind"] == b
                and r["domain"] == "all_logical_entries",
                t,
            )
            q = entry[b["id"]] = dict(
                status=r["status"], reason=r["reason"], entry=r["entry"]
            )
            if r["reason"] == "coarsening":
                check(entry[r["by"]]["status"] == "PASS" and r["by"] == "integer", t)
                q["by"] = r["by"]
            if "model" in b:
                q.update(model=b["model"], kind=catalog[s, i]["kind"])
            if receipt := r.get("domain_evidence"):
                key = proof(folder, receipt, "domain_")
                check(
                    receipt["domain_sha256"]
                    == sha(ROOT / "runtime/tespec/DomainImage.v"),
                    t,
                )
                check(
                    f'Example {receipt["theorem"]} : ({receipt["claim"]}).'
                    in proofs[key]["script"].splitlines(),
                    t,
                )
                q.update(proof=key, theorem=receipt["theorem"])
            if r["status"] == "FAIL":
                check(r["relation"] == "ADMITTED" and r["entry"] == "SAT", t)
                q.update(witness=r["witness"])
                if b["id"] != "intent":
                    q["alternative"] = r["alternative"]
                if r.get("replayed"):
                    cp = folder / "candidates"
                    raw = {
                        item["id"]: (path.parent, item)
                        for path in cp.glob("*/report.json")
                        for item in load(path)["results"]
                    }
                    for k, w in zip(
                        r["replayed"],
                        [q["witness"]]
                        + ([q["alternative"]] if "alternative" in q else []),
                        strict=True,
                    ):
                        part, found = raw[k]
                        check(
                            found["status"] == "PASS"
                            and found["witness"] == w
                            and found["execution"] == "NOT_RUN",
                            t,
                        )
                        if receipt := found.get("ground_evidence"):
                            q.setdefault("replay", []).append(
                                proof(part, receipt, "exit_" + part.name + "_")
                            )
            if r["status"] == "UNKNOWN":
                q["proposals"] = r.get("proposals", 0)
                if r.get("domain_attempt"):
                    q["projection"] = r["domain_attempt"]
    return rows, list(proofs.values())


def metrics(rows, catalog=None, dest=DOMAIN):
    from hashlib import sha256

    catalog = models() if catalog is None else catalog

    sources = {int(r["task"][1:4]): r for r in read(FE / "sources.jsonl")}
    regression = {
        int(r["id"]): r for r in read(ROOT / "regression/qcp-398/contracts.csv")
    }
    expected = {("formal", i) for i in sources} | {
        ("regression", i) for i in regression
    }
    check(
        len(rows) == len(expected) == 545
        and {(r["suite"], r["id"]) for r in rows} == expected,
        "population",
    )
    scripts = {
        sha256(p["script"].encode()).hexdigest(): p for p in read(dest / "proofs.jsonl")
    }
    counts = {}
    fixed = {
        int(r["task"][1:4]): r["observe"]
        for r in read(FE / "uniqueness/observations.jsonl")
    }
    fixed_count = Counter()
    used = set()
    for r in rows:
        s, i = r["suite"], r["id"]
        n = counts.setdefault(s, Counter())
        n["population"] += 1
        if s == "formal":
            check(
                sources[i]["task"] == r["name"]
                and sources[i]["qcp"]["sha256"] == r["source"],
                i,
            )
        else:
            check(regression[i]["function"] == r["name"], i)
        if r["type"] not in ("int32", "int64"):
            check(
                r.get("excluded") == "return_type"
                and "integer" not in r
                and (s, i) not in catalog,
                i,
            )
            n["outside"] += 1
            continue
        expected_ids = {b["id"] for b in questions(s, i, catalog)}
        check(expected_ids == r.keys() & {"integer", "truth", "intent"}, i)
        if s == "formal" and i in fixed:
            fixed_count[r[fixed[i]]["status"]] += 1
        for k in sorted(expected_ids):
            q = r[k]
            status = q["status"]
            check(status in {"PASS", "FAIL", "UNKNOWN"}, i)
            n[k + "_" + status] += 1
            if k == "intent":
                m = catalog[s, i]
                check(q["model"] == m["model"] and q["kind"] == m["kind"], i)
                n[q["kind"] + "_" + status] += 1
            if key := q.get("proof"):
                used.add(key)
                check(
                    status == "PASS"
                    and scripts[key]["task"] == r["name"]
                    and "Print Assumptions " + q["theorem"] + "."
                    in scripts[key]["script"],
                    i,
                )
            if status == "FAIL":
                w = q["witness"]
                check(q["entry"] == "SAT" and type(w["return_value"]) is int, i)
                for h in q.get("replay", []):
                    check(scripts[h]["task"] == r["name"], i)
                    used.add(h)
                if k != "intent":
                    alt = q["alternative"]
                    check(
                        all(
                            w.get(j) == alt.get(j)
                            for j in ("args", "globals", "values", "initial_bytes")
                        ),
                        i,
                    )
                    obs = bool if k == "truth" else int
                    check(obs(w["return_value"]) != obs(alt["return_value"]), i)
    check(used == scripts.keys(), "unlinked proofs")
    return dict(
        counts=counts,
        previous_tasks=fixed_count,
        scripts=len(used),
        claims=sum(p["script"].count("Print Assumptions ") for p in scripts.values()),
    )


def publish(a):
    from tools.benchmark.structured_study import observations
    from tools.benchmark.domain_adapters import scan

    baseline, old = observations(a)
    for before, after in zip(read(FE / "outputs/queries.jsonl"), baseline, strict=True):
        before.pop("proof", None)
        after.pop("proof", None)
        check(before == after, after["task"])
    rows, scripts = collect(a)
    probes = list(scan(a))
    compile_proofs(a, old + scripts, extra=("ReturnImage.v", "DomainImage.v"))
    for name, data in [("proofs", scripts), ("queries", rows), ("adapters", probes)]:
        (DOMAIN / (name + ".jsonl")).write_text(jsonl(data))
    (DOMAIN / "summary.json").write_text(
        json.dumps(metrics(rows), indent=2, sort_keys=True) + "\n"
    )


def audit():
    rows = read(DOMAIN / "queries.jsonl")
    check(metrics(rows) == load(DOMAIN / "summary.json"), "domain totals")
    hits = read(DOMAIN / "adapters.jsonl")
    check(len({h["task"] for h in hits}) == len(hits) == 2, "adapter count")
    check(
        sum(
            all(p["native"] == "ERROR" and p.get("renamed") == 2 for p in h["probes"])
            for h in hits
        )
        == 1,
        "diagnostic monitor",
    )
    admitted = {
        r["task"]
        for r in read(FE / "outputs/queries.jsonl")
        if r["side"] == "require" and r["first"] == "PASS"
    }
    for r in rows:
        if r["suite"] == "formal" and any(
            r.get(q, {}).get("status") == "PASS" for q in ("integer", "truth", "intent")
        ):
            check(r["name"] in admitted, r["name"])
        if r.get("truth", {}).get("reason") == "coarsening":
            check(
                r["integer"]["status"] == "PASS" and r["truth"]["by"] == "integer",
                r["name"],
            )
    for h in hits:
        qs = h["probes"]
        check(
            [p["value"] for p in qs] == [0, -1, 1]
            and [p["qcp"] for p in qs] == ["ADMITTED", "REJECTED", "REJECTED"],
            h["task"],
        )
        check(
            [p.get("diagnostic", p["native"]) for p in qs]
            == ["ADMITTED", "ADMITTED", "REJECTED"],
            h["task"],
        )
    print("Checked unbound declarations, model queries and adapter controls.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("root", "binary", "runtime", "batch", "regression"):
        parser.add_argument("--" + k, type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    a = parser.parse_args()
    if a.batch:
        if not all((a.root, a.binary, a.runtime, a.regression)):
            parser.error("provide both source batches and the runtime")
        if not (a.batch / "qcp").exists():
            from tools.benchmark.structured_study import prepare

            prepare(a, alternate=False)
        launch(a)
        publish(a)
    audit()
