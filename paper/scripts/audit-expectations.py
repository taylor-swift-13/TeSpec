"""Check the expectation ledgers and re-evaluate their mathematical models.

With --base, also reconstruct the inputs, sources, typed projections and
declaration edits from a fresh contract-only export of the same corpus.
"""

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.contract_expectations import (
    Fact,
    classify,
    compare_interfaces,
    encode,
    observation_law,
    proposals,
    signature,
    single,
)
from spectest.contract_models import _Equations, _library
from spectest.contract_task_text import inspect, resolve_references
from tools.compare_contract_runs import IDENTITY, align, read
from tools.contract_expectations import extract, get, named_edges, summary
from tools.contract_model_controls import edit, reflection, select
from tools.contract_review import bytes_map
from tools.qcp_regression import sha

CORPUS = ROOT / "regression/qcp-398"
D = CORPUS / "expectations"
EXPORT = "unbound_frontend.json_sha256"
LAWS = ("footprint", "contents", "arguments")


def lines(name):
    return [json.loads(s) for s in (D / (name + ".jsonl")).read_text().splitlines()]


def group(records, data, index=None):
    table = defaultdict(list)
    for row in records:
        key = row["id"]
        assert key in data
        if index:
            assert row[index] == len(table[key]), (key, index)
        table[key].append(row)
    return table


def hypotheses(data):
    corpus = read(CORPUS / "contracts.csv", (*IDENTITY, EXPORT))
    align(data, corpus, CORPUS)
    old = read(CORPUS / "behavior/behavior.csv", (*IDENTITY, "export"))
    new = read(D / "hypotheses.csv", (*IDENTITY, "export"))
    counts = (
        [(177, 66, 155), (154, 118, 126), (70, 118, 103)],
        [(175, 66, 157), (154, 119, 125), (70, 122, 99)],
    )
    cohorts = []
    for table, expected in zip((old, new), counts, strict=True):
        align(data, table, "hypotheses")
        for k, r in table.items():
            assert (
                r["export"] == corpus[k][EXPORT]
                and r["fixed_membership"] == old[k]["fixed_membership"]
            ), k
        for field, (passed, failed, unknown) in zip(LAWS, expected, strict=True):
            states = Counter(r[field] for r in table.values() if r[field])
            assert states == {"PASS": passed, "FAIL": failed, "UNKNOWN": unknown}, (
                field,
                states,
            )
        cohorts.append(
            {
                k
                for k, r in table.items()
                if data[k]["unbound_function"] == "PASS"
                and any(r[f] == "FAIL" for f in LAWS)
            }
        )
    delta = Counter(
        (old[k][f], new[k][f]) for k in data for f in LAWS if old[k][f] != new[k][f]
    )
    assert delta == {
        ("UNKNOWN", "FAIL"): 8,
        ("FAIL", "UNKNOWN"): 3,
        ("PASS", "UNKNOWN"): 2,
    }, delta
    assert len(cohorts[0]) == 56 and cohorts[0] == cohorts[1]
    return old, cohorts[0]


def samples(data, focus):
    rows = lines("samples")
    trials = group(rows, data, "index")
    assert trials.keys() == data.keys()
    assert Counter((t["entry"], t["transition"]) for t in rows) == {
        ("PASS", "PASS"): 719,
        ("PASS", "UNKNOWN"): 187,
        ("UNKNOWN", "UNKNOWN"): 47,
        ("UNKNOWN", "PASS"): 6,
        ("FAIL", "INVALID_INPUT"): 79,
    }
    assert Counter(t["entry"] for t in rows if t["id"] in focus) == {
        "PASS": 239,
        "FAIL": 70,
    }
    for t in rows:
        assert t["bind"].keys() <= {"args", "values", "types", "memory"}
        assert ("input" in t) == (t["entry"] == "PASS")
        assert ("event" in t) == (t["transition"] == "PASS")
        for field in ("input", "event"):
            if field in t:
                w = t[field]
                bytes_map(w["initial_bytes"])
                assert (
                    ("return_value" in w) == ("final_bytes" in w) == (field == "event")
                )
                if field == "event":
                    bytes_map(w["final_bytes"])
    return trials


