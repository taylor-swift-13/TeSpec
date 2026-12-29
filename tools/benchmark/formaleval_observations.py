"""Test necessary *pure conjuncts* of a declaration against problem examples.

Intersect positive, top-level applications across every alternative. Freeze
only external arguments and logical bindings (and a literal integer result).
Search tactics propose a sign. Keep a sign only after compiling the actual
proposition with that sign and checking that its proof has no assumptions.
This does not decide the other conjuncts, the heap, or other logical bindings.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import core
from spectest.contract_ground_facts import atoms, prove, visible_terms
from tools.benchmark.formaleval_qcp import proposed
from tools.benchmark.formaleval_residual import evaluate
from tools.benchmark.formaleval_sources import DEFAULT_ROOT, build_index
from tools.qcp_regression import sha


def run(qcp, out, root, runtime, jobs, closure=False):
    out.mkdir(parents=True)
    flags = core._runtime_load_paths(runtime.resolve() / "SeparationLogic")
    inventory = json.loads((qcp / "index.json").read_bytes())
    if inventory != build_index(root):
        raise ValueError("source index changed")
    lib = root / "input/humaneval"
    # Compile the exact supporting module from this corpus revision. It
    # need not coincide with the runtime's instance of the same module.
    extra = out / "stdlib"
    extra.mkdir()
    flags = (*flags, "-R", str(extra.resolve()), "SimpleC.StdLib")
    string_lib = root / "QualifiedCProgramming/Rocq/stdlib/string_lib.v"
    shutil.copyfile(string_lib, extra / string_lib.name)
    subprocess.run(
        ["coqc", "-q", *flags, string_lib.name], cwd=extra, timeout=100, check=True
    )

    def compile(path):
        p = subprocess.run(
            ["coqc", "-q", *flags, path.name],
            text=True,
            cwd=out,
            timeout=65,
            check=False,
            capture_output=True,
        )
        path.with_suffix(".log").write_text(p.stdout + p.stderr)
        if p.returncode:
            raise ValueError(path.name)
        return p.stdout

    library = ROOT / "paper/theory/GroundIntervals.v"
    shutil.copyfile(library, out / library.name)
    compile(out / library.name)

    # Local direct imports may have local dependencies of their own.
    def local_deps(src):
        for m in re.findall(
            r"Require\s+(?:Export|Import)\s+([\w\s]+)\.", src.read_text()
        ):
            for n in m.split():
                p = lib / (n + ".v")
                if p.is_file() and not (out / p.name).exists():
                    shutil.copyfile(p, out / p.name)
                    local_deps(p)
                    compile(out / p.name)

    def plan(r):
        k = r["task"]
        p = lib / (k + ".v")
        if not p.exists():
            return k, [], None
        src = (root / r["qcp"]["path"]).read_bytes().decode()[: r["qcp"]["spec_end"]]
        if not re.search(rf"/\*@\s*Import Coq Require Import [\s\w]*\b{k}\b", src):
            return k, [], None
        d = qcp / k
        c = json.loads((d / "source/contracts/unbound/frontend.json").read_bytes())[
            "contract"
        ]
        points = proposed(root, r, c)
        names = core._source_coq_imports(src) if closure else [k]
        sources = {m: (lib / (m + ".v")).read_bytes() for m in names}
        defs, constants = visible_terms(sources)
        items = [a for e in points for a in atoms(c, e, defs, constants)]
        if items:
            for m in names:
                file = lib / (m + ".v")
                local_deps(file)
                if not (out / file.name).exists():
                    shutil.copyfile(file, out / file.name)
                if m != k and not (out / file.with_suffix(".vo").name).exists():
                    compile(out / file.name)
        return k, items, (names, {m: sha(lib / (m + ".v")) for m in names})

    plans = [plan(row) for row in inventory]
    print(
        "attempts",
        sum(len(items) for k, items, _ in plans),
        "factor hints",
        [(k, len(a["hints"])) for k, items, _ in plans for a in items if a["hints"]],
        flush=True,
    )

    def solve(arg):
        k, items, identity = arg
        if not items:
            return []
        names, hashes = identity
        scope = " ".join(names)
        signs = {}
        file = out / ("Observe_" + k + ".v")
        try:
            compile(out / (k + ".v"))
            signs = prove(scope, items, out, k, compile, closure=closure)
        except (ValueError, subprocess.TimeoutExpired) as e:
            print(k, str(e)[:90], flush=True)
        return [
            {
                "task": k,
                "source_sha256": hashes[k],
                **({"scope": hashes, "rule": signs.get(i, "OPEN")} if closure else {}),
                "id": a["id"],
                "side": a["side"],
                "fact": a["fact"],
                "claim": a["prop"],
                "status": "YES"
                if signs.get(i) in ("RANGE", "COVER")
                else signs.get(i, "OPEN"),
                "interval": signs.get(i) == "RANGE",
                "theorem": f"observed_{i}" if i in signs else "",
                "proof_sha256": sha(file) if i in signs else "",
            }
            for i, a in enumerate(items)
        ]

    with ThreadPoolExecutor(jobs) as pool:
        results = []
        for rows in pool.map(solve, plans):
            results += rows
            for r in rows:
                if r["status"] == "NO":
                    print(r["task"], r["id"], r["side"], r["fact"], flush=True)
    modules = sorted({r["task"] for r in results if r["theorem"]})
    if modules:
        subprocess.run(
            ["coqchk", "-silent", *flags, *("Observe_" + k for k in modules)],
            cwd=out,
            check=True,
        )
    (out / "atoms.jsonl").write_text("".join(json.dumps(r) + "\n" for r in results))
    print(Counter((r["side"], r["status"]) for r in results))
    evaluate(root, qcp, out, inventory, results)
    ablate(root, qcp, out, inventory, results, closure)


def ablate(root, qcp, out, inventory, results, closure):
    # Hold the proof pool fixed. In the extended experiment remove only
    # finite covers, retaining direct imports and simple interval proofs.
    def omitted(r):
        return r["rule"] == "COVER" if closure else r["interval"]

    subset = [
        r
        if not omitted(r)
        else r | {"status": "OPEN", "theorem": "", "proof_sha256": ""}
        for r in results
    ]
    evaluate(root, qcp, out / ("imports" if closure else "plain"), inventory, subset)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("qcp", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--runtime", type=Path, default=core.bundled_qcip_root())
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument(
        "--closure",
        action="store_true",
        help="propose predicates from all direct imports and enumerate finite supports",
    )
    run(**vars(p.parse_args()))
