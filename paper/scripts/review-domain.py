"""Check existence of a QCP exit at exceptional IEEE floating-point inputs."""

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

import z3

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.contract_float import _bind, _branch
from spectest.contract_query import _range
from tools.contract_review import annotation

VALUES = {
    "nan": z3.fpNaN,
    "inf": z3.fpPlusInfinity,
    "-inf": z3.fpMinusInfinity,
    "zero": z3.fpPlusZero,
    "-zero": z3.fpMinusZero,
}
TYPES = {"fp32": "float", "fp64": "double"}
FIELDS = ("id", "source", "line", "function", "argument", "value", "entry", "exit")


def outcomes(contract, bits, slot, make_value):
    """Keep With witnesses symbolic across the entry and exit checks."""
    env = {}
    solver = z3.Solver()
    solver.set(timeout=5000)

    def guard(var, layout):
        if z3.is_int(var):
            solver.add(_range(var, layout, bits))
        elif layout != {
            "kind": "basic",
            "name": "float" if var.sort() == z3.Float32() else "double",
        }:
            raise ValueError(f"float signature mismatch for {var}")

    for i, decl in enumerate(contract["args"]):
        var = _bind(decl, None, env)
        guard(var, decl["layout"])
        if z3.is_fp(var):
            # Use SMT equality for the selected representation. Numeric
            # fp.eq would exclude NaN and collapse the two signed zeros.
            constructor = make_value if i == slot else z3.fpPlusZero
            solver.add(var == constructor(var.sort()))
        else:
            solver.add(var == 0)
    for decl in contract["with"]:
        _bind(decl, None, env)
    solver.add(z3.Or([_branch(item, env) for item in contract["require"]]))
    entry = solver.check()
    if entry != z3.sat:
        return str(entry), ""

    binder = contract["return_binder"]
    if binder and binder["symbol"] == contract["result"]:
        guard(_bind(binder, None, env), contract["return_layout"])
    elif binder or contract["result"] is not None or contract["return_type"] != "void":
        raise ValueError("unsupported result expression")
    solver.add(z3.Or([_branch(item, env) for item in contract["ensure"]]))
    return str(entry), str(solver.check())


def identity(contract, params, body):
    """Check the source shape covered by the binary32 and binary64 domain lemmas."""
    if len(contract["args"]) != 1 or contract["with"]:
        return False
    arg = contract["args"][0]
    name = re.escape(arg["name"])
    ctype = TYPES[arg["type"]]
    return (
        contract["return_type"] == ctype
        and contract["return_binder"]["type"] == arg["type"]
        and re.fullmatch(rf"{ctype}\s+{name}", params.strip()) is not None
        and re.fullmatch(
            rf"Require\s+emp\s+Ensure\s+__return\s*==\s*{name}\s*&&\s*emp",
            body.strip(),
        )
        is not None
    )


def review(base, row):
    folder = base / row["id"]
    raw = (folder / "contracts/open/frontend.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != row["open_frontend.json_sha256"]:
        raise ValueError(f"frontend changed for {folder.name}")
    frontend = json.loads(raw)
    contract = frontend["contract"]
    slots = [i for i, d in enumerate(contract["args"]) if d["type"] in TYPES]
    if not slots:
        return
    job = json.loads((folder / "job.json").read_bytes())
    report = json.loads((folder / "report.json").read_bytes())
    if (
        hashlib.sha256(Path(job["source"]).read_bytes()).hexdigest()
        != report["source_sha256"]
        or not job["function"] == row["function"] == contract["function"]
        or contract["type_parameters"]
    ):
        raise ValueError(f"inconsistent declaration for {folder.name}")
    located = annotation(job)
    if located is None:
        raise ValueError(f"missing or ambiguous annotation for {folder.name}")
    line, params, body = located
    covered = identity(contract, params, body)
    bits = frontend["target_layout"]["architecture_bits"]
    for i in slots:
        for value, constructor in VALUES.items():
            entry, exit_ = outcomes(contract, bits, i, constructor)
            if exit_ == "unsat" and not (covered and value == "nan"):
                raise ValueError(
                    f"unclassified empty exit for {folder.name}, {i}, {value}"
                )
            if covered and (entry == "unsat" or (value == "nan" and exit_ == "sat")):
                raise ValueError(f"identity domain mismatch for {folder.name}, {value}")
            yield {
                "id": row["id"],
                "source": row["source"],
                "line": line,
                "function": row["function"],
                "argument": contract["args"][i]["name"],
                "value": value,
                "entry": entry,
                "exit": exit_,
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with (args.base / "contracts.csv").open(newline="") as f:
        cases = list(csv.DictReader(f))
    if len({row["id"] for row in cases}) != len(cases):
        raise ValueError("duplicate contract id")
    records = [r for case in cases for r in review(args.base, case)]
    with args.output.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    print(
        "Scanned",
        len(cases),
        "contracts,",
        len({r["id"] for r in records}),
        "with floating-point inputs",
    )
    print("Entry and exit", Counter((r["entry"], r["exit"]) for r in records))
    print("Verified empty exits", [r["id"] for r in records if r["exit"] == "unsat"])


if __name__ == "__main__":
    main()
