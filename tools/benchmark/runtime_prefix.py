"""Measure audited library construction, independently of goal search.

For each repeated runtime closure that blocks all initially ready local
modules, use the first four distinct local environments in digest order.
Run one worker with empty object caches in each direction. Every probe
compiles all local sources and a fresh importer under the original manifest.
"""

import argparse
import json
import sys
from collections import OrderedDict, defaultdict
from pathlib import Path
from statistics import median
from time import monotonic
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_original_arm as arm
from spectest import coq_objects as cache
from spectest.certificates import QUALIFIED
from spectest.core import _coq_required_modules, _runtime_sibling
from tools.benchmark.definition_reuse import check, read, sha, signature
from tools.benchmark.vc_transitions import cases


def select(folder):
    groups = defaultdict(dict)
    for key, _, case in cases(folder):
        vc = case["vc"]
        local = vc["coq_dependencies"] + vc["generated_coq_dependencies"]
        deps = vc["runtime_dependencies"]
        raw = [d for d in deps if d["compiled"] is None]
        if not local or not raw:
            continue
        lib = signature(
            sorted((d["module"], d["sha256"], d["compiled_sha256"]) for d in deps)
        )
        client = signature(sorted((d["module"], d["sha256"]) for d in local))
        if client in groups[lib]:
            continue
        graph = {}
        runtime = {d["module"] for d in raw}
        for obj in local + raw:
            module = obj["module"]
            path = Path(obj.get("staged") or obj["source"])
            check(sha(path) == obj["sha256"], "changed dependency")
            imports = set(_coq_required_modules(path.read_text()))
            if module in runtime:
                imports.update(
                    _runtime_sibling(module, n, Path(vc["qcip_root"]))
                    for n in list(imports)
                )
            graph[module] = imports
        graph = {n: edges & graph.keys() for n, edges in graph.items()}
        if cache.runtime_prefix(graph, runtime):
            groups[lib][client] = (key, vc)
    return [
        (lib, client, *g[client])
        for lib, g in sorted(groups.items())
        if len(g) > 1
        for client in sorted(g)[:4]
    ]


def measure(work, enabled):
    import re

    records = []
    toggle = cache.runtime_prefix if enabled else lambda graph, runtime: False
    with (
        patch.object(cache, "_checked_objects", OrderedDict()),
        patch.object(cache, "runtime_prefix", toggle),
        cache.entry_dependency_cache(),
    ):
        for lib, client, key, data in work:
            local = data["coq_dependencies"] + data["generated_coq_dependencies"]
            names = sorted(d["module"] for d in local)
            check(all(re.fullmatch(QUALIFIED, n) for n in names), "module identifier")
            request = ("Require " + " ".join(names) + ".\n").encode()
            compiler = {}
            probe = dict(data, files={"goal": "LibraryProbe.v"})
            start = monotonic()
            arm._compile_original(
                probe, None, request, "", start + 20, compiler_evidence=compiler
            )
            ms = round(1000 * (monotonic() - start))
            check(not compiler["dependency_cache_hit"], "complete closure reused")
            records.append(
                dict(
                    key=key,
                    runtime=lib,
                    local=client,
                    compiler=compiler["sha256"],
                    request=signature(request),
                    elapsed_ms=ms,
                    prefix_hit=compiler.get("runtime_prefix_hit"),
                )
            )
    return records


def summarize(samples):
    off, on, again, control = samples
    check(off and len(samples) == 4, "missing samples")
    seen = set()
    for rows in zip(off, on, again, control, strict=True):
        a, b, c, d = rows
        check(
            all(
                all(
                    r[k] == a[k]
                    for k in ("key", "runtime", "local", "compiler", "request")
                )
                and type(r["elapsed_ms"]) is int
                and r["elapsed_ms"] >= 0
                for r in rows
            ),
            "different probe",
        )
        check(
            a["prefix_hit"] is None
            and d["prefix_hit"] is None
            and b["prefix_hit"] is c["prefix_hit"] is (a["runtime"] in seen),
            "invalid hit",
        )
        seen.add(a["runtime"])
    return {
        mode: dict(
            probes=len(first),
            prefix_hits=sum(bool(r["prefix_hit"]) for r in first),
            median_wall_ms=median(
                sum(r["elapsed_ms"] for r in group) for group in (first, second)
            ),
        )
        for mode, first, second in (("disabled", off, control), ("enabled", on, again))
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.write and not args.source:
        parser.error("--write requires --source")
    if args.source:
        work = select(args.source)
    if args.write:
        samples = [measure(work, v) for v in (False, True, True, False)]
        data = dict(
            schema="tespec-runtime-prefix/v1",
            samples=samples,
            summary=summarize(samples),
            manifest_sha256=sha(args.source / "manifest.json"),
        )
        with args.evidence.open("x") as output:
            json.dump(data, output, indent=2, sort_keys=True)
            output.write("\n")
    data = read(args.evidence)
    check(
        data["schema"] == "tespec-runtime-prefix/v1"
        and summarize(data["samples"]) == data["summary"],
        "invalid comparison",
    )
    if args.source:
        check(
            data["manifest_sha256"] == sha(args.source / "manifest.json")
            and [(lib, client, list(key)) for lib, client, key, _ in work]
            == [(r["runtime"], r["local"], r["key"]) for r in data["samples"][0]],
            "selection",
        )
    print(data["summary"])


if __name__ == "__main__":
    main()
