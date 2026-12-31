"""Isolate the result-bit channel after entry, before Auto.

Replay both orders on every C arm that used a result bit. Both sides use
the same generated C, binary, options, word proposals and predicate answers.
Time only QCP's final invocation. A replay never supplies a verdict.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest.core import _run_measured
from spectest.effect_queries import GroundQueries, channel
from tools.benchmark.effect_study import check, read, sha, unique
from tools.benchmark.guard_study import ORDER
from tools.benchmark.projection_controls import audit
from tools.benchmark.vc_transitions import cases


def bits(case):
    return [
        p
        for p in (case.get("instance") or {}).get("result_projections", ())
        if p["term"].startswith("N:")
    ]


def counts(native):
    vcs = native["vc_results"]
    returns = [v for v in vcs if v["kind"] == "return"]
    return {
        "vcs": len(vcs),
        "returns": len(returns),
        "paths": len({v["path"] for v in returns}),
        "guards": len(bits(native)),
    }


def replay(case, binary, timeout, enabled):
    cmd = list(case["command"])
    check(cmd[0] == str(binary) and cmd.count("--coq-output-dir") == 1, "executor")
    source = Path(case["generated_source"])
    check(
        "--input-file=" + str(source) in cmd
        and sha(source) == case["generated_source_sha256"],
        "generated input",
    )
    answers = case["predicate_queries"]
    queries = GroundQueries({})
    queries.evaluate = lambda k: (
        answers.get(k) if enabled or not k.startswith("N:") else None
    )
    with tempfile.TemporaryDirectory() as directory, channel(queries) as fd:
        out = Path(directory)
        cmd[cmd.index("--coq-output-dir") + 1] = str(out)
        start = monotonic()
        try:
            completed, _, _ = _run_measured(
                cmd,
                cwd=binary.parent.parent,
                timeout=timeout,
                metrics_path=out / "rss",
                query_fd=fd,
            )
        except subprocess.TimeoutExpired:
            result = {
                "enabled": enabled,
                "timeout": True,
                "seconds": round(monotonic() - start, 6),
            }
        else:
            elapsed = monotonic() - start
            native = json.loads(completed.stdout)["spec_test"]
            check(native["execution_strategy"] == case["execution_strategy"], "policy")
            goal = sha(out / Path(case["vc"]["files"]["goal"]).name)
            result = dict(
                enabled=enabled,
                timeout=False,
                seconds=round(elapsed, 6),
                goal_sha256=goal,
                **counts(native),
            )
            if enabled:
                check(
                    goal == case["vc"]["immutable_sha256"]["goal"]
                    and native == read(Path(case["stdout"]))["spec_test"],
                    "control drift",
                )
            else:
                check(not bits(native), "unexpected proposal")
    check(
        all(k.startswith("N:") or k in answers for k in queries.answers),
        "new predicate request",
    )
    return result


def summarize(rows):
    totals = Counter()
    unique(rows, lambda r: tuple(r["arm"]))
    for row in rows:
        guards = row["guards"]
        unique(guards, lambda p: p["guard_vc"])
        check(
            guards
            and all(
                p["term"].startswith("N:") and p["value"] in ("0", "1") for p in guards
            ),
            "observation",
        )
        for p in guards:
            if p["status"] == "VALID":
                check(
                    p["roots"]
                    and p["certificate"] == "KERNEL_CHECKED"
                    and all(
                        len(p[k + "_sha256"]) == 64
                        for k in ("compiler", "proof", "receipt")
                    ),
                    "missing proof",
                )
                totals["checked"] += 1
            else:
                check(row["status"] == "UNKNOWN", "unverified result")
        totals.update(
            arms=1, uses=len(guards), zero=sum(p["value"] == "0" for p in guards)
        )
        runs = row["runs"]
        check(tuple(r["enabled"] for r in runs) == ORDER, "order")
        for run in runs:
            side = "on" if run["enabled"] else "off"
            check(run["seconds"] > 0, "time")
            totals[side + "_seconds"] += run["seconds"] / 2
            if run["timeout"]:
                totals[side + "_timeouts"] += 1
                continue
            check(run["paths"] <= run["returns"] <= run["vcs"], "fanout")
            check(
                run["guards"] == (len(guards) if run["enabled"] else 0), "guard count"
            )
            if run["enabled"]:
                check(run["goal_sha256"] == row["goal_sha256"], "different VC")
        for side, pair in (("off", runs[::3]), ("on", runs[1:3])):
            if not any(r["timeout"] for r in pair):
                check(
                    pair[0]["goal_sha256"] == pair[1]["goal_sha256"], "unstable replay"
                )
                for field in ("vcs", "returns", "paths"):
                    check(pair[0][field] == pair[1][field], "unstable counts")
                    totals[side + "_" + field] += pair[0][field]
    return dict(totals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    binary = args.binary.resolve()
    check(sha(binary) == read(args.run / "run.json")["binary_sha256"], "binary")
    rows = []
    requests = Counter()
    for key, provenance, case in cases(args.run):
        answers = case.get("predicate_queries", {})
        requests.update(str(v) for k, v in answers.items() if k.startswith("N:"))
        if not bits(case):
            continue
        evidence = audit(case, provenance)
        timeout = read(args.run / key[0] / key[1] / "job.json")["qcp"][
            "timeout_seconds"
        ]
        row = dict(
            arm=list(key),
            status=case["status"],
            timeout_seconds=timeout,
            guards=[p for p in evidence["guards"] if p["term"].startswith("N:")],
            runs=[],
            **{k: v for k, v in evidence.items() if k.endswith("_sha256")},
        )
        print(key, len(row["guards"]), flush=True)
        for enabled in ORDER:
            trial = replay(case, binary, timeout, enabled)
            print(trial, flush=True)
            row["runs"].append(trial)
        rows.append(row)
    result = {
        "binary_sha256": sha(binary),
        "manifest_sha256": sha(args.run / "manifest.json"),
        "requests": requests,
        "inputs": rows,
        "summary": summarize(rows),
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
