"""Inject wrong unique answers at the declaration level and check paired controls.

Only an independent, agreeing integer model on a total, realizable function
qualifies. Reflect the sole return equation once (mutant) or twice (control).
The export comparison and interval bijection transport the original unbound
verdict. Recheck uniqueness unbound and functionhood at every sampled binding.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import z3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from spectest.contract_branch import checked_branch
from spectest.contract_expectations import encode
from spectest.heap_encoding import type_info
from tools.compare_contract_runs import IDENTITY, align, read
from tools.contract_behavior import replay
from tools.contract_expectations import extract, get, verify
from tools.contract_regression import check
from tools.contract_review import annotation
from tools.qcp_regression import sha


def reflection(ctype):
    """Prove, over mathematical integers, that neither edit can overflow."""
    m = re.fullmatch(r"(u?)int(\d+)", ctype)
    if not m:
        raise ValueError("integer result required")
    info = type_info((m[1] or "i") + m[2], 32)
    lo, hi = info.lower, info.upper
    center = lo + hi
    x, rhs = z3.Ints("x rhs")
    y = center - x
    s = z3.Solver()
    s.add(x >= lo, x <= hi)
    # The equality equivalence holds even if a particular rhs is out of range.
    s.add(
        z3.Or(
            y < lo, y > hi, y == x, center - y != x, (y == rhs) != (x == center - rhs)
        )
    )
    if s.check() != z3.unsat:
        raise ValueError("invalid reflection")
    return center


def transformed(contract, count):
    """Expected full export. No other constraint may mention the result."""
    if count not in (0, 1, 2):
        raise ValueError("invalid edit count")
    center = reflection(contract["return_type"])
    [post] = contract["ensure"]
    result = contract["result"]
    lhs = result + " == "
    facts = checked_branch(post).facts
    if (
        not facts
        or not facts[0].startswith(lhs)
        or len(re.findall(rf"\b{re.escape(result)}\b", post["text"])) != 1
    ):
        raise ValueError("expected a single result definition")
    rhs = facts[0][len(lhs) :]
    literal = f"(- {-center})" if center < 0 else str(center)
    for _ in range(count):
        rhs = f"({literal} - {rhs})"
    text = post["text"].replace(facts[0], lhs + rhs, 1)
    return contract | {"ensure": [post | {"text": text}]}


def edit(job, center, count):
    region = annotation(job)
    if not region:
        raise ValueError("expected a single annotated declaration")
    line, _, body = region
    text = Path(job["source"]).read_text()
    offset = sum(map(len, text.splitlines(keepends=True)[: line - 1]))
    start = text.index("/*@" + body + "*/", offset) + 3
    head, post = body.split("Ensure")
    m = re.fullmatch(r"(\s*__return\s*==\s*)([^&|]+)(\s*&&.*)?", post, re.DOTALL)
    if not m or len(re.findall(r"\b__return\b", post)) != 1:
        raise ValueError("expected an initial return equality")
    term = m[2].strip()
    for _ in range(count):
        term = f"(({center}) - ({term}))"
    changed = head + "Ensure" + m[1] + term + " " + (m[3] or "")
    return text[:start] + changed + text[start + len(body) :]


def confirm(row, folder, status="PASS", reason=None):
    if (
        row["status"] != status
        or row.get("entry") != "SAT"
        or (reason and row["reason"] != reason)
    ):
        raise ValueError(f"{folder}/{row['id']}: {row['status']} {row['reason']}")
    if row.get("check") == "function":
        for k in ("unique", "total"):
            if row["checks"][k]["status"] != "PASS":
                raise ValueError(f"unresolved {k} at {folder}")
    if "law" in row and not replay(folder / "contracts" / row["id"], row):
        raise ValueError(f"missing replay at {folder}")
    return row["status"]


def recover(job, contract, claim, witness):
    # Even when checking a counterexample, expose only pre-state coordinates.
    entry = {
        k: witness[k]
        for k in ("args", "values", "globals", "initial_bytes", "require_branch")
        if k in witness
    }
    trial = {"input": entry, "bind": claim["bind"], "index": claim["index"]}
    fields = (
        "name",
        "source",
        "sha256",
        "line",
        "dependencies",
        "dependency_check",
        "observed",
        "predicate",
    )
    matches = [
        m
        for m in extract(job, contract, [], [trial])
        if all(m[k] == claim[k] for k in fields)
    ]
    if len(matches) != 1 or matches[0]["dependency_check"] != "disjoint":
        raise ValueError("ambiguous, stale or dependent model")
    return matches[0]


def experiment(base, out, row, claims):
    key = row["id"]
    original = base / key / "contracts/unbound/frontend.json"
    if sha(original) != row["unbound_frontend.json_sha256"]:
        raise ValueError(f"stale export for {key}")
    job = get(base / key / "job.json")
    baseline = get(base / key / "report.json")
    frontend = get(original)
    contract = frontend["contract"]
    center = reflection(contract["return_type"])
    folder = out / key / "baseline"
    binds = [
        {"id": check_id, "check": check_id} for check_id in ("function", "realizable")
    ]
    for i, claim in enumerate(claims):
        if claim["bind"].keys() - {"args", "values", "memory", "types"}:
            raise ValueError("non-input field in binding")
        binds.append(dict(claim["bind"], id=f"pre{i}", law={"entry": True}))
    fn, common, *entries = check(dict(job, binds=binds), folder)
    verify(folder, sha(original), baseline)
    result = {k: row[k] for k in ("id", *IDENTITY)}
    result.update(
        original_function=confirm(fn, folder),
        original_common=confirm(common, folder),
        center=center,
        samples=len(entries),
    )
    probes = [{"id": "unique", "check": "unique"}]
    points = []
    for i, (claim, entry) in enumerate(zip(claims, entries, strict=True)):
        confirm(entry, folder)
        model = recover(job, contract, claim, entry["witness"])
        points.append(model)
        b = model["bind"]
        probes.extend(
            [dict(b, id=f"function{i}", check="function"), dict(b, id=f"event{i}")]
        )
        for kind in ("all", "some"):
            probes.append(dict(b, id=f"{kind}{i}", law={kind: model["predicate"]}))
    result["models"] = "|".join(sorted({m["name"] for m in points}))
    # Query the real edited annotations. Preserve the translation unit basename.
    source = Path(job["source"])
    for count, version in enumerate(("original", "mutant", "control")):
        src = source
        if count:
            src = out / key / "edits" / version / source.parent.name / source.name
            src.parent.mkdir(parents=True)
            src.write_text(edit(job, center, count))
        folder = out / key / version
        active = dict(job, source=str(src), binds=probes)
        unique, *rows = check(active, folder)
        expected = transformed(contract, count)
        for probe, answer in zip(probes, [unique, *rows], strict=True):
            front = folder / "contracts" / probe["id"] / "frontend.json"
            if probe["id"] != answer["id"] or get(front) != (
                frontend | {"contract": expected}
            ):
                raise ValueError(
                    f"unexpected change to the exported relation at {front}"
                )
        verify(
            folder,
            sha(folder / "contracts/unique/frontend.json"),
            baseline | {"source_sha256": sha(src)},
        )
        result[version + "_unique"] = confirm(unique, folder)
        if count:
            result[version + "_function"] = "by_bijection"
        result[version + "_sha256"] = sha(src)
        for i, model in enumerate(points):
            f, event, all_, some = rows[4 * i : 4 * i + 4]
            result[version + "_fixed"] = confirm(f, folder)
            confirm(event, folder)
            bad = count == 1
            for kind, answer, reason in (
                (
                    "all",
                    all_,
                    "forbidden_observation" if bad else "all_observations_allowed",
                ),
                (
                    "some",
                    some,
                    "required_observation_missing"
                    if bad
                    else "required_observation_covered",
                ),
            ):
                result[version + "_" + kind] = confirm(
                    answer, folder, "FAIL" if bad else "PASS", reason
                )
                if bad:
                    recover(active, expected, model, answer["witness"])
            recover(active, expected, model, event["witness"])
            value = model["observed"]["return"]
            target = center - value if bad else value
            if event["witness"]["return_value"] != target or (
                bad and all_["witness"]["return_value"] != target
            ):
                raise ValueError(f"unexpected return at {folder}/{i}")
            model[version] = event["witness"]["return_value"]
    (out / key / "points.jsonl").write_text("".join(encode(m) + "\n" for m in points))
    return result


def select(records, claims):
    by_id = defaultdict(list)
    for item in claims:
        if item["kind"] == "model" and item["dependency_check"] == "disjoint":
            by_id[item["id"]].append(item)
    for key, row in records.items():
        items = by_id[key]
        identities = {(i["index"], i["sha256"], i["line"], i["name"]) for i in items}
        if len(items) != int(row["models"]) or len(identities) != len(items):
            raise ValueError(f"missing or duplicate model claims for {key}")
        if row["single"] != "1" or not items:
            continue
        if all(
            c["decision"] == "agrees"
            and c["observed"].keys() == {"return"}
            and type(c["observed"]["return"]) is int
            for c in items
        ):
            yield key, items


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "scan", "out"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    base, scan, out = a.base.resolve(), a.scan.resolve(), a.out.resolve()
    records = read(scan / "results.csv", (*IDENTITY, "single", "models"))
    corpus = read(base / "contracts.csv", (*IDENTITY, "unbound_frontend.json_sha256"))
    align(corpus, records, scan)
    with (scan / "claims.jsonl").open() as f:
        selected = list(select(records, map(json.loads, f)))
    out.mkdir(parents=True)
    if not selected:
        raise ValueError("no eligible model matches")
    rows = [experiment(base, out, corpus[k], items) for k, items in selected]
    with (out / "controls.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(
        "declarations",
        len(records),
        "model matches",
        sum(int(r["models"]) > 0 for r in records.values()),
        "eligible",
        len(rows),
        "samples",
        sum(r["samples"] for r in rows),
    )
    with (out / "points.jsonl").open("w") as f:
        for row in rows:
            key = row["id"]
            with (out / key / "points.jsonl").open() as points:
                for point in map(json.loads, points):
                    fields = (
                        "index",
                        "sha256",
                        "line",
                        "name",
                        "original",
                        "mutant",
                        "control",
                    )
                    f.write(encode({"id": key, **{k: point[k] for k in fields}}) + "\n")
    for version in ("original", "mutant", "control"):
        print(
            version,
            Counter(
                tuple(
                    r[version + "_" + field]
                    for field in ("unique", "fixed", "all", "some")
                )
                for r in rows
            ),
        )


if __name__ == "__main__":
    main()
