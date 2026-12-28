"""Replay both outcomes of a declaration pair as fully pinned membership tests."""

import argparse
import csv
import hashlib
import json
import re
import struct
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

ARCHIVE = ROOT / "regression/qcp-398"


def annotation(job):
    """Locate a single annotated prototype or definition in the frozen files."""
    src = Path(job["source"]).read_text()
    pattern = (
        r"\b"
        + re.escape(job["function"])
        + r"\s*\((?P<params>[^;{}()]*)\)\s*/\*@(?P<body>.*?)\*/"
    )
    matches = [
        d
        for d in re.finditer(pattern, src, re.DOTALL)
        if (
            not job.get("spec")
            or re.match(r"\s*" + re.escape(job["spec"]) + r"\b", d["body"])
        )
        and "Require" in d["body"]
        and "Ensure" in d["body"]
    ]
    if len(matches) != 1:
        return None
    d = matches[0]
    return src.count("\n", 0, d.start()) + 1, d["params"], d["body"]


def encoded(x):
    return json.dumps(x, sort_keys=True, allow_nan=False)


def bytes_map(rows):
    cells = dict(rows)
    if len(cells) != len(rows) or any(
        type(k) != int
        or k < 0
        or k >= 2**32
        or v is not None
        and (type(v) != int or not 0 <= v < 256)
        for k, v in rows
    ):
        raise ValueError("invalid byte graph")
    return cells


def number(value, decl):
    if decl and decl["type"] in ("fp32", "fp64"):
        ty = decl["type"]
        bits = struct.pack(">f" if ty == "fp32" else ">d", float(value))
        return ty + ":0x" + bits.hex()
    return value


def binding(w, contract, *, representation=True):
    """Pin an entry and any proposed exit. Optionally use logical values verbatim."""

    def pin(value, decl):
        return number(value, decl) if representation else value

    objects = contract.get("globals", [])
    before = bytes_map(w["initial_bytes"])

    def memory(cells):
        return [
            {"address": k, "type": "unsigned char", "value": v}
            for k, v in sorted(cells.items())
        ]

    typed = []
    for obj in objects:
        name = obj["name"]
        addr = w["globals"][name]
        kind = obj["layout"]
        ptr = kind["kind"] == "pointer"
        if obj["size"] != 4 or not (ptr or kind == {"kind": "basic", "name": "int"}):
            raise ValueError("unsupported global")
        raw = bytes(before.pop(addr + i) for i in range(4))
        typed.append(
            {
                "address": addr,
                "type": "void*" if ptr else "int",
                "lvalue": name,
                "value": int.from_bytes(raw, "big", signed=not ptr),
            }
        )

    def pinned(group, values):
        if {d["name"] for d in group} != values.keys():
            raise ValueError("incomplete model")
        return {d["name"]: pin(values[d["name"]], d) for d in group}

    result = {
        "args": pinned(contract["args"], w["args"]),
        "values": pinned(contract["with"], w["values"]),
        "memory": typed + memory(before),
    }
    if "return_value" in w:
        result["outcome"] = {
            "return": pin(w["return_value"], contract["return_binder"]),
            "memory": memory(bytes_map(w["final_bytes"])),
        }
    return result


def difference(a, b):
    if any(
        encoded(a.get(k)) != encoded(b.get(k))
        for k in ["args", "values", "globals", "require_branch"]
    ) or bytes_map(a["initial_bytes"]) != bytes_map(b["initial_bytes"]):
        raise ValueError("different entries")
    x, y = (bytes_map(item["final_bytes"]) for item in (a, b))
    common = x.keys() & y.keys()
    diff = []
    if encoded(a["return_value"]) != encoded(b["return_value"]):
        diff.append("return")
    if x.keys() != y.keys():
        diff.append("domain")
    if any((x[t] is None) != (y[t] is None) for t in common):
        diff.append("initialization")
    if any(x[t] != y[t] and None not in (x[t], y[t]) for t in common):
        diff.append("value")
    if not diff:
        raise ValueError("identical observations")
    return "+".join(diff)


def replay(task):
    from tools.contract_regression import check

    base, out, i, pair = task
    job = json.loads((base / i / "job.json").read_bytes())
    front = json.loads((base / i / "contracts/unbound/frontend.json").read_bytes())
    difference(*pair)
    binds = [
        dict(binding(w, front["contract"]), id=k)
        for k, w in zip(("left", "right"), pair, strict=True)
    ]
    answers = check(dict(job, binds=binds), out / i)
    if [x["id"] for x in answers] != ["left", "right"]:
        raise ValueError(f"incomplete replay for {i}")
    return i, [
        r["relation"] if r["relation"] != "UNKNOWN" else "UNKNOWN/" + r["reason"]
        for r in answers
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=Path, default=ARCHIVE / "variations.json")
    args = parser.parse_args()
    pairs = json.loads(args.pairs.read_bytes())["unbound"]
    with ProcessPoolExecutor(3) as pool:
        results = dict(
            pool.map(replay, ((args.base, args.out, i, p) for i, p in pairs.items()))
        )
    records = []
    for row in csv.DictReader((args.base / "contracts.csv").read_text().splitlines()):
        i = row["id"]
        if (row["unbound"] == "ADMITTED") != (i in pairs):
            raise ValueError(f"changed pair decision for {i}")
        if i not in pairs:
            continue
        job = json.loads((args.base / i / "job.json").read_bytes())
        line, _, body = annotation(job)
        if (
            hashlib.sha256(Path(job["source"]).read_bytes()).hexdigest()
            != json.loads((args.base / i / "report.json").read_bytes())["source_sha256"]
        ):
            raise ValueError(f"source changed for {i}")
        pair = pairs[i]
        records.append(
            {
                "id": i,
                "source": row["source"],
                "line": line,
                "function": row["function"],
                "spec": row["spec"],
                "annotation_sha256": hashlib.sha256(body.encode()).hexdigest(),
                "pair_sha256": hashlib.sha256(encoded(pair).encode()).hexdigest(),
                "difference": difference(*pair),
                "left": results[i][0],
                "right": results[i][1],
            }
        )
    if len(records) != len(results):
        raise ValueError("unexpected pair")
    with (args.out / "replay.csv").open("w") as f:
        writer = csv.DictWriter(f, list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    print("replayed", len(results))
    for i, a in results.items():
        if any(r != "ADMITTED" for r in a):
            print(i, a)


if __name__ == "__main__":
    main()
