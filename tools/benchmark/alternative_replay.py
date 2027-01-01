"""Replay an archived mixed batch in ABBA order, changing only one tactic choice.

Pass an arm report, input id, index of a checked sibling VC and a new directory.
The compiler checks the original goal and dependencies on every trial. No job
is executed and no result is written back to the archive.
"""

import argparse
import json
import re
import resource
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from time import monotonic
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest import auto_original_arm as arm
from spectest import goal_module
from spectest.auto_decide import _batch_roots, _verified_assumptions
from spectest.auto_vc import path_record
from spectest.run_certificates import _decision_binding
from tools.benchmark.effect_study import check, digest, read, sha

ORDER = "ABBA"
SECONDS = 20
OLD = "change q; first [solve [exit_closed] | solve [left; exit_finite 48%nat]]"
NEW = OLD.replace("first [", "first [solve [right; exit_closed] | ")


def prepare(report, uid, sibling):
    [case] = [c for c in read(report)["results"] if c["id"] == uid]
    origin = _decision_binding(case)
    check(origin is not None, "invalid native inventory or proof receipt")
    _, owners = origin
    vcs = case["vc_results"]
    native = read(Path(case["stdout"]))["spec_test"]["vc_results"]

    def receipt(i):
        item = vcs[i]["auto_decision"]
        path = Path(item["artifact"])
        data = read(path)
        check(
            sha(path) == item["sha256"]
            and data["vc_index"] == item["vc_index"] == i
            and data["status"] == item["status"] == vcs[i]["status"]
            and data["input"] == path_record(case["target_layout"], native[i]),
            "unbound decision",
        )
        return data

    check(0 <= sibling < len(vcs), "invalid sibling index")
    proof = receipt(sibling)
    check(
        proof["certificate"] == "KERNEL_CHECKED"
        and proof["status"] == "VALID"
        and not proof["assumptions"]
        and proof.get("batch_roots"),
        "expected a checked sibling with no assumptions",
    )
    roots = proof["batch_roots"]
    path = Path(case["vc"]["manifest"])
    manifest = read(path)
    check(
        dict(manifest, manifest=str(path)) == case["vc"]
        and sha(path) == proof["manifest_sha256"],
        "manifest changed",
    )
    raw = Path(manifest["files"]["goal"]).read_bytes()
    check(sha256(raw).hexdigest() == proof["goal_sha256"], "goal changed")
    script = proof["proof_program"]
    check(
        sha256(script.encode()).hexdigest() == proof["proof_program_sha256"],
        "proof changed",
    )
    check(
        script.count(OLD) == 1 and NEW not in script, "expected exactly one tactic site"
    )
    module = None
    if declarations := proof["compiler"].get("declarations"):
        module = goal_module.eligible(raw, declarations["module"], roots)
        check(module is not None, "cannot reproduce the declaration context")
    prefix = module.name + "." if module else ""
    targets = re.findall(
        r"tryif constr_eq t (\S+) then idtac \"TESPEC_BATCH (\d+) CHECKED\"", script
    )
    check(
        targets == [(prefix + r, str(i)) for i, r in enumerate(roots)],
        "batch order mismatch",
    )
    check(
        re.findall(r"(?m)^Print Assumptions checked_(\d+)\.$", script)
        == list(map(str, range(len(roots)))),
        "missing assumption audit",
    )

    checked, pending = [], []
    for root in roots:
        i = owners["proof_of_" + root]
        data = receipt(i)
        row = {"index": i, "root": root, "input_sha256": digest(data["input"])}
        if vcs[i]["status"] == "VALID":
            check(
                data["proof_program_sha256"] == proof["proof_program_sha256"]
                and data["batch_roots"] == roots
                and not data["assumptions"],
                "different proof batch",
            )
            checked.append(row)
        else:
            diag = data["original_decision"]["proof"]
            reason = diag.get("slack_attempt", diag)["reason"]
            check(
                vcs[i]["status"] == "UNKNOWN" and reason == "batch_open_root",
                "expected open batch root",
            )
            pending.append(dict(row, reason=reason))
    check(len(pending) == 1 and checked, "expected one open root and checked siblings")
    info = {
        "schema": "tespec-alternative-replay/v1",
        "order": ORDER,
        "budget_seconds": SECONDS,
        "mode": case["execution_strategy"],
        "input": uid,
        "report_sha256": sha(report),
        "goal_sha256": proof["goal_sha256"],
        "manifest_sha256": proof["manifest_sha256"],
        "compiler_sha256": proof["compiler"]["sha256"],
        "siblings": checked,
        "unresolved": pending[0],
    }
    return (
        info,
        (manifest, case.get("auto_guard_recheck"), raw),
        module,
        proof,
        {"A": script, "B": script.replace(OLD, NEW)},
    )


def cpu():
    return sum(
        u.ru_utime + u.ru_stime
        for u in (
            resource.getrusage(resource.RUSAGE_SELF),
            resource.getrusage(resource.RUSAGE_CHILDREN),
        )
    )


def replay(report, uid, sibling, output):
    info, args, module, proof, programs = prepare(report, uid, sibling)
    roots = proof["batch_roots"]
    output.mkdir(parents=True)
    for label, program in programs.items():
        (output / f"{label}.v").write_text(program)
    info["scripts_sha256"] = {label: sha(output / f"{label}.v") for label in programs}
    info["runs"] = []
    with patch.object(
        arm, "ThreadPoolExecutor", lambda **kw: ThreadPoolExecutor(max_workers=1)
    ):
        for n, label in enumerate(ORDER, 1):
            compiler = {}
            start, initial = monotonic(), cpu()
            log = arm._compile_original(
                *args,
                programs[label],
                start + SECONDS,
                compiler_evidence=compiler,
                goal_module=module,
            )
            wall, usage = monotonic() - start, cpu() - initial
            path = output / f"{n}-{label}.log"
            path.write_text(log)
            for key in (
                "sha256",
                "qcp_prelude_object_sha256",
                "proof_dependencies",
                "compiled_runtime_sources",
            ):
                check(compiler.get(key) == proof["compiler"].get(key), f"changed {key}")
            assumptions = _verified_assumptions(log, len(roots))
            check(not assumptions, "unexpected proof assumptions")
            checked = _batch_roots(log, roots)
            info["runs"].append(
                {
                    "arm": label,
                    "wall_seconds": round(wall, 6),
                    "cpu_seconds": round(usage, 6),
                    "checked": checked,
                    "open": [r for r in roots if r not in checked],
                    "assumptions": assumptions,
                    "log_sha256": sha(path),
                }
            )
            print(n, label, round(wall, 3), len(checked), "/", len(roots), flush=True)
    (output / "result.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("uid")
    parser.add_argument("sibling", type=int)
    parser.add_argument("output", type=Path)
    replay(**vars(parser.parse_args()))
