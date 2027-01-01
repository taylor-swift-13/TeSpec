"""Follow the archived closed projections through fresh, guarded executions."""

import argparse
import json
import re
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.effect_study import check, digest, read, sha
from tools.benchmark.vc_transitions import cases, context, parent_status


def proof(case, native, index, goal):
    """Bind a solved parent to its complete original VC, compiler and proof."""
    raw = native["vc_results"][index]
    parent = case["vc_results"][index]
    route = case["auto_route"]
    (receipt,) = [r for r in route["results"] if r["vc_index"] == index]
    path = Path(receipt["artifact"])
    record = read(path)
    roots = raw["proof_roots"]
    check(
        sha(path) == receipt["sha256"]
        and record["input"]["vc"] == raw
        and record["vc_index"] == index
        and record["goal_sha256"] == goal == route["original_goal_sha256"]
        and record["manifest_sha256"] == sha(Path(case["vc"]["manifest"]))
        and record["proof_program_sha256"]
        == sha256(record["proof_program"].encode()).hexdigest()
        and record["certificate"] == receipt["certificate"] == "KERNEL_CHECKED"
        and record["status"] == parent_status(case, parent, receipt) == "VALID"
        and roots
        and roots == record["proof_roots"] == parent["proof_roots"]
        and all(
            route["proof_root_vc_indices"]["proof_of_" + root] == index
            for root in roots
        ),
        path,
    )
    return {
        "index": index,
        "roots": roots,
        "vc_sha256": digest(raw),
        "program_sha256": record["proof_program_sha256"],
        "assumptions": record["assumptions"],
    }


def projected(archive):
    return {
        (*r["task"].split("/"), r["id"], r["arm"]): r
        for r in archive["calls"]
        if r["status"] == "CLOSED_PROJECTION"
    }


def collect(folder, archive):
    expected = projected(archive)
    rows = []
    for key, provenance, case in cases(folder):
        if key not in expected:
            continue
        prior = expected[key]
        inline = key[-1] == "inline"
        goal, ctx = context(provenance, case)
        native = read(Path(case["stdout"]))["spec_test"]
        entry = case["entry_match"]["attempts"][-1]["proof"]
        check(
            case["status"] == "PASS"
            and case["execution_completed"]
            and case["auto_route"]["parent_coverage"]
            and not case["auto_route"]["itp_required"]
            and case["entry_match"]["status"] == "MATCHED"
            and entry["certificate"] == "KERNEL_CHECKED"
            and entry["goal_sha256"] == prior["context_sha256"]
            and provenance["source_sha256"] == prior["compiled_source_sha256"]
            and case["generated_source_sha256"] == sha(Path(case["generated_source"])),
            key,
        )
        (query,) = [
            q
            for q in case["effect_queries"]
            if any(k.startswith("I:") for k in q["proposals"])
        ]
        stalled = read(Path(query["request"]).with_suffix(".json"))["errormessage"]
        cmd = case["command"]
        wire = cmd[cmd.index("--effect-values") + 1].split(";")
        columns = [s.split("=", 1) for s in wire if s.startswith(("I:", "O:"))]
        check(
            stalled["fault_code"] == "unresolved_call_permission"
            and len(columns) == len(dict(columns))
            and dict(columns) == query["proposals"],
            key,
        )
        hints = {k: json.loads(v) for k, v in columns}
        records = native["vc_results"]
        (i,) = [i for i, r in enumerate(records) if r.get("binding_guard")]
        (k,) = [i for i, r in enumerate(records) if r["kind"] == "return"]
        checks = {
            "require": proof(case, native, i, goal),
            "return": proof(case, native, k, goal),
        }
        check("SEP[" in records[i]["goal"] and "SEP[" in records[i]["path"], key)
        calls = case["instance"].get("external_calls", [])
        if inline:
            (effect,) = [c for c in calls if c.get("guard_vc") == i]
            j = effect["post_guard_vc"]
            check(
                effect["validation"] == "require+post"
                and records[j]["path"].split() == ["PROP[]", "LOCAL[]", "SEP[]"]
                and case["instance"]["complete"],
                key,
            )
            checks["ensure"] = proof(case, native, j, goal)
        else:
            check(not calls and case["instance"]["entry_only"], key)
        rows.append(
            {
                "key": key,
                "entry_goal": entry["goal_sha256"],
                "goal": goal,
                "context": ctx,
                "raw": sha(Path(case["stdout"])),
                "vc_count": len(records),
                "hints": hints,
                "checks": checks,
            }
        )
    return {"binary": read(folder / "run.json")["binary_sha256"], "arms": rows}


