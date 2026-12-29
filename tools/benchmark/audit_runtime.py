"""Check archived CN pairs and report coverage by condition and input.

Only the three local archive files and the Python standard library are used.
The full run-log replay is performed separately by formaleval_runtime.py.
"""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[2] / "benchmark/formaleval/runtime"
ORDER = ("cn", "repaired", "ghost_native", "ghost_repaired")
RETRY = {"repaired": "cn", "ghost_repaired": "ghost_native"}
PROJECTIONS = {
    "unique_projection",
    "inconsistent_projection",
    "nonunique_projection",
    "non_integer_ghost",
    "no_ghost",
    "unsupported_declaration",
    "solver_unknown",
    "ambiguous_arguments",
    "unsupported_literal",
    "shadowed_binder",
}
EDIT_KINDS = {"ghost_tag", "ghost_actual", "for_address", "for_initializer"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def _metadata(build):
    result = {
        "receipt_sha256": build["receipt_sha256"],
        "runtime_sha256": build["runtimes"]["cn"]["libcn_exec.a"],
    }
    for tool in ("cn", "clang", "z3"):
        result[tool + "_version"] = build["tools"][tool]["version"]
        result[tool + "_sha256"] = build["tools"][tool]["sha256"]
    for component in ("cn", "cerberus"):
        src = build["sources"][component]
        if src["tracked_changes"] or not re.fullmatch("[0-9a-f]{40}", src["commit"]):
            raise ValueError("missing clean source identity")
        result[component + "_commit"] = src["commit"]
    if not all(_sha(v) for k, v in result.items() if k.endswith("sha256")):
        raise ValueError("invalid tool hash")
    return result


def _side(row, prefix):
    """Stage and failure location are independent of the opposite trial."""

    def field(k):
        return row[prefix + k]

    status, reason, stage = field("status"), field("reason"), field("stage")
    if stage not in ("instrument", "compile", "link", "execute"):
        raise ValueError("unknown stage")
    if reason == "completed":
        expected = "PASS"
    elif reason.startswith("check_"):
        expected = "FAIL"
    elif reason in ("signal", "abnormal_exit"):
        expected = "RUNTIME_FAILURE"
    elif reason == stage + "_timeout" or (
        stage != "execute" and reason == stage + "_failed"
    ):
        expected = "UNKNOWN"
    else:
        raise ValueError("invalid stage or diagnosis")
    if status != expected or (status != "UNKNOWN" and stage != "execute"):
        raise ValueError("invalid verdict")
    if not all(_sha(field(k)) for k in ("harness_sha256", "report_sha256")):
        raise ValueError("missing trial hashes")
    for k, needed in (
        ("unit_sha256", stage != "instrument"),
        ("binary_sha256", stage == "execute"),
        ("edits_sha256", row["variant"] in RETRY),
    ):
        if not (_sha(field(k)) if needed else field(k) is None):
            raise ValueError(f"invalid {k}")
    edits = field("edits")
    if (
        not isinstance(edits, dict)
        or edits.keys() - EDIT_KINDS
        or any(type(n) is not int or n <= 0 for n in edits.values())
        or (edits and row["variant"] not in RETRY)
    ):
        raise ValueError("unaccounted code edits")
    line = field("failed_line")
    if line is not None and (stage != "execute" or type(line) is not int or line < 1):
        raise ValueError("invalid failure location")
    leak = field("leak_check")
    if type(leak) is not bool or (leak and (reason != "check_post" or not line)):
        raise ValueError("invalid leak diagnosis")
    if prefix:
        target, hit = field("target"), field("false")
        if (
            type(target) is not bool
            or type(hit) is not bool
            or (target and (reason != "check_post" or not line))
            or (hit and (not target or leak))
        ):
            raise ValueError("invalid control location")


def _family(arms):
    raw = arms["cn"]
    want = {"cn"}
    if raw["projection"] == "unique_projection":
        want.add("ghost_native")
    for retry, native in RETRY.items():
        if native in want and arms[native]["reason"] == "compile_failed":
            want.add(retry)
    if set(arms) != want:
        raise ValueError("missing or extra treatment")
    for arm, r in arms.items():
        if any(
            r[k] != raw[k]
            for k in ("source_sha256", "input_sha256", "function", "projection")
        ):
            raise ValueError("mismatched base input")
        ghosts = r["ghosts"]
        if (
            not isinstance(ghosts, dict)
            or bool(ghosts) != arm.startswith("ghost_")
            or any(
                not k.isidentifier() or type(v) is not int or not 0 <= v < 2**31
                for k, v in ghosts.items()
            )
        ):
            raise ValueError("invalid ghost call")
        if r["harness_sha256"] == r["negative_harness_sha256"]:
            raise ValueError("identical control and original drivers")
        if arm == "ghost_native" and any(
            r[p + "harness_sha256"] == raw[p + "harness_sha256"]
            for p in ("", "negative_")
        ):
            raise ValueError("ghost argument missing from harness")
        if arm in RETRY:
            prior = arms[RETRY[arm]]
            if prior["ghosts"] != ghosts:
                raise ValueError("changed ghost tuple")
            for p in ("", "negative_"):
                if (
                    prior[p + "reason"] != "compile_failed"
                    or prior[p + "harness_sha256"] != r[p + "harness_sha256"]
                    or (prior[p + "unit_sha256"] != r[p + "unit_sha256"])
                    != bool(r[p + "edits"])
                ):
                    raise ValueError(
                        "retry does not correspond to a failed compilation"
                    )


def category(r):
    if r["status"] == "PASS":
        return "detected" if r["negative_false"] else "control_missed"
    if r["leak_check"]:
        return "ownership_leak_check"
    return r["reason"]


def _stats(rows):
    by_task = defaultdict(set)
    for r in rows:
        by_task[r["task"]].add(category(r))
    return {
        "inputs": len(rows),
        "tasks": len(by_task),
        "input_outcomes": dict(Counter(map(category, rows))),
        "task_occurrences": dict(Counter(v for s in by_task.values() for v in s)),
        "all_inputs_detected_tasks": sum(s == {"detected"} for s in by_task.values()),
        "negative_outcomes": dict(Counter(r["negative_reason"] for r in rows)),
        "negative_false": sum(r["negative_false"] for r in rows),
    }


def summarize(rows, build):
    meta = _metadata(build)
    families = defaultdict(dict)
    reports = set()
    for row in rows:
        key = (row["task"], row["id"])
        arm = row["variant"]
        if arm not in ORDER or arm in families[key]:
            raise ValueError(f"unexpected or repeated arm: {key} {arm}")
        if (
            any(row[k] != v for k, v in meta.items())
            or row["projection"] not in PROJECTIONS
        ):
            raise ValueError(f"inconsistent toolchain or projection: {key}")
        if not _sha(row["source_sha256"]) or not _sha(row["input_sha256"]):
            raise ValueError("invalid source or input digest")
        for prefix in ("", "negative_"):
            _side(row, prefix)
            stamp = row[prefix + "report_sha256"]
            if stamp in reports:
                raise ValueError("duplicate report")
            reports.add(stamp)
        families[key][arm] = row
    if not families:
        raise ValueError("missing CN trials")
    for arms in families.values():
        _family(arms)

    # Stage selection is fixed by eligibility, never by the observed verdict.
    def pipeline(precedence):
        return _stats(
            [
                next(arms[a] for a in precedence if a in arms)
                for arms in families.values()
            ]
        )

    return {
        "pairs": len(rows),
        "reports": len(reports),
        "raw_rows": {a: _stats([r for r in rows if r["variant"] == a]) for a in ORDER},
        "pipelines": {
            "native": pipeline(("cn",)),
            "codegen": pipeline(("repaired", "cn")),
            "native_with_ghosts": pipeline(("ghost_native", "cn")),
            "codegen_with_ghosts": pipeline(ORDER[::-1]),
        },
        "projections": dict(
            Counter(arms["cn"]["projection"] for arms in families.values())
        ),
    }


def audit(folder=DEFAULT):
    folder = Path(folder)
    index = json.loads((folder / "manifest.json").read_bytes())
    for name in ("runtime.jsonl", "toolchain.json"):
        if digest(folder / name) != index["sha256"][name]:
            raise ValueError(f"changed archive: {name}")
    build = json.loads((folder / "toolchain.json").read_bytes())
    rows = [json.loads(s) for s in (folder / "runtime.jsonl").read_text().splitlines()]
    summary = summarize(rows, build)
    if summary != index["summary"]:
        raise ValueError("archived statistics differ")
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path, default=DEFAULT)
    args = p.parse_args()
    print(json.dumps(audit(args.folder), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