def words(graph):
    b = bytes(v for _, v in sorted(graph))
    assert len(b) % 4 == 0
    return [
        int.from_bytes(b[j : j + 4], "big", signed=True) for j in range(0, len(b), 4)
    ]


@cache
def library(source):
    root = (ROOT / "runtime/qcip").resolve()
    path = (root / source).resolve()
    assert path.is_relative_to(root)
    return {m.name: m for m in _library(source, path.read_bytes())}


def check_model(c, trial):
    m = library(c["source"])[c["name"]]
    assert (m.sha256, m.line) == (c["sha256"], c["line"])
    assert c["dependencies"] == [name for name, _ in m.definitions]
    assert c["dependency_graph"] == {name: list(xs) for name, xs in m.graph}
    assert c["dependency_check"] == "disjoint" and c["basis"] == "conditional"
    x = trial["input"]
    assert encode(x) == encode(c["answers"]["entry"]["witness"])
    assert bytes_map(x["initial_bytes"]) == bytes_map(
        [(b["address"], b["value"]) for b in c["bind"]["memory"]]
    )
    # The archived equations all consume one vector of signed 32-bit words.
    # Decode its storage directly, independently of the exit observation.
    assert m.domain == ("list Z",)
    args = [words(x["initial_bytes"])]
    assert args == list(x["values"].values())
    value = _Equations(m).evaluate(m, args)
    observed = c["observed"]
    assert observation_law(observed) == c["predicate"]
    event = trial["event"]
    if type(value) is int:
        assert observed == {"return": value} and event["return_value"] == value
    else:
        assert words(observed["bytes"]) == value
        assert bytes_map(observed["bytes"]) == bytes_map(event["final_bytes"])


def evidence(data, docs, trials):
    items = lines("claims")
    claims = group(items, data, "ordinal")
    assert Counter((c["kind"], c["basis"], c["decision"]) for c in items) == {
        ("model", "conditional", "agrees"): 141,
        ("task", "conditional", "input_admitted"): 28,
        ("task", "conditional", "input_excluded"): 1,
        ("task", "conditional", "forbidden"): 16,
        ("task", "documented", "forbidden"): 6,
    }
    replay = {
        ("entry", "PASS"): ("required_input_admitted", {"active": "sat"}),
        ("entry", "FAIL"): ("required_input_excluded", {"entry": "unsat"}),
        ("all", "PASS"): (
            "all_observations_allowed",
            {"active": "sat", "relation": "unsat"},
        ),
        ("all", "FAIL"): ("forbidden_observation", {"violation": "sat"}),
        ("some", "PASS"): (
            "required_observation_covered",
            {"active": "sat", "relation": "unsat"},
        ),
    }
    for c in items:
        k = c["id"]
        answers = c["answers"]
        assert answers.keys() == (
            {"entry"} if c["predicate"] is None else {"entry", "some", "all"}
        )
        assert (
            classify(answers, single(data[k])) == c["decision"]
            and c["attributed"] is False
        )
        for field, r in answers.items():
            assert (r["reason"], r["replay"]) == replay[field, r["status"]]
            if "witness" in r:
                w = r["witness"]
                for tag in ("args", "values"):
                    assert c["bind"].get(tag, {}).items() <= w[tag].items()
        if c["kind"] == "model":
            check_model(c, trials[k][c["index"]])
        else:
            [doc] = [
                d
                for d in docs[k]
                if (d["sha256"], d["source"]) == (c["sha256"], c["source"])
            ]
            assert c["line"] in {
                a["line"] for t in ("examples", "commands", "bounds") for a in doc[t]
            }
            if c["predicate"] is not None:
                assert answers["some"]["status"] == "PASS"
                want = int(re.fullmatch(r"result == (-?\d+)", c["predicate"])[1])
                assert answers["all"]["witness"]["return_value"] != want
    return claims, items


