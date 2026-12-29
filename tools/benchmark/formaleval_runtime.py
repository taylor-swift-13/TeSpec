"""Audit the four measured Fulminate conditions and export one row per pair.

Conditions overlap. A retry contributes a row only if the corresponding
native compilation failed. The injected assertion must fail inside the
target, at the exact generated assertion, for a positive control detection.
"""

import argparse
import json
import os
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.formaleval_bind import call_body, project
from tools.benchmark.formaleval_cn import negative
from tools.benchmark.formaleval_ghost import add_ghosts, infer
from tools.benchmark.formaleval_inputs import examples
from tools.benchmark.formaleval_repair import UNIT, audit, checked
from tools.benchmark.formaleval_sources import DEFAULT_ROOT, build_index
from tools.benchmark.fulminate_replay import _body, _hash, _outcome, harness, toolchain

ARMS = {
    "cn": "cn",
    "repaired": "repaired",
    "ghost_native": "ghost/native",
    "ghost_repaired": "ghost/repaired",
}
CONTRADICTION = "cn_assert(convert_to_cn_bool(false), POST);"


def identity(base, receipt):
    if receipt is None:
        receipt = base / "receipt.json"
        if not receipt.is_file():
            receipt = Path(os.environ["CN_LAB"]) / "receipt.json"
    tools = toolchain(receipt)
    meta = {k: v for k, v in tools.items() if k.endswith(("_commit", "_sha256"))}
    data = json.loads(receipt.read_bytes())
    for name in ("cn", "clang", "z3"):
        meta[name + "_version"] = data["tools"][name]["version"].splitlines()[0]
    return tools, meta


def evidence(path, report, expected, function, control):
    if (path / "case.c").read_bytes() != expected.encode() or report[
        "function"
    ] != function:
        raise ValueError(f"different call or target at {path}")
    # Re-extract failure coordinates from the hashed log. In particular an
    # ordinary postcondition failure does not witness the added contradiction.
    replay = dict(report)
    replay.pop("failed_at", None)
    if _outcome(path, replay) != report:
        raise ValueError(f"unreproducible diagnosis at {path}")
    failure = report.get("failed_at", {})
    target = report["reason"] == "check_post" and failure.get("function") == function
    line = failure.get("line")
    site = None
    if target:
        unit = (path / UNIT).read_text()
        lines = unit.splitlines()
        if not 1 <= line <= len(lines):
            raise ValueError(f"invalid failure coordinates at {path}")
        site = lines[line - 1].strip()
    result = {
        k: report[k]
        for k in (
            "status",
            "reason",
            "stage",
            "harness_sha256",
            "unit_sha256",
            "binary_sha256",
        )
    }
    if control:
        result["target"] = target
        result["false"] = (
            target
            and site == CONTRADICTION
            and _body(unit, function).count(CONTRADICTION) == 1
        )
    result.update(
        failed_line=line,
        leak_check=site == "cn_postcondition_leak_check();",
        report_sha256=_hash(path / "report.json"),
        edits_sha256=report.get("repair", {}).get("edits_sha256"),
        edits=report.get("repair", {}).get("counts", {}),
    )
    return result


def _condition(base, key, tools, source, body, desc, native, retry):
    rows = {native: {}}
    for role, text in (("original", source), ("negative", negative(source, desc))):
        call = harness(text, body)
        parent = base / ARMS[native] / key / role
        raw = checked(parent, tools)
        if "repair" in raw or any(stage.get("reused") for stage in raw["stages"]):
            raise ValueError(f"unexpected native edit at {parent}")
        rows[native][role] = (parent, raw, call)
        if raw["reason"] == "compile_failed":
            child = base / ARMS[retry] / key / role
            result = audit(parent, child, tools, raw)
            rows.setdefault(retry, {})[role] = (child, result, call)
    for arm, entries in rows.items():
        if entries.keys() != {"original", "negative"}:
            raise ValueError(f"asymmetric compilation failure at {key}")
        a = evidence(*entries["original"], desc["function"], False)
        b = evidence(*entries["negative"], desc["function"], True)
        yield {"variant": arm, **a, **{"negative_" + k: v for k, v in b.items()}}


def collect(base, root=DEFAULT_ROOT, *, receipt=None):
    base, root = Path(base).resolve(), Path(root).resolve()
    tools, meta = identity(base, receipt)
    result = []
    projections = []
    for row in build_index(root):
        d = row["cn"]
        if not d:
            continue
        path = root / d["path"]
        src = path.read_bytes()
        if sha256(src).hexdigest() != d["sha256"]:
            raise ValueError(f"source drift: {path}")
        src = src.decode()
        for point in examples(root, row):
            key = Path(row["task"]) / point["id"]
            plan = project(row, point)
            call = call_body(plan, d["function"])
            spec = src[d["spec_start"] : d["spec_end"]]
            proposal = infer(spec, d["signature"], plan)
            projections.append({"task": row["task"], "id": point["id"], **proposal})
            methods = [(call, "cn", "repaired")]
            if "ghosts" in proposal:
                methods.append(
                    (
                        add_ghosts(call, proposal["ghosts"]),
                        "ghost_native",
                        "ghost_repaired",
                    )
                )
            for body, native, retry in methods:
                for record in _condition(base, key, tools, src, body, d, native, retry):
                    args = json.dumps(
                        point["args"], sort_keys=True, separators=(",", ":")
                    )
                    result.append(
                        {
                            "task": row["task"],
                            "id": point["id"],
                            "function": d["function"],
                            "source_sha256": d["sha256"],
                            "input_sha256": sha256(args.encode()).hexdigest(),
                            "projection": proposal["reason"],
                            "ghosts": proposal.get("ghosts", {})
                            if native == "ghost_native"
                            else {},
                            **record,
                            **meta,
                        }
                    )
    saved = (base / "ghost/bindings.jsonl").read_text().splitlines()
    if projections != [json.loads(s) for s in saved]:
        raise ValueError("ghost inference differs from recorded bindings")
    for arm, folder in ARMS.items():
        expected = [
            Path(r["task"]) / r["id"] / k
            for r in result
            if r["variant"] == arm
            for k in ("original", "negative")
        ]
        observed = [
            f.parent.relative_to(base / folder)
            for f in (base / folder).glob("*/*/*/report.json")
        ]
        if sorted(observed) != sorted(expected):
            raise ValueError(f"incomplete or extra reports in {arm}")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    p.add_argument("--receipt", type=Path)
    args = p.parse_args()
    rows = collect(args.base, args.root, receipt=args.receipt)
    with args.output.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n")
    print("pairs", Counter(r["variant"] for r in rows))
    print(
        "completed and detected",
        Counter(
            r["variant"] for r in rows if r["status"] == "PASS" and r["negative_false"]
        ),
    )


if __name__ == "__main__":
    main()
