"""Audit independently extracted laws and test them with unbound contract jobs."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.domain_study import (
    FE,
    DOMAIN,
    check,
    collect,
    compile_proofs,
    read,
    load,
    launch,
    metrics,
    models,
    jsonl,
    sha,
)
from tools.benchmark.formaleval_sources import read_problem
from tools.benchmark.formaleval_inputs import _parameters, examples
from spectest.contract_intent import extract, consistent, evaluate, points

DEST = FE / "intent"


def infer(root):
    from dataclasses import asdict

    for r in read(FE / "sources.jsonl"):
        task = r["task"]
        doc = r["problem"]
        text = read_problem(root / doc["path"])
        check(hashlib.sha256(text.encode()).hexdigest() == doc["sha256"], task)
        sig = r["qcp"]["signature"]
        item = dict(task=task, statement=doc["sha256"], signature=sig)
        if sig.split(" (", 1)[0].rsplit(" ", 1)[0] not in ("int", "long long"):
            yield item | dict(reason="return_type")
            continue
        params = _parameters(sig)
        scalars = [s for s in params if params[s] in ("int", "long long")]
        sizes = [
            s
            for s in scalars
            if s.endswith("_size") and params.get(s[:-5], "").endswith("*")
        ]
        controls = examples(root, r)
        law, conflicts = extract(text, scalars, sizes, controls)
        if not law:
            yield item | dict(reason="no_rule")
            continue
        example_status = {}
        for e in controls:
            ok = consistent(law.model, e["args"], e.get("expected"))
            if ok is not None:
                example_status[e["id"]] = ok
        yield item | dict(
            reason="conflict" if conflicts else "candidate",
            law=asdict(law),
            controls=example_status,
            vetoes=conflicts,
        )


def catalog(items):
    # The second corpus has no uniform problem prefix. Preserve its separate
    # external requirements. No old FormalEval annotation is used for inference.
    table = {k: v for k, v in models().items() if k[0] == "regression"}
    for item in items:
        if item["reason"] == "candidate":
            table["formal", int(item["task"][1:4])] = item["law"]
    return table


def controls(root):
    """Falsify a previously supplied model at a literal task example, before looking at QCP."""
    old = models()
    for r in read(FE / "sources.jsonl"):
        t = r["task"]
        law = old.get(("formal", int(t[1:4])))
        if not law:
            continue
        for e in examples(root, r):
            if consistent(law["model"], e["args"], e.get("expected")) is False:
                yield dict(
                    task=t,
                    id=e["id"],
                    args=e["args"],
                    value=e["expected"],
                    model=law["model"],
                )


def fresh(formula, signature, seen, limit=8):
    params = _parameters(signature)
    vectors = [k for k, t in params.items() if t.endswith("*")]
    if len(vectors) == 1 and len(params) == 2 and vectors[0] + "_size" in params:
        x = vectors[0]
        for size in range(1, limit + 1):
            args = {x: [(i + size) % 5 - 2 for i in range(size)], x + "_size": size}
            if args not in seen and (v := evaluate(formula, args)) is not None:
                yield args, v
        return
    if not formula or len(params) > 2 or any(t != "int" for t in params.values()):
        return
    # A finite consistency test of the independently evaluable model. It
    # leaves every universal verdict to the unbound job.
    yield from points(formula, params, seen, limit, seeds=False)


def probes(a, items):
    from tools.benchmark.formaleval_qcp import qcp_job
    from tools.contract_regression import check as execute

    sources = {r["task"]: r for r in read(FE / "sources.jsonl")}
    for item in items:
        t = item["task"]
        if item["reason"] != "candidate":
            continue
        formula = item["law"]["formula"]
        if not formula:
            continue
        row = sources[t]
        seen = [r["args"] for r in examples(a.root, row)]
        cases = list(fresh(formula, item["signature"], seen))
        if not cases:
            continue
        job = qcp_job(a.root, row, a.binary, a.runtime)
        from tools.benchmark.formaleval_bind import project, bind

        c = load(a.batch / "qcp" / t / "source/contracts/unbound/frontend.json")[
            "contract"
        ]
        binds = [
            bind(project(row, dict(args=args)), c, f"test_{i}")
            | dict(outcome={"return": value})
            for i, (args, value) in enumerate(cases)
        ]
        folder = a.batch / "samples" / t
        results = execute(job | dict(query="contract", binds=binds), folder)
        scripts = {}
        for (args, _), b, r in zip(cases, binds, results, strict=True):
            check(r["bind"] == b and r["execution"] == "NOT_RUN", t)
            obs = dict(
                task=t,
                args=args,
                value=b["outcome"]["return"],
                status=r["status"],
                entry=r["entry"],
                reason=r["reason"],
            )
            if receipt := r.get("ground_evidence"):
                script = folder / receipt["proof"]
                check(sha(script) == receipt["proof_sha256"], t)
                obs["proof"] = sha(script)
                scripts[sha(script)] = dict(
                    task=t,
                    kind="sample_",
                    modules=receipt["modules"],
                    script=script.read_text(),
                )
            yield obs, scripts


def graph_checks(a, items):
    """Exercise the public statement route. All generated graph proofs are separate
    from the (generally weaker) arithmetic implications."""
    from tools.benchmark.formaleval_qcp import qcp_job
    from tools.contract_regression import check as execute
    from spectest.contract_intent import from_statement

    sources = {r["task"]: r for r in read(FE / "sources.jsonl")}
    for item in items:
        t = item["task"]
        if item["reason"] != "candidate":
            continue
        row = sources[t]
        text = read_problem(a.root / row["problem"]["path"])
        args = load(a.batch / "qcp" / t / "source/contracts/unbound/frontend.json")[
            "contract"
        ]["args"]
        raw = dict(
            id="test",
            check="refines",
            statement=text,
            examples=[
                dict(args=e["args"], result=e["expected"])
                for e in examples(a.root, row)
                if type(e.get("expected")) is int
            ],
        )
        _, interp = from_statement(raw, args)
        check(json.loads(json.dumps(interp)) == json.loads(json.dumps(item["law"])), t)
        if not interp["formula"]:
            continue
        job = qcp_job(a.root, row, a.binary, a.runtime)
        folder = a.batch / "graph" / t
        (r,) = execute(job | dict(query="contract", binds=[raw]), folder)
        check(
            r["execution"] == "NOT_RUN"
            and r["bind"] == raw
            and r["interpretation"]["model"] == interp["model"],
            t,
        )
        q = r["graph"]
        check(q["status"] != "PASS" or r["status"] == r["necessary"]["status"], t)
        obs = dict(task=t, status=q["status"], reason=q["reason"])
        if q["status"] == "FAIL":
            obs.update(witness=r["witness"], expected=q["expected"])
        script = None
        if receipt := q.get("domain_evidence"):
            path = folder / receipt["proof"]
            check(
                sha(path) == receipt["proof_sha256"]
                and receipt["domain_sha256"]
                == sha(ROOT / "runtime/tespec/DomainImage.v"),
                t,
            )
            obs.update(
                proof=sha(path), claim=receipt["claim"], theorem=receipt["theorem"]
            )
            script = dict(
                task=t,
                kind="graph_",
                modules=receipt["modules"],
                script=path.read_text(),
            )
        yield obs, script


def lexical_controls(a):
    """Test nonemptiness after a token substitution in literal strings.
    This is a new bind. It cannot change any published example verdict."""
    from tools.benchmark.formaleval_bind import project, bind
    from tools.benchmark.formaleval_qcp import qcp_job
    from tools.contract_regression import check as execute

    for row in read(FE / "sources.jsonl"):
        t = row["task"]
        for e in examples(a.root, row):
            args = {
                k: (
                    v.replace("&&", "and").replace("||", "or")
                    if isinstance(v, str)
                    else v
                )
                for k, v in e["args"].items()
            }
            if args == e["args"]:
                continue
            c = load(a.batch / "qcp" / t / "source/contracts/unbound/frontend.json")[
                "contract"
            ]
            b = bind(project(row, e | dict(args=args)), c, "lexical") | dict(
                law=dict(entry=True)
            )
            job = qcp_job(a.root, row, a.binary, a.runtime)
            folder = a.batch / "lexical" / t
            (r,) = execute(job | dict(query="contract", binds=[b]), folder)
            check(r["execution"] == "NOT_RUN" and r["bind"] == b, t)
            obs = dict(
                task=t,
                id=e["id"],
                original=e["args"],
                args=args,
                status=r["status"],
                entry=r["entry"],
            )
            script = None
            if receipt := r.get("ground_evidence"):
                path = folder / receipt["proof"]
                check(sha(path) == receipt["proof_sha256"], t)
                obs["proof"] = sha(path)
                script = dict(
                    task=t,
                    kind="lexical_",
                    modules=receipt["modules"],
                    script=path.read_text(),
                )
            yield obs, script
            break


def summarize(dest):
    items = read(dest / "extracted.jsonl")
    rows = read(dest / "queries.jsonl")
    table = catalog(items)
    result = metrics(rows, table, dest)
    cases = {r["name"]: r for r in rows if r["suite"] == "formal"}
    laws = {}
    for src, item in zip(read(FE / "sources.jsonl"), items, strict=True):
        t = src["task"]
        check(
            (item["task"], item["signature"], item["statement"])
            == (t, src["qcp"]["signature"], src["problem"]["sha256"]),
            t,
        )
        if item["reason"] == "candidate":
            check(
                not item["vetoes"]
                and all(item["controls"].values())
                and item["law"]["evidence"],
                t,
            )
            laws[t] = item["law"]
        elif item["reason"] == "conflict":
            check(bool(item["vetoes"]), t)
        else:
            check(item["reason"] in ("return_type", "no_rule") and "law" not in item, t)
    result["extraction"] = Counter(i["reason"] for i in items)
    result["rules"] = Counter(m["rule"] for m in laws.values())
    transitions = Counter()
    replaced = {}
    new = []
    before = {(r["suite"], r["id"]): r for r in read(DOMAIN / "queries.jsonl")}
    graphs = {q["task"]: q for q in read(dest / "graphs.jsonl")}
    tracked = {}
    changed = []
    for r in rows:
        t = r["name"]
        b = before[r["suite"], r["id"]]
        check((b["source"], b["name"]) == (r["source"], t), t)
        for field in ("integer", "truth"):
            if field in b and b[field]["status"] != r[field]["status"]:
                changed.append([t, field, b[field]["status"], r[field]["status"]])
        if r["suite"] == "regression":
            for k in ("model", "status"):
                check(r.get("intent", {}).get(k) == b.get("intent", {}).get(k), t)
            continue
        if "intent" in b:
            q = b["intent"]
            current = r.get("intent", {})
            if q["status"] == "UNKNOWN" and b["integer"]["status"] == "PASS":
                tracked[t] = dict(
                    previous=q["model"],
                    law=current.get("model"),
                    status=current.get("status"),
                    graph=graphs.get(t, {}).get("status"),
                )
            if q["model"] == current.get("model"):
                transitions[q["status"] + "->" + current["status"]] += 1
            else:
                replaced[t] = [q["model"], current.get("model")]
        elif "intent" in r:
            new.append(t)
    result["previously_open"] = tracked
    result["answer_relations"] = sum(
        m["kind"] == "exact"
        and cases[t]["intent"]["status"] == "PASS"
        or graphs.get(t, {}).get("status") == "PASS"
        for t, m in laws.items()
    )
    result.update(same_law=transitions, replaced=replaced, added=new, changed=changed)
    points = {
        (p["task"], p["id"], p["side"]): p for p in read(FE / "outputs/queries.jsonl")
    }
    admitted = {
        t for (t, _, s), p in points.items() if s == "require" and p["first"] == "PASS"
    }
    conflicts = read(dest / "conflicts.jsonl")
    for r in conflicts:
        t = r["task"]
        q = points[t, r["id"], "ensure"]
        check(
            q["value"] == r["value"]
            and q["first"] == "PASS"
            and q["entry"] == "SAT"
            and q["relation"] == "ADMITTED"
            and t in replaced
            and replaced[t][0] == r["model"],
            t,
        )
    result["rejected_old_controls"] = len(conflicts)
    proofs = read(dest / "extra-proofs.jsonl")
    scripts = {hashlib.sha256(p["script"].encode()).hexdigest(): p for p in proofs}
    used = set()
    formulas = {t for t, m in laws.items() if m["formula"]}
    result["extra_claims"] = sum(
        p["script"].count("Print Assumptions ") for p in proofs
    )
    for name in ("graphs", "samples", "lexical"):
        tests = read(dest / (name + ".jsonl"))
        result[name] = Counter(r["status"] for r in tests)
        if name == "graphs":
            check(
                {r["task"] for r in tests} == formulas and len(tests) == len(formulas),
                name,
            )
        if name == "samples":
            check(
                len({(r["task"], json.dumps(r["args"], sort_keys=True)) for r in tests})
                == len(tests),
                name,
            )
        for q in tests:
            t = q["task"]
            if key := q.get("proof"):
                used.add(key)
                p = scripts[key]
                check(
                    p["task"] == t
                    and p["kind"]
                    == {
                        "graphs": "graph_",
                        "samples": "sample_",
                        "lexical": "lexical_",
                    }[name],
                    t,
                )
            if name == "samples":
                check(
                    t in formulas
                    and evaluate(laws[t]["formula"], q["args"]) == q["value"],
                    t,
                )
                if q["status"] == "PASS":
                    check(
                        q["entry"] == "SAT" and q["reason"] == "expectation_matched", t
                    )
                elif q["status"] == "INVALID_INPUT":
                    check(q["entry"] == "UNSAT", t)
            elif name == "graphs" and q["status"] == "FAIL":
                w = q["witness"]
                check(
                    evaluate(laws[t]["formula"], w["args"])
                    == q["expected"]
                    != w["return_value"],
                    t,
                )
            elif name == "graphs" and q["status"] == "PASS":
                check(
                    "proof" in q
                    and f'Example {q["theorem"]} : ({q["claim"]}).'
                    in p["script"].splitlines(),
                    t,
                )
            elif name == "lexical" and q["status"] == "PASS":
                check(
                    q["args"] != q["original"] and q["entry"] == "SAT" and "proof" in q,
                    t,
                )
                admitted.add(t)
    check(used == scripts.keys() and len(proofs) == len(scripts), "extra proofs")
    for t, r in cases.items():
        if any(
            r.get(k, {}).get("status") == "PASS" for k in ("integer", "truth", "intent")
        ):
            check(t in admitted, t)
    result["unique_laws"] = Counter(
        r["intent"]["status"]
        for r in cases.values()
        if "intent" in r and r["integer"]["status"] == "PASS"
    )
    return result


def publish(items, rows, scripts, conflicts, graphs, samples, lexical, extra):
    DEST.mkdir(exist_ok=True)
    for name, data in [
        ("extracted", items),
        ("queries", rows),
        ("proofs", scripts),
        ("conflicts", conflicts),
        ("graphs", graphs),
        ("samples", samples),
        ("lexical", lexical),
        ("extra-proofs", extra),
    ]:
        (DEST / (name + ".jsonl")).write_text(jsonl(data))
    (DEST / "summary.json").write_text(
        json.dumps(summarize(DEST), indent=2, sort_keys=True) + "\n"
    )


def run(a):
    from tools.benchmark.structured_study import observations, prepare

    items = list(infer(a.root))
    conflicts = list(controls(a.root))
    prepare(a, alternate=False)
    launch(a, catalog(items))
    baseline, old = observations(a)
    for b, x in zip(read(FE / "outputs/queries.jsonl"), baseline, strict=True):
        b.pop("proof", None)
        x.pop("proof", None)
        check(b == x, x["task"])
    rows, scripts = collect(a, catalog(items))
    samples = []
    extra = {}
    for obs, proofs in probes(a, items):
        samples.append(obs)
        extra.update(proofs)
    graphs = []
    lexical = []
    for dest, stream in [
        (graphs, graph_checks(a, items)),
        (lexical, lexical_controls(a)),
    ]:
        for obs, proof in stream:
            dest.append(obs)
            if proof:
                extra[obs["proof"]] = proof
    compile_proofs(
        a,
        old + scripts + list(extra.values()),
        extra=("ReturnImage.v", "DomainImage.v"),
    )
    publish(items, rows, scripts, conflicts, graphs, samples, lexical, extra.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("root", "binary", "runtime", "batch", "regression"):
        parser.add_argument("--" + k, type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    a = parser.parse_args()
    if a.batch:
        if not all((a.root, a.binary, a.runtime, a.regression)):
            parser.error("supply both source batches and the runtime")
        run(a)
    check(summarize(DEST) == load(DEST / "summary.json"), "independent intent audit")
    print("Checked task provenance, paired laws, graph proofs and new inputs.")