def visible(w):
    # Argument order and types are checked separately against --base.
    return (
        sorted(map(encode, w["args"].values())),
        w.get("globals", {}),
        bytes_map(w["initial_bytes"]),
    )


def interfaces(data, trials):
    links, refs = lines("interfaces"), lines("directed")
    seen = set()
    for edge in links:
        pair = frozenset(tuple(edge[s]) for s in ("left", "right"))
        assert (
            len(pair) == 2
            and pair not in seen
            and all(single(data[k]) for k, _ in pair)
        )
        seen.add(pair)
        a, b = [trials[k][i]["event"] for k, i in pair]
        diff = []
        if edge["route"] == "visible":
            assert visible(a) == visible(b)
            if encode(a["return_value"]) != encode(b["return_value"]):
                diff.append("return")
            if bytes_map(a["final_bytes"]) != bytes_map(b["final_bytes"]):
                diff.append("storage")
        else:
            assert edge["route"] == "words"
            x, y = [
                words(w["final_bytes"])
                if w["return_value"] is None
                else [w["return_value"]]
                for w in (a, b)
            ]
            if x != y:
                diff.append("projected")
        assert diff == edge["differences"]
        if edge["same_text"]:
            assert edge["same_pre"] and not diff
    assert Counter((l["same_text"], tuple(l["differences"])) for l in links) == {
        (True, ()): 999,
        (False, ()): 236,
        (False, ("storage",)): 180,
        (False, ("return",)): 8,
        (False, ("projected",)): 1,
    }
    assert Counter(r["state"] for r in refs) == {"ADMITTED": 28, "no_target_entry": 16}
    for r in refs:
        assert r["provider"] in data and r["target"] in data
        ts = trials[r["target"]]
        if r["state"] == "ADMITTED":
            assert visible(ts[r["index"]]["input"]) == visible(r["provider_event"])
        else:
            assert all("input" not in t for t in ts)
    return links, refs


def controls(reports, items, base):
    rows = read(D / "controls.csv", IDENTITY)
    selected = dict(select(reports, items))
    assert (
        rows.keys() == selected.keys()
        and len(rows) == 19
        and sum(map(len, selected.values())) == 93
    )
    align({k: reports[k] for k in selected}, rows, "controls")
    center = reflection("int32")
    models = {(k, c["index"]): c for k, cs in selected.items() for c in cs}
    assert len({encode(c["bind"]) for c in models.values()}) == 8
    points = lines("points")
    assert len(points) == len(models) == 93
    for point in points:
        c = models.pop((point["id"], point["index"]))
        assert all(c[f] == point[f] for f in ("sha256", "name", "line"))
        assert all(type(point[v]) is int for v in ("original", "mutant", "control"))
        expected = c["observed"]["return"]
        assert point["original"] == point["control"] == expected
        assert point["mutant"] == center - expected != expected
        assert point["control"] == center - point["mutant"]
    assert not models
    for k, r in rows.items():
        assert int(r["samples"]) == len(selected[k]) and int(r["center"]) == center
        assert r["models"] == "|".join(sorted({c["name"] for c in selected[k]}))
        assert r["original_common"] == "PASS"
        digests = set()
        if base:
            job = get(base / k / "job.json")
        for n, v in enumerate(("original", "mutant", "control")):
            assert r[v + "_function"] == ("by_bijection" if n else "PASS")
            assert r[v + "_unique"] == r[v + "_fixed"] == "PASS"
            assert r[v + "_some"] == r[v + "_all"] == ("FAIL" if n == 1 else "PASS")
            digest = r[v + "_sha256"]
            assert re.fullmatch("[0-9a-f]{64}", digest) and digest not in digests
            digests.add(digest)
            if base:
                raw = (
                    edit(job, center, n).encode()
                    if n
                    else Path(job["source"]).read_bytes()
                )
                assert hashlib.sha256(raw).hexdigest() == digest


