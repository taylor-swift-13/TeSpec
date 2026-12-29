"""Recover and test candidate requirements without executing any C body.

Inputs: declaration batch and its fresh function/common-outcome verdicts.
The previous hypotheses identify a review cohort only after extraction.
No previous observation, hand-written requirement, or mutation is an oracle.
"""

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from spectest.contract_expectations import (
    Fact,
    classify,
    compare_interfaces,
    encode,
    independence,
    observation_law,
    proposals,
    signature,
    single,
)
from spectest.contract_law import Law
from spectest.contract_models import models
from spectest.contract_task_text import bind_examples, inspect, resolve_references
from spectest.errors import JobError
from tools.compare_contract_runs import IDENTITY, align, load, read
from tools.contract_behavior import replay
from tools.contract_regression import check
from tools.contract_review import annotation, binding
from tools.qcp_regression import sha


def get(path):
    return json.loads(path.read_bytes())


def verify(folder, expected, baseline):
    report = get(folder / "report.json")
    if any(
        report[k] != baseline[k]
        for k in ("source_sha256", "executor_sha256", "function")
    ):
        raise ValueError(f"source or executor changed: {folder}")
    for path in folder.glob("contracts/*/frontend.json"):
        if sha(path) != expected:
            raise ValueError(f"export changed: {path}")


def sample(task):
    base, out, key, record, budget = task
    job = get(base / key / "job.json")
    baseline = get(base / key / "report.json")
    exported = base / key / "contracts/unbound/frontend.json"
    if sha(exported) != record["unbound_frontend.json_sha256"]:
        raise ValueError(f"stale export for {key}")
    c = get(exported)["contract"]
    seed = next(b for b in job["binds"] if b["id"] == "open")
    if seed.keys() - {"id", "args", "values", "memory", "types"}:
        raise ValueError(f"unexpected observation for {key}")
    binds = []
    trials = []
    for n, bind in enumerate(
        proposals({k: v for k, v in seed.items() if k != "id"}, signature(c), budget)
    ):
        binds.extend(
            [dict(bind, id=f"pre{n}", law={"entry": True}), dict(bind, id=f"post{n}")]
        )
        trials.append({"id": key, "index": n, "bind": bind})
    folder = out / "samples" / key
    rows = check(dict(job, binds=binds), folder)
    verify(folder, sha(exported), baseline)
    for trial, pre, post in zip(trials, rows[::2], rows[1::2], strict=True):
        trial.update(entry=pre["status"], transition=post["status"])
        # Never recover an input from Ensure when testing a mathematical model.
        if pre["status"] == "PASS":
            trial["input"] = pre["witness"]
        else:
            trial["entry_reason"] = pre["reason"]
        if post["status"] == "PASS":
            trial["event"] = post["witness"]
        else:
            trial["transition_reason"] = post["reason"]
    return trials


def pin_model_input(trial, c):
    # A projected answer belongs to one decoded call. Keep even coordinates
    # omitted in the original seed. Array globals have no scalar lvalue tag,
    # so replay their entire footprint and check the locations again below.
    x = trial["input"]
    try:
        bind = binding(x, c)
    except ValueError:
        if not c.get("globals") or not all(
            d["layout"]["kind"] == "array" for d in c["globals"]
        ):
            raise
        bind = binding(x, c | {"globals": []})
    if "types" in trial["bind"]:
        bind["types"] = trial["bind"]["types"]
    return bind


def extract(job, c, docs, trials):
    sig = signature(c)
    for doc in docs:
        provenance = {k: doc[k] for k in ("source", "sha256", "via") if k in doc}
        for row in bind_examples(doc, sig):
            yield {"kind": "task", **provenance, **row}
    tokens = {
        t
        for side in ("require", "ensure")
        for b in c[side]
        for t in re.findall(r"[A-Za-z_]\w*", b["text"])
    }
    for trial in trials:
        if "input" not in trial:
            continue
        for m in models(job, sig, trial["input"]):
            # Dependencies are the transitive local support of the model.
            overlap = independence(tokens, [m["name"]], m["dependency_graph"])
            try:
                pinned = pin_model_input(trial, c)
            except (TypeError, ValueError, KeyError):
                yield {
                    "kind": "model",
                    **m,
                    "dependency_check": overlap,
                    "index": trial["index"],
                    "decision": "unsupported_pin",
                }
                continue
            yield {
                "kind": "model",
                **m,
                "dependency_check": overlap,
                "index": trial["index"],
                "bind": pinned,
                "predicate": observation_law(m["observed"]),
            }


