"""Run the reviewed CN calls with one pinned instrumenter, in fresh directories.

Source the matching opam environment before running this module. Invocation of
the generated C compiler and executable is split out of cn instrument --run
so that a type error, a linker diagnostic and a failed check stay distinct.
"""

import argparse
import csv
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
CN_COMMIT = "b4a2f009234d9c80380dbf95a9b2325e36a4705d"
CERB_COMMIT = "c8c085d4714ae17095b2e1202fa33c5545d98df1"
MODES = {1: "pre", 2: "post", 3: "loop", 4: "statement", 5: "c_access", 6: "non_spec"}


def _hash(path):
    return sha256(path.read_bytes()).hexdigest()


def _write_json(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def toolchain(receipt: Path) -> dict:
    """Validate the build receipt against the active opam prefix."""
    data = json.loads(receipt.read_bytes())
    prefix = Path(os.environ["OPAM_SWITCH_PREFIX"]).resolve()
    for package, revision in (("cn", CN_COMMIT), ("cerberus", CERB_COMMIT)):
        entry = data["sources"][package]
        if entry["commit"] != revision or entry["tracked_changes"]:
            raise ValueError(f"Unexpected {package} source tree")
    for tool in ("cn", "clang", "z3"):
        info = data["tools"][tool]
        exe = Path(info["path"]).resolve()
        if tool != "clang" and Path(shutil.which(tool) or "").resolve() != exe:
            raise ValueError(f"Activate the recorded environment for {tool}")
        if _hash(exe) != info["sha256"]:
            raise ValueError(f"Changed executable: {tool}")
    for package in ("cn", "cerberus-lib"):
        runtime = prefix / "lib" / package / "runtime"
        for name, digest in data["runtimes"][package].items():
            if _hash(runtime / name) != digest:
                raise ValueError(f"Changed runtime: {package}/{name}")
    if not data["runtimes"]["cn"].get("libcn_exec.a"):
        raise ValueError("Missing Fulminate runtime fingerprint")
    return {
        "cn_commit": CN_COMMIT,
        "cerberus_commit": CERB_COMMIT,
        "receipt_sha256": _hash(receipt),
        "runtime": str(prefix / "lib/cn/runtime"),
        "runtime_sha256": data["runtimes"]["cn"]["libcn_exec.a"],
        **{k: data["tools"][k]["path"] for k in ("cn", "clang", "z3")},
        **{k + "_sha256": data["tools"][k]["sha256"] for k in ("cn", "clang", "z3")},
    }


def harness(source: str, body: str) -> str:
    """Use the reviewed call verbatim. Only main's generated zero is untyped."""
    prefix = re.split(r"\nint main\s*\(", source, maxsplit=1)[0]
    return (
        prefix
        + "\nint main(void) /*@ ensures return == 0; @*/ { "
        + body
        + " return 0; }\n"
    )


def _mask(text):
    return re.sub(
        r"""/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""",
        lambda hit: " " * len(hit[0]),
        text,
        flags=re.DOTALL,
    )


def _body(text, function):
    code = _mask(text)
    for hit in re.finditer(r"\b" + re.escape(function) + r"\s*\([^;{}]*\)\s*\{", code):
        if code.count("{", 0, hit.start()) != code.count("}", 0, hit.start()):
            continue
        depth = 1
        for brace in re.finditer(r"[{}]", code[hit.end() :]):
            depth += 1 if brace[0] == "{" else -1
            if depth == 0:
                return text[hit.end() : hit.end() + brace.start()]
    return ""


def target_checks(unit, function):
    """Use markers inside this definition, never the generated driver's checks."""
    body = _body(unit, function)
    pre = "/* EXECUTABLE CN PRECONDITION */" in body
    post = "/* EXECUTABLE CN POSTCONDITION */" in body
    code = _mask(body)
    checks = Counter(re.findall(r"\b(PRE|POST|LOOP|STATEMENT|C_ACCESS)\b", code))
    direct_call = function == "main" or bool(
        re.search(r"\b" + re.escape(function) + r"\s*\(", _mask(_body(unit, "main")))
    )
    return {
        "instrumented": pre and post,
        "direct_call": direct_call,
        "check_modes": dict(checks),
    }


def _stage(work, name, argv, timeout):
    start = monotonic()
    path = work / (name + ".log")
    timed_out = False
    with (
        path.open("wb") as log,
        subprocess.Popen(
            argv,
            cwd=work,
            stdout=log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        ) as proc,
    ):
        try:
            rc = proc.wait(timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            rc = proc.wait()
    return {
        "stage": name,
        "argv": [str(a) for a in argv],
        "returncode": rc,
        "timed_out": timed_out,
        "seconds": round(monotonic() - start, 6),
        "log": path.name,
        "log_sha256": _hash(path),
    }


def _diagnosis(log):
    plain = re.sub(r"\x1b\[[0-9;]*m", "", log)
    first = next(
        (
            line
            for line in plain.splitlines()
            if re.search(
                r"(?:fatal )?error:|fatal error|exception|undefined symbols|failed at",
                line,
                re.IGNORECASE,
            )
        ),
        "",
    )
    return (first.strip() or plain.strip())[:600]


def _classify(report, log):
    stage = report["stages"][-1]
    name = stage["stage"]
    rc = stage["returncode"]
    if stage["timed_out"]:
        return "UNKNOWN", name + "_timeout"
    if name != "execute":
        return "UNKNOWN", name + "_failed"
    if not report["instrumented"]:
        return "UNKNOWN", "missing_target_instrumentation"
    if not report["direct_call"]:
        return "UNKNOWN", "missing_direct_target_call"
    if rc == 0:
        return "PASS", "completed"
    if rc in MODES and re.search(r"^\*+ Failed at \*+\s*$", log, re.MULTILINE):
        return "FAIL", "check_" + MODES[rc]
    return "RUNTIME_FAILURE", "signal" if rc < 0 else "abnormal_exit"


def run_one(
    work: Path, source: str, function: str, tools: dict, *, includes=(), timeout=30
):
    """Instrument and run a single complete CN source file with a test driver."""
    work = work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    out = work / "out"
    out.mkdir()
    driver = work / "case.c"
    driver.write_text(source, encoding="utf-8")
    report = {
        "function": function,
        "cn_commit": tools["cn_commit"],
        "receipt_sha256": tools["receipt_sha256"],
        "stages": [],
        "harness_sha256": _hash(driver),
        "unit_sha256": None,
        "binary_sha256": None,
        "instrumented": False,
        "direct_call": False,
        "check_modes": {},
    }
    unit = out / "case.exec.c"
    binary = out / "case.exec.out"
    for name, command in commands(tools, includes):
        entry = _stage(work, name, command, timeout)
        report["stages"].append(entry)
        if entry["timed_out"] or entry["returncode"] != 0:
            break
        if name == "instrument":
            if not unit.is_file():
                break
            report["unit_sha256"] = _hash(unit)
            report.update(target_checks(unit.read_text(encoding="utf-8"), function))
        if name == "link":
            report["binary_sha256"] = _hash(binary)
    return finalize(work, report)


def commands(tools, includes=()):
    runtime = Path(tools["runtime"])
    flags = [
        arg for directory in includes for arg in ("-I", str(Path(directory).resolve()))
    ]
    cc = tools["clang"]
    compile_flags = ["-g", "-fno-builtin", "-I", str(runtime / "include"), *flags]
    return [
        (
            "instrument",
            [
                tools["cn"],
                "instrument",
                "--allow-split-magic-comments",
                "--output-dir=out",
                "--cc=" + cc,
                *flags,
                "case.c",
            ],
        ),
        (
            "compile",
            [cc, "-c", *compile_flags, "-o", "out/case.exec.o", "out/case.exec.c"],
        ),
        (
            "link",
            [
                cc,
                "-g",
                "-o",
                "out/case.exec.out",
                "out/case.exec.o",
                *([tools["support"]] if "support" in tools else []),
                str(runtime / "libcn_exec.a"),
            ],
        ),
        ("execute", ["./out/case.exec.out"]),
    ]


def _outcome(work, report):
    entry = report["stages"][-1]
    name = entry["stage"]
    log = (work / entry["log"]).read_text(encoding="utf-8", errors="replace")
    status, reason = _classify(report, log)
    report.update(status=status, reason=reason, stage=name, diagnostic=_diagnosis(log))
    if name == "execute":
        hit = re.search(r"^function (\w+), file [^\n]+, line (\d+)", log, re.MULTILINE)
        if hit:
            report["failed_at"] = {"function": hit[1], "line": int(hit[2])}
    return report


def finalize(work, report):
    report = _outcome(work, report)
    _write_json(work / "report.json", report)
    return report


def inputs():
    """Resolve every checked catalog identity to its plan call and CN source."""
    sys.path.insert(0, str(ROOT))
    from tools.benchmark.catalog import BENCH, check_catalog, load_current_plan

    _, pairs, rows = check_catalog()
    by_pair = {p["pair_id"]: p for p in pairs}
    plans = {}
    variants = {}
    for i, row in enumerate(rows):
        group = row["group"]
        pair = by_pair[row["pair_id"]]
        if group not in plans:
            path = BENCH / "programs" / group / "evaluation-plan.json"
            plans[group] = (load_current_plan(path)[0], _hash(path))
        plan, plan_hash = plans[group]
        _, _, p, _, n = row["plan_pointer"].split("/")
        case = plan["pairings"][int(p)]["cases"][int(n)]
        if pair["cn_source"] not in variants:
            path = ROOT / pair["cn_source"]
            variant = json.loads((path.parents[1] / "manifest.json").read_bytes())
            variants[pair["cn_source"]] = (
                path.read_text(encoding="utf-8"),
                variant["files"]["cn"].get("include_dirs", []),
            )
        source, include_dirs = variants[pair["cn_source"]]
        if case["id"] != row["case_id"] or row["cn_function"] != pair["cn_function"]:
            raise ValueError(f"Plan mismatch at {row['pair_id']}/{row['case_id']}")
        meta = {
            "index": i,
            **{
                k: row[k]
                for k in (
                    "group",
                    "pair_id",
                    "case_id",
                    "cn_function",
                    "scope",
                    "plan_pointer",
                    "expected_fulminate",
                    "input_sha256",
                )
            },
            **{
                k: pair[k]
                for k in (
                    "cn_source",
                    "cn_sha256",
                    "cn_origin",
                    "cn_origin_sha256",
                    "cn_variant",
                )
            },
            "include_dirs": include_dirs,
            "plan_sha256": plan_hash,
            "body_sha256": sha256(case["cn_body"].encode()).hexdigest(),
        }
        yield meta, harness(source, case["cn_body"])


def _expand(source, includes, headers):
    def include(hit):
        for base in includes:
            path = (Path(base) / hit[1]).resolve()
            if path.is_file():
                key = str(path.relative_to(ROOT))
                headers[key] = _hash(path)
                return _expand(
                    path.read_text(encoding="utf-8"), (path.parent, *includes), headers
                )
        return hit[0]

    return re.sub(r'(?m)^[ \t]*#include\s+"([^"]+)"[ \t]*$', include, source)


def _predicates(text):
    """Schedule adjacent declarations by dependencies. Mark direct recursion."""
    from graphlib import CycleError, TopologicalSorter

    def mark(hit):
        if re.search(r"\b" + re.escape(hit[1]) + r"\s*\(", hit[2]):
            return hit[0].replace("predicate", "predicate [rec]", 1)
        return hit[0]

    text = re.sub(
        r"\bpredicate\s+\([^)]*\)\s+(\w+)([^)]*\)(?:(?!\*/|\bpredicate\b)[\s\S])*?)"
        r"(?=\*/|\bpredicate\b)",
        mark,
        text,
    )
    block = r"/\*@\s*predicate\s+(?:\[rec\]\s+)?\([^)]*\)\s+(\w+)(?:(?!\*/)[\s\S])*\*/"

    def schedule(hit):
        defs = {m[1]: m[0] for m in re.finditer(block, hit[0])}
        if len(defs) != len(re.findall(block, hit[0])):
            return hit[0]
        deps = {
            k: [
                name
                for name in defs
                if name != k and re.search(r"\b" + re.escape(name) + r"\s*\(", body)
            ]
            for k, body in defs.items()
        }
        try:
            return (
                "\n\n".join(defs[k] for k in TopologicalSorter(deps).static_order())
                + "\n"
            )
        except CycleError:
            return hit[0]

    return re.sub("(?:" + block + r"\s*){2,}", schedule, text)


def _wrap(term, width):
    if width == "u32":
        return f"mod(({term}), 4294967296)"
    if width == "i32":
        return f"(mod(({term}) + 2147483648, 4294967296) - 2147483648)"
    return term


def _lower_numbers(text, widths):
    """Lower the old corpus' 32-bit terms and widening casts to CN integers.

    Reduce a typed arithmetic operation at its width. Old i64 temporaries
    here widen 32-bit values for range checks. Native integer operations
    without a width-bearing operand retain the pinned front end's semantics.
    """
    widths = dict(widths)
    for name, ptr in re.findall(
        r"\btake\s+(\w+)\s*=\s*(?:Owned|RW)\s*\(\s*(\w+)\s*\)", text
    ):
        if "*" + ptr in widths:
            widths[name] = widths["*" + ptr]
    widths.update(
        {
            name: "u32" if unsigned else "i32"
            for name, unsigned in re.findall(
                r"\btake\s+(\w+)\s*=\s*(?:each[^;]*;[^{]*\{\s*)?"
                r"(?:Owned|RW)<(unsigned\s+)?int>",
                text,
            )
        }
    )
    atom = r"\b\w+(?:\.\w+|\[\w+\]|\([\w., \t]*\))?"
    holes = {}

    def store(value, width):
        label = f"__legacy_cn_{len(holes)}_"
        holes[label] = (value, width)
        return label

    def resolve(arg):
        arg = arg.strip()
        if arg.startswith("(") and arg.endswith(")"):
            arg = arg[1:-1].strip()
        if arg in holes:
            return holes[arg]
        literal = re.fullmatch(r"(\d+)(i32|i64|u32)", arg)
        if literal:
            return literal.groups()
        return arg, widths.get(re.split(r"[\[(]", arg)[0])

    def cast(hit):
        if re.search(r"(?:\bfunction|\[rec\])\s*$", hit.string[: hit.start()]):
            return hit[0]
        term, _ = resolve(hit[2])
        return store(_wrap(term, hit[1]), hit[1])

    def binary(hit):
        if (
            hit[1] in {"requires", "ensures", "return", "assert", "inv"}
            and hit[3][0].isdigit()
        ):
            return hit[0]
        left, lwidth = resolve(hit[1])
        right, rwidth = resolve(hit[3])
        width = lwidth or rwidth
        if lwidth and rwidth and lwidth != rwidth:
            return hit[0]
        if not width:
            return hit[0]
        return store(_wrap(f"{left} {hit[2]} {right}", width), width)

    text = re.sub(r"\((i64|i32|u32)\)\s*(" + atom + ")", cast, text)
    operand = rf"(?:\(\s*__legacy_cn_\d+_\s*\)|{atom})"
    for operator in (r"\*", r"[-+]"):
        pattern = rf"({operand})\s*({operator})\s*({operand})"
        while True:
            previous = text
            text = re.sub(pattern, binary, text)
            if text == previous:
                break
    for key, (term, _) in reversed(holes.items()):
        text = text.replace(key, term)
    text = re.sub(r"(\d+)(?:i32|u32|i64)\b", r"\1", text)
    return re.sub(r"\b(?:i32|u32)\b", "integer", text)


def compatibility(source, includes=()):
    """Apply annotation-only compatibility, exposing all edited inputs."""
    if str(Path(__file__).resolve().parent) not in sys.path:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    from replay_legacy_fulminate import c_tokens, join_clauses

    headers = {}
    expanded = _expand(source, includes, headers)
    text = re.sub(
        r"(?:/\*@\s*(?:requires|ensures)\b(?:(?!\*/)[\s\S])*?\*/\s*){2,}",
        join_clauses,
        expanded,
    )
    text = _predicates(text)
    # Reflect only constant-returning bridges with the matching literal macro.
    for name, value in re.findall(r"(?m)^#define\s+(\w+)\s+(\d+)[ \t]*$", text):
        if re.search(
            rf"/\*@\s*cn_function\s+{name};\s*@\*/\s*\{{\s*return\s+{name};\s*\}}", text
        ):
            text = re.sub(
                rf"(function\s+\(i32\)\s+{name}\s*\(\s*\))\s*@\*/",
                r"\1 { " + value + " } @*/",
                text,
            )
            text = re.sub(rf"/\*@\s*cn_function\s+{name};\s*@\*/", "", text)
    widths = {
        name: width
        for width, name in re.findall(
            r"\bfunction\s+(?:\[rec\]\s+)?\((i32|u32)\)\s+(\w+)\s*\(", text
        )
    }

    params = {}
    for unsigned, name in re.findall(r"\b(unsigned\s+)?int\s*\*\s*(\w+)", _mask(text)):
        params.setdefault("*" + name, set()).add("u32" if unsigned else "i32")
    widths.update(
        {key: next(iter(kinds)) for key, kinds in params.items() if len(kinds) == 1}
    )

    def annotation(hit):
        clause = re.sub(r"\(bool\)", "(boolean)", hit[0])
        return _lower_numbers(clause, widths)

    text = re.sub(r"/\*@[\s\S]*?\*/", annotation, text)
    if c_tokens(expanded) != c_tokens(text):
        raise ValueError("Compatibility attempted to change C tokens")
    return text, {
        "original_harness_sha256": sha256(source.encode()).hexdigest(),
        "expanded_harness_sha256": sha256(expanded.encode()).hexdigest(),
        "header_sha256": headers,
        "annotations_changed": expanded != text,
        "c_tokens_sha256": sha256(json.dumps(c_tokens(text)).encode()).hexdigest(),
    }


def _support_plan(tools, items, archive):
    includes = sorted({str(ROOT / p) for row, _ in items for p in row["include_dirs"]})
    flags = [arg for p in includes for arg in ("-I", p)]
    files = sorted((ROOT / "benchmark/programs").glob("*/compat/**/*-runtime.c"))
    objects = []
    for source in files:
        obj = source.stem + ".o"
        cmd = [
            tools["clang"],
            "-c",
            "-I",
            str(Path(tools["runtime"]) / "include"),
            *flags,
            "-o",
            obj,
            str(source),
        ]
        yield source.stem, cmd
        objects.append(obj)
    yield "archive", ["/usr/bin/ar", "rcs", str(archive), *objects]


def _support(tools, output, items):
    """Link existing fixture allocators only for unresolved references."""
    work = output / "support"
    work.mkdir()
    archive = (work / "support.a").resolve()
    stages = []
    for name, cmd in _support_plan(tools, items, archive):
        stage = _stage(work, name, cmd, 30)
        if stage["returncode"] or stage["timed_out"]:
            raise ValueError(f"Support build failed: {work / stage['log']}")
        if name != "archive":
            stage["source_sha256"] = _hash(Path(cmd[-1]))
        stages.append(stage)
    _write_json(work / "stages.json", stages)
    return {**tools, "support": str(archive), "support_sha256": _hash(archive)}


def replay(receipt, output, jobs, timeout, *, compat=False):
    tools = toolchain(receipt)
    items = list(inputs())
    output.mkdir(parents=True, exist_ok=False)
    if compat:
        tools = _support(tools, output, items)
    shutil.copyfile(receipt, output / "receipt.json")
    _write_json(output / "toolchain.json", tools)

    def run(item):
        meta, source = item
        folder = output / f"{meta['index']:04d}"
        if compat:
            source, edits = compatibility(
                source, [ROOT / d for d in meta["include_dirs"]]
            )
            meta = {
                **meta,
                "compatibility": edits,
                "support_sha256": tools["support_sha256"],
            }
        report = run_one(
            folder,
            source,
            meta["cn_function"],
            tools,
            timeout=timeout,
            includes=[ROOT / name for name in meta["include_dirs"]],
        )
        _write_json(folder / "input.json", meta)
        return {**meta, **report}

    counts = Counter()
    with (
        (output / "results.jsonl").open("w", encoding="utf-8") as stream,
        ThreadPoolExecutor(max_workers=jobs) as pool,
    ):
        for i, row in enumerate(pool.map(run, items), 1):
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            counts[row["status"]] += 1
            if i % 100 == 0:
                print(i, counts, flush=True)
    _write_json(output / "summary.json", dict(counts))
    print(len(items), counts)


def _check_stages(folder, stages, plan):
    if not stages or len(stages) > len(plan):
        raise ValueError(f"Bad stage count at {folder}")
    for index, stage in enumerate(stages):
        name, argv = plan[index]
        if (
            stage["stage"] != name
            or stage["argv"] != argv
            or stage["log"] != name + ".log"
            or _hash(folder / (name + ".log")) != stage["log_sha256"]
            or (
                (stage["returncode"] != 0 or stage["timed_out"])
                and index + 1 < len(stages)
            )
        ):
            raise ValueError(f"Inconsistent {name} evidence in {folder}")
    if len(stages) < len(plan) and not (
        stages[-1]["returncode"] or stages[-1]["timed_out"]
    ):
        raise ValueError(f"Unfinished execution at {folder}")


def audit(output: Path, *, compat=False) -> list[dict]:
    """Check the retained files against the plans, without invoking a compiler."""
    receipt = output / "receipt.json"
    build = json.loads(receipt.read_bytes())
    tools = json.loads((output / "toolchain.json").read_bytes())
    if (
        tools["receipt_sha256"] != _hash(receipt)
        or tools["runtime_sha256"] != build["runtimes"]["cn"]["libcn_exec.a"]
        or ("support" in tools) != compat
    ):
        raise ValueError("Inconsistent toolchain/profile")
    for name, rev in (("cn", CN_COMMIT), ("cerberus", CERB_COMMIT)):
        info = build["sources"][name]
        if (
            info["tracked_changes"]
            or info["commit"] != rev
            or tools[name + "_commit"] != rev
        ):
            raise ValueError(f"Unexpected revision: {name}")
    for key in ("cn", "clang", "z3"):
        if (
            build["tools"][key]["sha256"] != tools[key + "_sha256"]
            or build["tools"][key]["path"] != tools[key]
        ):
            raise ValueError(f"Inconsistent {key} identity")
    items = list(inputs())
    if compat:
        work = output / "support"
        support = json.loads((work / "stages.json").read_bytes())
        plan = list(_support_plan(tools, items, tools["support"]))
        _check_stages(work, support, plan)
        if (
            len(support) != len(plan)
            or support[-1]["returncode"]
            or support[-1]["timed_out"]
            or _hash(work / "support.a") != tools["support_sha256"]
            or [_hash(Path(cmd[-1])) for _, cmd in plan[:-1]]
            != [s["source_sha256"] for s in support[:-1]]
        ):
            raise ValueError("Changed link support")
    rows = []
    with (output / "results.jsonl").open(encoding="utf-8") as stream:
        for (meta, source), line in zip(items, stream, strict=True):
            row = json.loads(line)
            folder = output / f"{meta['index']:04d}"
            includes = [ROOT / p for p in meta["include_dirs"]]
            if compat:
                source, edits = compatibility(source, includes)
                meta.update(compatibility=edits, support_sha256=tools["support_sha256"])
            report = json.loads((folder / "report.json").read_bytes())
            if (
                meta != json.loads((folder / "input.json").read_bytes())
                or meta.keys() & report.keys()
                or row != {**meta, **report}
                or (folder / "case.c").read_bytes() != source.encode()
                or row["harness_sha256"] != sha256(source.encode()).hexdigest()
                or row["function"] != meta["cn_function"]
                or row["receipt_sha256"] != tools["receipt_sha256"]
                or row["cn_commit"] != CN_COMMIT
            ):
                raise ValueError(f"Inconsistent input or report at {folder}")
            _check_stages(folder, row["stages"], commands(tools, includes))
            stage = row["stages"][-1]["stage"]
            if stage == "instrument" and (
                row["unit_sha256"]
                or row["instrumented"]
                or row["direct_call"]
                or row["check_modes"]
            ):
                raise ValueError(f"Unverified instrumentation at {folder}")
            if stage != "execute" and row["binary_sha256"]:
                raise ValueError(f"Unverified binary at {folder}")
            if stage != "instrument":
                unit = folder / "out/case.exec.c"
                results = target_checks(
                    unit.read_text(encoding="utf-8"), row["function"]
                )
                if _hash(unit) != row["unit_sha256"] or any(
                    row[key] != value for key, value in results.items()
                ):
                    raise ValueError(f"Changed target or generated C at {folder}")
            if (
                stage == "execute"
                and _hash(folder / "out/case.exec.out") != row["binary_sha256"]
            ):
                raise ValueError(f"Changed executable at {folder}")
            recalculated = dict(report)
            recalculated.pop("failed_at", None)
            if report != _outcome(folder, recalculated):
                raise ValueError(f"Inconsistent verdict at {folder}")
            rows.append(row)
    if Counter(r["status"] for r in rows) != json.loads(
        (output / "summary.json").read_bytes()
    ):
        raise ValueError("Inconsistent replay totals")
    return rows


def _columns(row):
    stages = {s["stage"]: s for s in row["stages"]}
    failure = row.get("failed_at", {})
    diagnostic = " ".join(row["diagnostic"].split())
    if re.search(r"(?:^|\s)/(?:\w+/)+", diagnostic):
        raise ValueError("An absolute diagnostic path would leak into the export")
    return {
        **{
            key: row[key]
            for key in (
                "status",
                "stage",
                "reason",
                "instrumented",
                "direct_call",
                "harness_sha256",
                "unit_sha256",
                "binary_sha256",
            )
        },
        "check_modes": json.dumps(
            row["check_modes"], separators=(",", ":"), sort_keys=True
        ),
        "returncode": row["stages"][-1]["returncode"],
        "failed_function": failure.get("function", ""),
        "failed_line": failure.get("line", ""),
        "diagnostic": diagnostic,
        **{
            name + "_log_sha256": stages.get(name, {}).get("log_sha256", "")
            for name in ("instrument", "compile", "link", "execute")
        },
    }


def compare(root: Path, output: Path):
    """Join both audited profiles and the reviewed historical status by input."""
    raw = audit(root / "original")
    adapted = audit(root / "compat", compat=True)
    tools = json.loads((root / "original/toolchain.json").read_bytes())
    if (root / "original/receipt.json").read_bytes() != (
        root / "compat/receipt.json"
    ).read_bytes():
        raise ValueError("Toolchain receipt changed between profiles")
    with (ROOT / "benchmark/cn-qcp/cases.csv").open(encoding="utf-8", newline="") as f:
        history = list(csv.DictReader(f))
    rows = []
    for old, base, current in zip(history, raw, adapted, strict=True):
        if any(base[k] != old[k] for k in ("pair_id", "case_id", "input_sha256")):
            raise ValueError("Historical input association changed")
        edits = current["compatibility"]
        if edits["original_harness_sha256"] != base["harness_sha256"]:
            raise ValueError("Changed driver between profiles")
        identity = {
            key: base[key]
            for key in (
                "index",
                "group",
                "pair_id",
                "case_id",
                "cn_function",
                "scope",
                "cn_variant",
                "plan_pointer",
                "input_sha256",
                "plan_sha256",
                "body_sha256",
                "cn_source",
                "cn_sha256",
                "cn_origin",
                "cn_origin_sha256",
                "expected_fulminate",
            )
        }
        if any(current[k] != value for k, value in identity.items()):
            raise ValueError("Changed source or input between profiles")
        rows.append(
            {
                **identity,
                "historical_fulminate": old["actual_fulminate"],
                **{
                    k: tools[k]
                    for k in (
                        "cn_commit",
                        "cerberus_commit",
                        "receipt_sha256",
                        "runtime_sha256",
                        "clang_sha256",
                        "z3_sha256",
                    )
                },
                "instrumenter_sha256": tools["cn_sha256"],
                **{"original_" + k: v for k, v in _columns(base).items()},
                **{"compat_" + k: v for k, v in _columns(current).items()},
                "compat_annotations_changed": edits["annotations_changed"],
                "compat_expanded_harness_sha256": edits["expanded_harness_sha256"],
                "compat_c_tokens_sha256": edits["c_tokens_sha256"],
                "compat_support_sha256": current["support_sha256"],
            }
        )
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument(
        "--compare", type=Path, help="Export original and compat subdirectories to CSV"
    )
    parser.add_argument(
        "--audit", action="store_true", help="Verify an existing replay directory"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--compat", action="store_true")
    args = parser.parse_args()
    if args.compare:
        print(len(compare(args.compare, args.output)), "input pairs")
    elif args.audit:
        print(Counter(row["status"] for row in audit(args.output, compat=args.compat)))
    elif args.receipt:
        replay(args.receipt, args.output, args.jobs, args.timeout, compat=args.compat)
    else:
        parser.error("--receipt is required for execution")


if __name__ == "__main__":
    main()
