"""Materialize one ordinary C main per FormalEval example.

main.c declares the exact target prototype for intercepting the call. program.c
appends the same main to the unedited target for a linked run when its external
dependencies are available. Generating these files does not run either program.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from textwrap import indent

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.benchmark.formaleval_bind import call_body, project
from tools.benchmark.formaleval_inputs import examples
from tools.benchmark.formaleval_qcp import proposed, qcp_job, save
from tools.benchmark.formaleval_sources import DEFAULT_ROOT, _tokens, build_index
from tools.qcp_regression import sha


def declarations(source, target):
    """Preserve file-scope typedefs used by the target's C signature."""
    depth = 0
    start = None
    typedefs = []
    for t in _tokens(source[: target["start"]]):
        if t.lastgroup in {"comment", "directive"}:
            continue
        token = t[0]
        if not depth and token == "typedef":
            start = t.start()
        depth += int(token == "{") - int(token == "}")
        if not depth and token == ";" and start is not None:
            typedefs.append(source[start : t.end()])
            start = None
    return "\n".join([*typedefs, target["signature"] + ";", ""])


def driver(row, point):
    body = call_body(project(row, point), row["qcp"]["function"])
    return "int main(void) {\n" + indent(body, "    ") + "\n    return 0;\n}\n"


def inputs(root, row, plans):
    if plans is None:
        return examples(root, row)
    folder = plans / row["task"]
    previous = json.loads((folder / "plan.json").read_bytes())
    export = folder / "source/contracts/unbound/frontend.json"
    if previous["source"] != row["qcp"]["sha256"] or sha(export) != previous["export"]:
        raise ValueError(f"stale QCP export for {row['task']}")
    points = proposed(root, row, json.loads(export.read_bytes())["contract"])
    if points != previous["points"]:
        raise ValueError(f"changed input plan for {row['task']}")
    return points


def prepare(root, out, binary, runtime, plans=None):
    rows = build_index(root)
    if plans is not None and rows != json.loads((plans / "index.json").read_bytes()):
        raise ValueError("FormalEval source inventory changed")
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for row in rows:
        task = row["task"]
        base = qcp_job(root, row, binary, runtime)
        base["qcp"].update(
            loop_unroll_limit=64, call_depth_limit=64, timeout_seconds=30
        )
        source = Path(base["source"]).read_bytes().decode()
        # A relative include two levels up in program.c refers to the corpus
        # header directory. Recreate just those links without rewriting C.
        for header in re.findall(
            r'^\s*#\s*include\s*"\.\./\.\./([\w.-]+\.h)"', source, re.MULTILINE
        ):
            original = Path(base["source"]).with_name(header).resolve(strict=True)
            link = out / header
            if not link.exists():
                link.symlink_to(original)
            elif not link.samefile(original):
                raise ValueError(f"conflicting include {header}")
        header = declarations(source, row["qcp"])
        points = inputs(root, row, plans)
        if not points:
            raise ValueError(f"no examples for {task}")
        for point in points:
            name = point["id"]
            folder = out / task / name
            folder.mkdir(parents=True)
            main = folder / "main.c"
            program = folder / "program.c"
            job = folder / "job.json"
            call = driver(row, point)
            main.write_text(header + "\n" + call)
            program.write_text(source + "\n\n" + call)
            binding = point.get("bind", {})
            hints = {k: binding[k] for k in ("values", "types") if binding.get(k)}
            save(job, dict(base, id=name, main=str(main), **hints))
            manifest.append(
                {
                    "task": task,
                    "id": name,
                    "main": str(main),
                    "program": str(program),
                    "job": str(job),
                    "basis": point["basis"],
                    "line": point["line"],
                    "source_sha256": row["qcp"]["sha256"],
                    "main_sha256": sha(main),
                }
            )
    save(out / "index.json", manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument(
        "--plans", type=Path, help="prior formaleval_qcp run for With hints"
    )
    args = parser.parse_args()
    cases = prepare(
        args.root.resolve(),
        args.out.resolve(),
        args.binary.resolve(),
        args.runtime.resolve(),
        args.plans,
    )
    print(len({c["task"] for c in cases}), "tasks,", len(cases), "C mains")


if __name__ == "__main__":
    main()
