"""Compare independent decision backends on an unchanged native test report."""

import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

from .auto_route import DEFAULT_ROCQ_TIMEOUT_MS, DEFAULT_SMT_TIMEOUT_MS, validate_timeouts
from .errors import JobError
from .native_obligations import native_cases
from .itp_schedule import guarded_return_index, route_case_ids
from .verdict import CASE_STATUSES


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _obligation_hashes(cases, selected):
    artifacts = {}
    for case_id in selected:
        case = cases[case_id]
        vc = case["vc"]
        paths = [
            case["stdout"],
            vc["manifest"],
            *vc["files"].values(),
            *(dep["staged"] for dep in vc.get("generated_coq_dependencies", [])),
        ]
        for name in paths:
            if name:
                artifacts[name] = fingerprint(name)
    return artifacts


def measure(command, output):
    """Collect the worker exit status and peak RSS. Darwin reports bytes."""
    output.mkdir(parents=True, exist_ok=True)
    resources = output / "rss.txt"
    start = time.monotonic()
    with (
        (output / "stdout.log").open("wb") as out,
        (output / "stderr.log").open("wb") as err,
    ):
        if sys.platform == "darwin":
            with subprocess.Popen(command, stdout=out, stderr=err) as proc:
                _, status, usage = os.wait4(proc.pid, 0)
                proc.returncode = os.waitstatus_to_exitcode(status)
            resources.write_text(str(math.ceil(usage.ru_maxrss / 1024)) + "\n")
        else:
            proc = subprocess.run(
                ["/usr/bin/time", "-q", "-f", "%M", "-o", str(resources), *command],
                stdout=out,
                stderr=err,
            )
    return {
        "wall_seconds": time.monotonic() - start,
        "exit_code": proc.returncode,
        "max_process_rss_kib": int(resources.read_text().strip()),
        "rss_scope": "maximum single-process RSS, including descendants",
    }


def itp_command(args, native, work, selected):
    cmd = [
        sys.executable,
        "-m",
        "spectest.proof_controller",
        str(native),
        "--output",
        str(work),
        "--agent-timeout",
        str(args.itp_config["agent_timeout"]),
        "--check-timeout",
        str(args.itp_config["check_timeout"]),
        "--switch",
        args.itp_config["switch"],
    ]
    if args.itp_replay_only:
        cmd.append("--replay-only")
    if args.proof_cache:
        cmd.extend(["--proof-cache", str(args.proof_cache.resolve())])
    for case_id in sorted(selected):
        cmd.extend(["--only-case", case_id])
    return cmd


def proof_costs(agent):
    """Separate local checking from CLI time, including unsuccessful attempts."""
    by_stage = {}
    for attempt in agent["attempts"]:
        for step in attempt["check"]["stages"]:
            label = "kernel" if step["stage"] == "kernel_replay" else "coq"
            by_stage.setdefault(label, []).append(step)
    totals = {}
    for label, steps in by_stage.items():
        peaks = [(s.get("resources") or {}).get("max_process_rss_kib") for s in steps]
        totals[label] = {
            "wall_seconds": sum(s["wall_seconds"] for s in steps),
            "max_process_rss_kib": max(peaks)
            if all(isinstance(m, int) for m in peaks)
            else None,
            "steps": len(steps),
        }
    return totals