def evaluate(task):
    base, out, key, docs, trials, is_single = task
    job = get(base / key / "job.json")
    original = base / key / "contracts/unbound/frontend.json"
    c = get(original)["contract"]
    claims = list(extract(job, c, docs, trials))
    labels = defaultdict(set)
    for item in claims:
        if item["kind"] == "task" and item["basis"] == "documented":
            labels[encode(item["bind"])].add(item["predicate"])
    queries = {}
    for n, claim in enumerate(claims):
        claim.update(id=key, ordinal=n)
        if claim.get("dependency_check", "disjoint") != "disjoint":
            claim["decision"] = claim["dependency_check"]
            continue
        if "decision" in claim:
            continue
        formula = claim["predicate"]
        if formula:
            try:
                Law({"all": formula}).validate(c)
            except JobError as exc:
                claim.update(decision="unsupported_observation", detail=str(exc))
                continue
        goals = {"entry": True}
        if formula is not None:
            goals.update(all=formula, some=formula)
        claim["queries"] = {}
        for kind, value in goals.items():
            b = claim["bind"] | {"law": {kind: value}}
            code = encode(b)
            item = queries.setdefault(code, dict(b, id="test" + str(len(queries))))
            claim["queries"][kind] = item["id"]
    if not queries:
        return claims
    folder = out / "laws" / key
    rows = check(dict(job, binds=list(queries.values())), folder)
    verify(folder, sha(original), get(base / key / "report.json"))
    evidence = {}
    for row in rows:
        item = {k: row[k] for k in ("status", "reason", "entry", "witness") if k in row}
        item["replay"] = replay(folder / "contracts" / row["id"], row)
        evidence[row["id"]] = item
    for claim in claims:
        if "queries" not in claim:
            continue
        answers = {k: evidence[i] for k, i in claim.pop("queries").items()}
        claim["answers"] = answers
        claim["decision"] = classify(answers, is_single)
        if claim["kind"] == "model":
            x = trials[claim["index"]]["input"]
            ident = Fact(key, 0, c, x).direct()
            if answers["entry"]["status"] != "PASS" or any(
                Fact(key, 0, c, r["witness"]).direct() != ident
                for r in answers.values()
                if "witness" in r
            ):
                claim["decision"] = "model_input_not_reproduced"
        # Excluding a documented answer is a conflict with that example.
        # A single example cannot alone rule out alternative correct answers.
        # Conflicting source labels require an explicit client interpretation.
        claim["attributed"] = (
            claim["kind"] == "task"
            and claim["basis"] == "documented"
            and len(labels[encode(claim["bind"])]) == 1
            and answers.get("some", {}).get("status") == "FAIL"
            and claim["decision"] in {"unique_conflict", "missing"}
        )
    return claims


def save(path, rows):
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(encode(row) + "\n")


def named_edges(data, base):
    """Only QCP labels explicitly linked on the same function declaration."""
    table = {
        (r["source"], r["function"], r["spec"]): k for k, r in data.items() if r["spec"]
    }
    for key, r in data.items():
        if not r["spec"]:
            continue
        ann = annotation(get(base / key / "job.json"))
        if not ann:
            continue
        line, _, body = ann
        link = re.match(r"\s*(\w+)\s*<=\s*(\w+)\s+(?=With\b|Require\b)", body)
        if link and link[1] == r["spec"]:
            other = table.get((r["source"], r["function"], link[2]))
            if other and other != key:
                yield key, other, line