def verify_controls(data, controls):
    from tools.benchmark.column_controls import negate

    rows = {arm["goal"]: arm for arm in data["arms"] if arm["key"][-1] == "inline"}
    check(
        controls["schema"] == "tespec-column-controls/v1"
        and controls["script_sha256"]
        == sha(Path(__file__).with_name("column_controls.py"))
        and controls["binary_sha256"] == data["binary"]
        and len(rows) == len(controls["controls"]),
        "column controls",
    )
    for c in controls["controls"]:
        row = rows.pop(c["original_goal_sha256"])
        pre, post, ret = (row["checks"][k] for k in ("require", "ensure", "return"))
        mutation = c["mutation"]
        check(
            c["input"] == row["key"][2]
            and c["entry_goal_sha256"] == row["entry_goal"]
            and c["original_executor_sha256"] == row["raw"]
            and mutation["column"].startswith("O:")
            and mutation["before"]
            and mutation["before"] == row["hints"][mutation["column"]]
            and mutation["after"] == mutation["before"][:-1]
            and c["original_guard_sha256"]
            == post["vc_sha256"]
            != c["changed_guard_sha256"]
            and c["binding_guard_sha256"] == pre["vc_sha256"]
            and c["guard_vc"] == pre["index"]
            and c["post_guard_vc"] == post["index"]
            and c["binding_roots"] == pre["roots"]
            and c["negated_roots"] == post["roots"]
            and c["blocked_vcs"] == [post["index"]]
            and c["valid_vcs"] + 1 == row["vc_count"]
            and c["post_guard_pending"]
            and c["pre_guard_status"] == "VALID"
            and c["original_status"] == "PASS"
            and not c["complete"]
            and c["overall"] == c["changed_guard_status"] == "UNKNOWN"
            and c["return_vcs"]
            == [{"index": ret["index"], "roots": ret["roots"], "status": "VALID"}]
            and c["certificate"] == "KERNEL_CHECKED"
            and c["proof_sha256"] == sha256(negate(post["roots"]).encode()).hexdigest(),
            row["key"],
        )
    check(not rows, "missing negative replay")
    return len(controls["controls"])


def verify(data, archive, calls, binary, *, first_run=None):
    """Check the original gain on the frozen cohort and its retention on replay."""
    expected = projected(archive)
    check(
        data["binary"] == binary and len(data["arms"]) == len(expected),
        "transfer population",
    )
    inputs = {}
    for row in data["arms"]:
        key = tuple(row["key"])
        prior = expected.pop(key)
        call = calls[key[:3]]
        first = call if first_run is None else first_run[key[:3]]
        inline = key[-1] == "inline"
        hints = row["hints"]
        fixed = {k[2:]: v for k, v in hints.items() if k.startswith("I:")}
        outputs = {k[2:]: v for k, v in hints.items() if k.startswith("O:")}
        candidate = prior["candidate"]
        check(
            first["before_paired"] == "UNKNOWN"
            and first["after_paired"] == call["after_paired"] == "PASS"
            and (first_run is None or call["before_paired"] == first["after_paired"])
            and all(
                call[k] == first[k] == prior[k]
                for k in ("source_sha256", "main_sha256", "entry_sha256")
            )
            and row["entry_goal"] == prior["context_sha256"]
            and len(hints) == len(fixed) + len(outputs)
            and fixed == inputs.setdefault(key[:3], fixed)
            and all(fixed[k] == v for k, v in candidate["with"].items())
            and outputs == (candidate["exists"] if inline else {}),
            key,
        )
        checks = row["checks"]
        check(
            set(checks)
            == ({"require", "ensure", "return"} if inline else {"require", "return"})
            and len({v["index"] for v in checks.values()}) == len(checks)
            and len(checks) <= call["after_" + key[-1] + "_kernel_vcs"],
            key,
        )
        for kind, r in checks.items():
            family = "return" if kind == "return" else "partial_solve"
            check(
                r["roots"]
                and all("_" + family + "_wit_" in n for n in r["roots"])
                and all(
                    re.fullmatch("[a-f0-9]{64}", s)
                    for s in (
                        r["program_sha256"],
                        r["vc_sha256"],
                        row["goal"],
                        row["context"],
                    )
                ),
                key,
            )
    check(not expected, "missing projection")
    return {
        "calls": len(inputs),
        "kernel_checks": sum(len(r["checks"]) for r in data["arms"]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    evidence = collect(args.folder, read(args.archive))
    args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