def run_backend(route, args, native, output, selected, cases, raw_hash):
    work = output / route
    meter = output / "measurements" / route
    cmd = (
        [
            sys.executable,
            "-m",
            "spectest.routes",
            str(native),
            str(work),
            str(args.smt_timeout_ms),
            str(args.rocq_timeout_ms),
        ]
        if route == "auto"
        else itp_command(args, native, work, selected)
    )
    stats = measure(cmd, meter)
    stats["tokens"] = 0 if route == "auto" or args.itp_replay_only else None
    if route == "auto":
        stats["model_calls"] = 0
    else:
        stats["candidate_policy"] = (
            "replay_only" if args.itp_replay_only else "replay_then_generate"
        )
    if route == "auto":
        path = work / "report.json"
    else:
        negative = work / "negative-proof/report.json"
        path = negative if negative.is_file() else work / "proof/report.json"
    # Worker failures are branch-local. Never treat an early controller report
    # or a missing worker result as a proof, even if the other backend succeeded.
    good = stats["exit_code"] == 0 if route == "auto" else stats["exit_code"] in (0, 1)
    branch = read(path) if good and path.is_file() else {}
    if route == "itp" and branch:
        completion = branch.get("proof_completion", {})
        agent = completion.get("agent")
        if agent is None:
            branch = {}
        else:
            stats.update(
                tokens=agent["tokens"],
                model_calls=agent["agent_invocations"],
                model_wall_seconds=agent["wall_seconds"],
                model_peak_rss_kib=(agent.get("resources") or {}).get(
                    "max_process_rss_kib"
                ),
                checker_stages=proof_costs(agent),
                missing_candidates=completion.get("missing_candidates", []),
            )
    outputs = {c["id"]: c for c in branch.get("results", [])}
    if branch and (
        outputs.keys() != cases.keys() or len(outputs) != len(branch["results"])
    ):
        raise JobError(f"{route} returned a different execution inventory")
    verdicts = {}
    for key in selected:
        item = outputs[key] if branch else {"status": "ERROR"}
        status = item["status"]
        # A provisional functional rejection can still become a safety CRASH.
        if (
            status == "FAIL"
            and item.get("phases", {}).get("safety") == "UNKNOWN"
            and cases[key]["status"] == "FAIL"
        ):
            status = "UNKNOWN"
        verdicts[key] = status
    if not set(verdicts.values()) <= set(CASE_STATUSES):
        raise JobError(f"invalid {route} verdict")
    stats.update(
        status="COMPLETED" if branch else "BACKEND_ERROR",
        report=str(path) if branch else None,
        native_report_sha256=raw_hash,
    )
    statuses = Counter(verdicts.values())
    stats.update(
        eligible_executions=len(selected),
        verdict_counts=dict(statuses),
        decided_executions=sum(statuses[s] for s in ("PASS", "FAIL", "CRASH")),
    )
    return route, stats, verdicts


def _validate_itp_result(report, cases, stats, verdicts, generate):
    branch = read(stats["report"])
    if (branch["function"] != report["function"]
            or (not generate and stats["model_calls"] != 0)):
        raise JobError("unexpected ITP branch or generation policy")
    # The final report can combine a positive round and an entry refutation.
    # The controller records attempts from both rounds in the agent summary.
    checked = {
        (row["case_id"], check["manifest_sha256"], check["original_goal_sha256"], check["polarity"])
        for row in branch["proof_completion"]["agent"]["attempts"]
        if (check := row["check"]).get("proof_status") == "VALID"
    }
    for case in branch["results"]:
        key = case["id"]
        if key not in verdicts or verdicts[key] == "UNKNOWN":
            continue
        evidence = case["evidence"]
        status, polarity = {
            "CHECKED_COMPLETE_VC_GROUP": ("PASS", "positive"),
            "CHECKED_DECISION_VCS": ("PASS", "positive"),
            "CHECKED_PRECONDITION_REFUTATION": ("FAIL", "negative"),
            "CHECKED_RETURN_PREREQUISITES": ("FAIL", "positive"),
        }[evidence["certificate"]]
        deferred = guarded_return_index(cases[key])
        replay = evidence["certificate"] == "CHECKED_RETURN_PREREQUISITES"
        if (replay != (deferred is not None) or replay and (
                evidence.get("replayed_return_vc") != deferred
                or case.get("instance", {}).get("complete") is not True)):
            raise JobError("ITP result does not establish the guarded return")
        goal = cases[key]["vc"]["immutable_sha256"]["goal"]
        if (status != verdicts[key] or case["status"] != status
                or (key, evidence["manifest_sha256"], goal, polarity) not in checked):
            raise JobError("ITP verdict lacks checked evidence")


def run_residual_itp(report, output, *, generate=False, proof_cache=None, exclude=()):
    """Finish one Auto branch using its checked decisions and original QCP goals."""
    if (report.get("schema") != "qcp-spectest-auto-route/v1"
            or "proof_completion" in report or type(generate) is not bool):
        raise JobError("expected an Auto report and an explicit boolean generation policy")
    cases = {case["id"]: case for case in report["results"]}
    if not cases or len(cases) != len(report["results"]):
        raise JobError("empty or duplicate Auto case IDs")
    selected = {key for key in route_case_ids(report)
                if key not in exclude and cases[key]["status"] == "UNKNOWN"}
    if not selected:
        return {"status": "NOT_RUN"}, {}
    output = Path(output).resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise JobError("ITP output directory must be empty")
    args = argparse.Namespace(
        itp_replay_only=not generate,
        itp_config=read_itp_config(None),
        proof_cache=Path(proof_cache) if proof_cache is not None else None,
    )
    # The controller validates the original VC manifest and Auto receipts before
    # omitting a solved root. The native report alone has no such receipts.
    stats = {}
    try:
        source = Path(report["report"]).resolve()
        original = source.read_bytes()
        if json.loads(original) != json.loads(json.dumps(report)):
            raise JobError("Auto report changed before ITP")
        digest = hashlib.sha256(original).hexdigest()
        artifacts = _obligation_hashes(cases, selected)
        for key in selected:
            decision = cases[key]["auto_route"]
            for path in [decision.get("summary"), *(r.get("artifact") for r in decision["results"])]:
                if path:
                    artifacts[path] = fingerprint(path)
        _, stats, verdicts = run_backend(
            "itp", args, source, output, selected, cases, digest
        )
        if source.read_bytes() != original or any(
            fingerprint(path) != expected for path, expected in artifacts.items()
        ):
            raise JobError("Auto report or proof obligations changed during ITP")
        if stats["status"] == "COMPLETED":
            _validate_itp_result(report, cases, stats, verdicts, generate)
        return stats, verdicts
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        stats.update(status="BACKEND_ERROR", error=str(exc), report=None,
                     eligible_executions=len(selected), verdict_counts={"ERROR": len(selected)},
                     decided_executions=0)
        return stats, dict.fromkeys(selected, "ERROR")