def directed(base, out, data, cs, trials):
    """Sample a declared A <= B link. A projected output of B must be
    admitted by A at the same visible input. B locals never constrain A.
    This checks individual events, not a universal proof of refinement.
    """

    def run(key, bind, path):
        job = get(base / key / "job.json")
        [answer] = check(dict(job, binds=[dict(bind, id="point")]), path)
        verify(
            path,
            sha(base / key / "contracts/unbound/frontend.json"),
            get(base / key / "report.json"),
        )
        return answer

    for a, b, line in named_edges(data, base):
        link = {"target": a, "provider": b, "line": line}
        if not any("input" in s for s in trials[a]):
            yield {
                **link,
                "state": "no_target_entry",
                "reason": trials[a][0].get("entry_reason"),
            }
            continue
        for t in trials[a]:
            if "input" not in t:
                continue
            i = t["index"]
            folder = out / "directed" / a / str(i)
            x = t["input"]
            ident = Fact(a, i, cs[a], x).direct()
            row = {**link, "index": i}
            try:
                bind = binding(x, cs[a])
            except ValueError as e:
                yield {**row, "state": "unsupported_projection", "reason": str(e)}
                continue
            events = [
                s["event"]
                for s in trials[b]
                if "event" in s
                and Fact(b, s["index"], cs[b], s["event"]).direct() == ident
            ]
            if not events:
                # Expose just the visible input, with fresh private witnesses.
                source = run(
                    b, {k: bind[k] for k in ("args", "memory")}, folder / "provider"
                )
                if source["status"] != "PASS":
                    yield {
                        **row,
                        "state": "no_provider_event",
                        "reason": source["reason"],
                    }
                    continue
                events = [source["witness"]]
            for j, event in enumerate(events):
                if Fact(b, 0, cs[b], event).direct() != ident:
                    raise ValueError("input changed in provider")
                outcome = binding(event, cs[b])["outcome"]
                answer = run(a, bind | {"outcome": outcome}, folder / f"target{j}")
                yield {
                    **row,
                    "provider_event": event,
                    "state": answer["relation"],
                    "reason": answer["reason"],
                }