def regenerate(base, data, old, docs, trials, claims, links, refs):
    corpus = read(base / "contracts.csv", (*IDENTITY, EXPORT))
    align(data, corpus, base)
    jobs, cs, raw = {}, {}, {}
    for k, r in data.items():
        root = base / k
        jobs[k] = job = get(root / "job.json")
        report = get(root / "report.json")
        src = Path(job["source"])
        assert sha(src) == report["source_sha256"]
        assert all(t["execution"] == "NOT_RUN" for t in report["results"])
        p = root / "contracts/unbound/frontend.json"
        assert sha(p) == old[k]["export"] == corpus[k][EXPORT]
        assert old[k]["fixed_membership"] == corpus[k]["open"]
        frontend = get(p)
        assert frontend["execution"] == "NOT_RUN"
        cs[k] = frontend["contract"]
        raw[k] = inspect(src)
        seed = next(b.copy() for b in job["binds"] if b["id"] == "open")
        del seed["id"]
        expected = list(proposals(seed, signature(cs[k]), 12 if single(r) else 1))
        assert encode(expected) == encode([t["bind"] for t in trials[k]]), k
    sources = resolve_references(raw, {k: c["function"] for k, c in cs.items()})
    for k in data:
        assert docs[k] == [dict(d, id=k) for d in sources[k]]
        generated = extract(jobs[k], cs[k], sources[k], trials[k])
        for g, c in zip(generated, claims[k], strict=True):
            fields = {"id", "ordinal", "attributed", "decision", "answers"}
            assert encode(g) == encode(
                {f: v for f, v in c.items() if f not in fields}
            ), k
    facts = (
        Fact(k, t["index"], cs[k], t["event"])
        for k in data
        if single(data[k])
        for t in trials[k]
        if "event" in t
    )
    assert list(compare_interfaces(facts)) == links
    assert set(named_edges(data, base)) == {
        (r["target"], r["provider"], r["line"]) for r in refs
    }
    for r in refs:
        if r["state"] == "ADMITTED":
            k, b, i = r["target"], r["provider"], r["index"]
            assert (
                Fact(k, i, cs[k], trials[k][i]["input"]).direct()
                == Fact(b, 0, cs[b], r["provider_event"]).direct()
            )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", type=Path)
    base = p.parse_args().base
    data = read(
        CORPUS / "behavior/comparison.csv",
        (*IDENTITY, "unbound_function", "unbound_uniform"),
    )
    reports = read(D / "results.csv", IDENTITY)
    align(data, reports, D)
    assert len(data) == 398 and sum(map(single, data.values())) == 190
    old, focus = hypotheses(data)
    trials = samples(data, focus)
    docs = group(lines("documents"), data)
    assert sum(map(len, docs.values())) == 22
    claims, items = evidence(data, docs, trials)
    links, refs = interfaces(data, trials)
    for row in summary(data, old, docs, trials, claims, links, refs):
        assert {f: str(v) for f, v in row.items()} == reports[row["id"]], row["id"]
    assert focus == {k for k, r in reports.items() if r["cohort"] == "1"}
    assert Counter(reports[k]["boundary"] for k in focus) == {
        "checked": 51,
        "only_replicas": 3,
        "no_aligned_source": 2,
    }
    assert sum(int(reports[k]["peers"]) > 0 for k in focus) == 42
    controls(reports, items, base)
    if base:
        regenerate(base, data, old, docs, trials, claims, links, refs)
    print(
        f"Expectations: {len(data)} declarations, {len(focus)} in both cohorts, "
        f"{len(items)} claims, {len(links)} alignments, 19 paired controls "
        "(93 observations on 8 distinct bindings)"
    )


if __name__ == "__main__":
    main()