def compare(args):
    fallback = getattr(args, "itp_fallback", False)
    if fallback and args.route != "auto":
        raise JobError("--itp-fallback requires --route auto")
    if not hasattr(args, "rocq_timeout_ms"):
        args.rocq_timeout_ms = DEFAULT_ROCQ_TIMEOUT_MS
    output = args.output_dir.resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise JobError("routes output directory must be empty")
    output.mkdir(parents=True, exist_ok=True)
    layout_cost = None
    if args.native_report:
        native = args.native_report.resolve()
        native_cost = {"source": "existing native report", "measured_this_run": False}
    else:
        native_dir = output / "native"
        job = args.job.resolve()
        if args.route in ("auto", "both"):
            layout_cost = measure([sys.executable, "-m", "spectest.routes", "--prepare-auto-layout",
                                   str(job), str(output / "layout"), *(["--no-guards"] if args.route == "both" else [])], output / "measurements/layout")
            if layout_cost["exit_code"]:
                raise JobError(f"Auto layout preparation failed; see {output / 'measurements/layout/stderr.log'}")
            layout_cost.update(read(output / "measurements/layout/stdout.log"), tokens=0, model_calls=0)
            if layout_cost["status"] == "bound":
                job = Path(layout_cost["job"])
        from .auto_job import execute_native

        def execute(active_job, dest, stage):
            measurements = output / "measurements" / stage
            cost = measure([sys.executable, "-m", "spectest", "check", str(active_job),
                            "--backend", "native", "--output-dir", str(dest), "--compact"], measurements)
            if cost["exit_code"] not in (0, 1) or not (dest / "report.json").is_file():
                raise JobError(f"native run failed; see {measurements / 'stderr.log'}")
            cost.update(measured_this_run=True, tokens=0)
            return read(dest / "report.json") | {"report": str(dest / "report.json")}, cost

        result, native_cost = execute_native(job, output, execute, guards=args.route == "auto")
        destination = Path(result["report"]).parent
        if destination != native_dir:
            native_dir.symlink_to(destination, target_is_directory=True)
        native = native_dir / "report.json"
    original = native.read_bytes()
    report = json.loads(original)
    cases = native_cases(report)
    selected = route_case_ids(report)
    raw_hash = hashlib.sha256(original).hexdigest()
    artifacts = _obligation_hashes(cases, selected)
    rows = {
        key: {
            "case_id": key,
            "native_status": case["status"],
            "eligible": key in selected,
            "auto_status": "NOT_RUN",
            "itp_status": "NOT_RUN",
        }
        for key, case in cases.items()
    }
    requested = [r for r in ("auto", "itp") if selected and args.route in (r, "both")]

    def run(route, subset):
        data = run_backend(route, args, native, output, subset, cases, raw_hash)
        if native.read_bytes() != original or any(
            fingerprint(p) != h for p, h in artifacts.items()
        ):
            raise JobError(
                f"original report or proof obligations changed during {route}"
            )
        return data

    outcomes = [run(route, selected) for route in requested]
    if fallback and outcomes:
        # Pass only identifiers across routes. ITP checks the original obligations.
        undecided = {k for k, v in outcomes[0][2].items() if v == "UNKNOWN"}
        if undecided:
            outcomes.append(run("itp", undecided))
    routes = {}
    for route, stats, verdicts in outcomes:
        routes[route] = stats
        for key, status in verdicts.items():
            rows[key][route + "_status"] = status
    if fallback:
        for row in rows.values():
            status = row["auto_status"] if row["eligible"] else row["native_status"]
            if status == "UNKNOWN" and row["itp_status"] != "NOT_RUN":
                status = row["itp_status"]
            row["final_status"] = status
    conflicts = [
        k
        for k, r in rows.items()
        if r["auto_status"] in {"PASS", "FAIL", "CRASH"}
        and r["itp_status"] in {"PASS", "FAIL", "CRASH"}
        and r["auto_status"] != r["itp_status"]
    ]
    result = {
        "schema": "tespec-independent-routes/v1",
        "native_report": str(native),
        "native_report_sha256": raw_hash,
        "native_cost": native_cost,
        "parallel_execution": False,
        "requested_route": args.route,
        "smt_timeout_ms": args.smt_timeout_ms,
        "rocq_timeout_ms": args.rocq_timeout_ms,
        "itp_fallback": fallback,
        "itp_config": args.itp_config if fallback or args.route in ("itp", "both") else None,
        "routes": routes,
        "native_executions": len(rows),
        "eligible_executions": len(selected),
        "cases": list(rows.values()),
        "conflicts": conflicts,
        "paired_outcomes": dict(
            Counter(
                row["auto_status"] + "/" + row["itp_status"]
                for row in rows.values()
                if row["eligible"]
            )
        ),
    }
    if layout_cost is not None:
        result["auto_layout"] = layout_cost
    write(output / "routes.json", result)
    return result