def summary(data, old, docs, trials, claims, links, refs):
    graph = defaultdict(list)
    declared = defaultdict(list)
    for edge in refs:
        for role in ("target", "provider"):
            declared[edge[role]].append(edge["state"])
    for edge in links:
        for key in ["left", "right"]:
            graph[edge[key][0]].append(edge)
    for key, r in data.items():
        s = trials[key]
        x = claims[key]
        peers = [l for l in graph[key] if not l["same_text"]]
        h = [
            k
            for k in ("footprint", "contents", "arguments")
            if old and old[key][k] == "FAIL"
        ]
        result = {
            "id": key,
            **{k: r[k] for k in IDENTITY},
            "single": int(single(r)),
            "cohort": int(bool(h) and r["unbound_function"] == "PASS"),
            "hypotheses": "|".join(h),
            "trials": len(s),
            "entries": sum("input" in a for a in s),
            "transitions": sum("event" in a for a in s),
            "documents": len(docs[key]),
            "task": sum(t["kind"] == "task" for t in x),
            "models": sum(t.get("dependency_check") == "disjoint" for t in x),
            "shared": sum(t.get("dependency_check") == "shared_definition" for t in x),
            "derived_admitted": declared[key].count("ADMITTED"),
            "derived_rejected": declared[key].count("REJECTED"),
            "derived_open": sum(
                state not in ("ADMITTED", "REJECTED") for state in declared[key]
            ),
            "matches": sum(t["decision"] == "agrees" for t in x),
            "conflicts": sum(t["decision"] == "unique_conflict" for t in x),
            "peers": len(peers),
            "replicas": len(graph[key]) - len(peers),
            "peer_differences": sum(bool(l["differences"]) for l in peers),
        }
        if (
            result["models"]
            or result["task"]
            or peers
            or result["derived_admitted"]
            or result["derived_rejected"]
        ):
            result["boundary"] = "checked"
        elif not result["entries"]:
            result["boundary"] = s[0]["entry_reason"]
        elif not result["transitions"]:
            result["boundary"] = s[0]["transition_reason"]
        elif not single(r):
            result["boundary"] = "no_model_or_task_and_no_unique_common_answer"
        else:
            result["boundary"] = "only_replicas" if graph[key] else "no_aligned_source"
        result["boundary"] = result["boundary"].splitlines()[0]
        yield result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "cardinality", "common", "out"):
        p.add_argument(arg, type=Path)
    p.add_argument(
        "--previous",
        type=Path,
        help="optional hypothesis ledger for post-hoc cohort labels",
    )
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--samples", type=int, default=12)
    a = p.parse_args()
    if a.samples < 1:
        p.error("positive sample limit required")
    out = a.out.resolve()
    out.mkdir(parents=True)
    base = a.base.resolve()
    data = load(a.cardinality, a.common)
    corpus = read(base / "contracts.csv", (*IDENTITY, "unbound_frontend.json_sha256"))
    if corpus.keys() != data.keys():
        raise ValueError("declaration batches differ")
    docs = {}
    cs = {}
    for key, r in data.items():
        if any(r[k] != corpus[key][k] for k in IDENTITY):
            raise ValueError(f"declaration mismatch {key}")
        docs[key] = inspect(Path(get(base / key / "job.json")["source"]))
        cs[key] = get(base / key / "contracts/unbound/frontend.json")["contract"]
    docs = resolve_references(docs, {k: c["function"] for k, c in cs.items()})
    save(
        out / "documents.jsonl",
        ({"id": i, **doc} for i, ds in docs.items() for doc in ds),
    )
    start = time.monotonic()
    with ProcessPoolExecutor(a.jobs) as pool:
        tasks = [
            (base, out, k, corpus[k], a.samples if single(r) else 1)
            for k, r in data.items()
        ]
        trials = dict(zip(data, pool.map(sample, tasks), strict=True))
        save(out / "samples.jsonl", (s for ts in trials.values() for s in ts))
        print(len(trials), "declarations sampled", flush=True)
        tasks = [(base, out, k, docs[k], trials[k], single(r)) for k, r in data.items()]
        claims = dict(zip(data, pool.map(evaluate, tasks), strict=True))
    save(out / "claims.jsonl", (t for ts in claims.values() for t in ts))
    facts = (
        Fact(k, s["index"], cs[k], s["event"])
        for k, ts in trials.items()
        if single(data[k])
        for s in ts
        if "event" in s
    )
    links = list(compare_interfaces(facts))
    save(out / "interfaces.jsonl", links)
    refs = list(directed(base, out, data, cs, trials))
    save(out / "directed.jsonl", refs)
    print("Named links", Counter(e["state"] for e in refs))
    # Old hypothesis outcomes only label the post-hoc review population.
    old = {}
    if a.previous:
        old = read(a.previous, (*IDENTITY, "export"))
        align(corpus, old, a.previous)
        for key, r in corpus.items():
            if r["unbound_frontend.json_sha256"] != old[key]["export"]:
                raise ValueError(f"old declaration mismatch {key}")
    results = list(summary(data, old, docs, trials, claims, links, refs))
    with (out / "results.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(results)
    print("Time", round(time.monotonic() - start, 2))
    print(
        "Claims",
        Counter(
            (t["kind"], t["basis"], t["decision"]) for ts in claims.values() for t in ts
        ),
    )
    print(
        "Interfaces",
        Counter((l["route"], l["same_text"], tuple(l["differences"])) for l in links),
    )
    for group in (results, [r for r in results if r["cohort"]]):
        print(
            len(group),
            "declarations",
            Counter(r["boundary"] for r in group).most_common(6),
        )
        print(
            Counter(
                k
                for r in group
                for k in (
                    "models",
                    "task",
                    "peers",
                    "replicas",
                    "peer_differences",
                    "conflicts",
                )
                if r[k]
            )
        )


if __name__ == "__main__":
    main()
