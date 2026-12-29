"""Compare FormalEval proof annotations against a primary QCP experiment.

Run the primary experiment first. Keep both arms in disjoint directories.
The audit compares source tokens, attached specifications, supporting files,
frontend exports, and input plans. It does not establish logical equivalence
of imported declarations. Top-level context changes are recorded separately.
"""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from spectest import core
from tools.benchmark.formaleval_inputs import examples
from tools.benchmark.formaleval_qcp import run, save
from tools.benchmark.formaleval_sources import (
    DEFAULT_ROOT,
    _definitions,
    _source,
    _tokens,
    build_index,
)
from tools.qcp_regression import sha

PRIMARY = Path("input/humaneval")
ANNOTATED = Path("annotated_input/humaneval")


def _digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def _read(path):
    return json.loads(path.read_bytes())


def _comparison_data(text):
    # Include directives and declarations in the whole-unit check. Record
    # each annotation at the corresponding token boundary so moving a loop
    # invariant without changing its text is visible in the comparison.
    code, outer, inner = [], [], []
    depth = 0
    for t in _tokens(text):
        if t.lastgroup == "comment":
            if t[0].startswith("/*@"):
                (inner if depth else outer).append((len(code), t[0]))
        else:
            code.append(t[0])
            depth += int(t[0] == "{") - int(t[0] == "}")
    specs = [
        (name, [s[0] for s in annotations])
        for name, _, annotations, *_ in _definitions(text)
    ]
    return {
        "unit": _digest(code),
        "contracts": _digest(specs),
        "outer": _digest(outer),
        "inner": _digest(inner),
    }


def _dependencies(path):
    return {
        p.name: sha(p)
        for p in sorted(path.iterdir())
        if p.suffix in {".h", ".v", ".strategies"}
    }


def annotated_index(root, primary):
    deps = _dependencies(root / PRIMARY)
    if deps != _dependencies(root / ANNOTATED):
        raise ValueError("supporting headers or logical libraries differ")
    rows = []
    evidence = {}
    for row in primary:
        task = row["task"]
        before = row["qcp"]
        path = root / ANNOTATED / Path(before["path"]).name
        after = _source(root, path, task)
        for k in (
            "function",
            "signature",
            "spec_sha256",
            "body_sha256",
            "helpers_sha256",
        ):
            if before[k] != after[k]:
                raise ValueError(f"{task} changed {k}")
        a, b = (
            _comparison_data((root / s["path"]).read_bytes().decode())
            for s in (before, after)
        )
        if a["unit"] != b["unit"] or a["contracts"] != b["contracts"]:
            raise ValueError(f"program or helper contracts changed for {task}")
        rows.append(row | {"qcp": after})
        evidence[task] = {
            "source": before["sha256"],
            "annotated": after["sha256"],
            "unit": a["unit"],
            "contracts": a["contracts"],
            "context_changed": a["outer"] != b["outer"],
            "proof_changed": a["inner"] != b["inner"],
            "outer": [a["outer"], b["outer"]],
            "inner": [a["inner"], b["inner"]],
        }
    return rows, {"dependencies": deps, "cases": evidence}


def _canonical_export(doc):
    # Frontend-local layout identifiers can shift when imports introduce
    # fresh symbols. Rename each declared identifier once, including every
    # reference to it. Unrelated numbers and field order remain unchanged.
    layout = doc["target_layout"]
    declarations = [*layout["aggregates"], *layout["aliases"]]
    for aggregate in layout["aggregates"]:
        declarations.extend(aggregate["fields"])
    ids = {r["id"]: index for index, r in enumerate(declarations)}
    if len(ids) != len(declarations):
        raise ValueError("duplicate layout id")

    def rename(t):
        if isinstance(t, list):
            return [rename(x) for x in t]
        if isinstance(t, dict):
            return {k: ids[v] if k == "id" else rename(v) for k, v in t.items()}
        return t

    return doc | {
        "target_layout": rename(layout),
        "contract": {
            k: rename(v) if k.endswith("_layout") else v
            for k, v in doc["contract"].items()
        },
    }


def _plan(folder, row, executor):
    name = row["task"]
    folder = folder / name
    plan = _read(folder / "plan.json")
    report = _read(folder / "source/report.json")
    export = folder / "source/contracts/unbound/frontend.json"
    if (
        plan["task"] != name
        or plan["source"] != row["qcp"]["sha256"]
        or report["source_sha256"] != plan["source"]
        or report["executor_sha256"] != executor
        or sha(export) != plan["export"]
    ):
        raise ValueError(f"stale plan or frontend for {name}")
    return plan, _read(export)


def _audit(args, primary, annotated, evidence):
    executor = sha(args.binary)
    if _read(args.out / "index.json") != annotated:
        raise ValueError("annotated source inventory changed")
    for left, right in zip(primary, annotated, strict=True):
        task = left["task"]
        a, x = _plan(args.primary, left, executor)
        b, y = _plan(args.out, right, executor)
        if _digest(_canonical_export(x)) != _digest(_canonical_export(y)):
            raise ValueError(f"different contract export for {task}")
        bare = [
            {k: v for k, v in t.items() if k not in ("bind", "blocked")}
            for t in a["points"]
        ]
        if _digest(bare) != _digest(examples(args.root, left)) or _digest(
            a["points"]
        ) != _digest(b["points"]):
            raise ValueError(f"different test plan for {task}")
        evidence["cases"][task].update(
            export=[a["export"], b["export"]],
            canonical_export=_digest(_canonical_export(x)),
            points=_digest(a["points"]),
            samples=len(bare),
        )
    evidence["executor_sha256"] = executor
    save(args.out / "alignment.json", evidence)
    print(
        "Compared",
        len(annotated),
        "contract exports and",
        sum(e["samples"] for e in evidence["cases"].values()),
        "input bindings",
        flush=True,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("primary", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    p.add_argument("--binary", type=Path, default=core.bundled_qcp_binary())
    p.add_argument("--runtime", type=Path, default=core.bundled_qcip_root())
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument(
        "--modes", nargs="+", choices=("inline", "modular"), default=["modular"]
    )
    p.add_argument("--resume", action="store_true")
    p.add_argument("--audit-only", action="store_true")
    a = p.parse_args()
    a.root, a.primary, a.out = a.root.resolve(), a.primary.resolve(), a.out.resolve()
    if (
        a.out.is_relative_to(a.primary)
        or a.primary.is_relative_to(a.out)
        or a.out.is_relative_to(a.root)
    ):
        p.error(
            "choose a separate output directory outside FormalEval and the primary run"
        )
    primary = build_index(a.root)
    if _read(a.primary / "index.json") != primary:
        raise ValueError("primary source inventory changed")
    rows, evidence = annotated_index(a.root, primary)
    print(
        "Changed (inside functions, top-level)",
        Counter(
            (e["proof_changed"], e["context_changed"])
            for e in evidence["cases"].values()
        ),
        flush=True,
    )
    if not a.audit_only:
        # Re-export each annotated declaration before accepting any common
        # input. The comparison must finish before either execution mode.
        run(argparse.Namespace(**(vars(a) | {"modes": []})), rows)
    _audit(a, primary, rows, evidence)
    if not a.audit_only:
        a.resume = True
        run(a, rows)


if __name__ == "__main__":
    main()