def read_itp_config(path):
    settings = {"switch": "qcp-8.20", "agent_timeout": 900, "check_timeout": 600}
    if path is None:
        return settings
    fields = read(path)
    if not isinstance(fields, dict) or fields.keys() - settings.keys():
        raise JobError(
            "expected ITP settings object with switch, agent_timeout or check_timeout"
        )
    settings.update(fields)
    if not isinstance(settings["switch"], str) or not settings["switch"].strip():
        raise JobError("ITP switch must be a nonempty string")
    for key in ("agent_timeout", "check_timeout"):
        value = settings[key]
        if type(value) not in (int, float) or not 0 < value < math.inf:
            raise JobError(f"ITP {key} must be positive and finite (seconds)")
    return settings


def routes_cli(argv):
    parser = argparse.ArgumentParser(
        prog="qcp-spectest routes",
        description="Run Auto on native residuals, or explicitly select ITP or both.",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("job", nargs="?", type=Path, help="test job")
    source.add_argument(
        "--native-report", type=Path, help="reuse an original native report"
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--route",
        choices=("auto", "itp", "both"),
        default="auto",
        help="residual solver (default: auto); both runs them sequentially",
    )
    parser.add_argument(
        "--itp-fallback",
        action="store_true",
        help="send only remaining Auto UNKNOWN cases to ITP on their original obligations",
    )
    parser.add_argument(
        "--itp-replay-only",
        action="store_true",
        help="use existing ITP proof sources only",
    )
    parser.add_argument("--proof-cache", type=Path)
    parser.add_argument(
        "--itp-config",
        type=Path,
        help="ITP settings JSON (switch, agent_timeout, check_timeout)",
    )
    parser.add_argument("--smt-timeout-ms", type=int, default=DEFAULT_SMT_TIMEOUT_MS)
    parser.add_argument(
        "--rocq-timeout-ms", type=int, default=DEFAULT_ROCQ_TIMEOUT_MS,
        help="time per original-goal kernel check, including compilation",
    )
    args = parser.parse_args(argv)
    try:
        validate_timeouts(args.smt_timeout_ms, args.rocq_timeout_ms)
        args.itp_config = read_itp_config(args.itp_config)
        result = compare(args)
    except (JobError, OSError, ValueError, KeyError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "report": str(args.output_dir.resolve() / "routes.json"),
                "eligible": result["eligible_executions"],
                "conflicts": result["conflicts"],
            }
        )
    )
    # This command runs a comparison; individual test verdicts live in routes.json.
    return (
        2
        if any(r["status"] == "BACKEND_ERROR" for r in result["routes"].values())
        else int(bool(result["conflicts"]))
    )


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare-auto-layout"]:
        from .layout_job import prepare_auto_layout
        print(json.dumps(prepare_auto_layout(Path(sys.argv[2]), Path(sys.argv[3]), project_guards="--no-guards" not in sys.argv[4:])))
        sys.exit(0)
    from .auto_route import run_auto

    frozen, work, timeout = sys.argv[1:4]
    rocq_timeout = int(sys.argv[4]) if len(sys.argv) > 4 else DEFAULT_ROCQ_TIMEOUT_MS
    original = read(frozen)
    run_auto(
        original,
        Path(work),
        timeout_ms=int(timeout),
        rocq_timeout_ms=rocq_timeout,
    )
