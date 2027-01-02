"""Measure return-prefix hints on paired requests with the same original VC.

--verify joins the frozen calls, captures, root identities and recorded ABBA
receipts without inferring new verdicts. It cannot establish the selection's
completeness or repeat the timings without the original archive. With
--drivers it also reconstructs the selection and checks the two proof
sources byte for byte. Neither mode compiles. --write requires the
Boundaries driver archive. It runs Rocq unless --trials imports an existing
JSONL recording. Each warm-up primes dependencies only. Every timed pair gets
a fresh request table. No trial is counted as a new contract decision.
"""
import argparse
import json
import math
import re
import resource
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from time import monotonic
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad, coq_objects, paired_entry
from spectest.auto_bound_entry import _store_symbols
from spectest.auto_observed import observed_tactics
from tools.benchmark import next_study as study, paired_requests as requests, vc_transitions
from tools.benchmark.effect_study import check, digest, observed, read, sha, unique

SCHEMA = "tespec-return-prefix/v1"
ORDER = ("warm", "base", "norm", "norm", "base")
ARMS = ("inline", "modular")
DEFAULT = ROOT / "paper/evidence/boundaries-return-prefix.json"


@lru_cache(maxsize=1)
def reference():
    # Replay just the hash-linked call records. This comparison uses
    # neither CN outcomes nor any of the archived driver directories.
    from tools.benchmark import snapshot_study

    prior = study.credit.REFERENCE
    calls = read(prior)["inputs"]
    for path in (study.BASELINE, snapshot_study.BASELINE, study.SNAPSHOT, *study.DELTAS):
        panel = read(path)
        check(panel["baseline_sha256"] == sha(prior), "broken call lineage")
        calls = study.credit.apply_changes(calls, panel["changes"])
        if path == study.BOUNDARIES:
            return unique(calls, study.pair.key), panel
        prior = path
    raise ValueError("missing reference panel")


def original(work, arm, case, index):
    """Restore the native root, ownership, dependencies and full compiler input."""
    d = case["vc_results"][index]["auto_decision"]
    path = Path(d["artifact"])
    folder = Path(read(work / "report.json")["branches"][arm]["report"]).parent
    check(folder.name == arm and folder.resolve().is_relative_to(work.resolve())
          and path == folder / "auto" / case["id"] / f"vc-{index:04d}.json"
          and sha(path) == d["sha256"], "archived proof")
    proof = read(path)
    ctx = requests.context(case, folder, sha)
    source = requests.original(case, proof, index, ctx, sha)
    marker = proof["compiler"]["paired_original"]
    requests.receipt(marker, ctx, source, index, proof["status"])
    check(proof["input"]["vc"]["kind"] == "return" and proof["vc_index"] == index
          and marker["owner"] == arm and not marker["shared"] and "batch_roots" not in proof,
          "original independent return proof")
    return proof, (ctx[1], source[2])


def select(folder):
    calls, old = reference()
    check(sha(folder / "manifest.json") == old["run"]["manifest_sha256"], "driver manifest")
    plan, jobs = {}, {}
    for key, _, case in vc_transitions.cases(folder):
        suite, task, name, arm = key
        state = case.get("instance") or {}
        value = state.get("return_value")
        if (arm != "inline" or state.get("complete") is not True or state.get("pending_effect_vcs")
                or type(value) is not int or value <= 0
                or state.get("initial_memory") != state.get("final_memory")):
            continue
        final = state.get("final_memory")
        if not final:
            continue
        a, b = (observed_tactics(final, case["bindings"], n, _store_symbols()) for n in (value, None))
        if a == b:
            continue
        work = folder / suite / task
        report = read(work / "report.json")
        other = read(Path(report["branches"]["modular"]["report"]))
        peer = unique(other["results"], lambda x: x["id"]).get(name)
        goal = case["vc"]["immutable_sha256"]["goal"]
        if (not peer or peer["vc"]["immutable_sha256"]["goal"] != goal
                or re.search(rb"\b(?:EX|exp)\b", Path(case["vc"]["files"]["goal"]).read_bytes())):
            continue
        candidates = [i for i, r in enumerate(case["vc_results"])
                      if r["kind"] == "return" and r.get("auto_decision", {}).get("reason")
                      == "original_decide_kernel_checked"]
        if not candidates:
            continue
        i, = candidates
        left, ctx = original(work, "inline", case, i)
        right, other_ctx = original(work, "modular", peer, i)
        check(ctx == other_ctx and left["input"] == right["input"]
              and left["compiler"]["paired_original"]["log_sha256"]
              == right["compiler"]["paired_original"]["log_sha256"]
              and left["proof_program"].count(a) == 1
              and left["proof_program"].replace(a, b) == right["proof_program"],
              "changed more than prefix proposals")
        call = calls[key[:3]]
        path = work / "inputs" / name
        check(sha(path / "main.c") == call["main_sha256"]
              and observed(case) == call["repeat"]["outcome_sha256"], "driver identity")
        label = "_".join(key[:3])
        check(label not in plan, "ambiguous call")
        plan[label] = dict(call=list(key[:3]), main_sha256=call["main_sha256"],
                           capture=(path / "entry.json").read_text(), returned=value,
                           index=i, roots=left["proof_roots"], goal_sha256=goal,
                           scripts=[p["proof_program_sha256"] for p in (left, right)],
                           programs=[p["compiler"]["paired_original"]["program_sha256"]
                                     for p in (left, right)],
                           log_sha256=left["compiler"]["paired_original"]["log_sha256"],
                           compiler_sha256=left["compiler"]["sha256"])
        jobs[label] = ((case, left), (peer, right))
    return plan, jobs


def cpu():
    return sum(r.ru_utime + r.ru_stime for r in
               (resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)))


def measure(label, job, mode, limit):
    pair = paired_entry.Admissions()

    def run(arm, inputs):
        case, proof = inputs
        with coq_objects.entry_dependency_cache(), pair.arm(arm):
            t = monotonic()
            result = ad.check_original_decision(case, proof["input"], monotonic() + limit)
            elapsed = monotonic() - t
        check(all(result[k] == proof[k] for k in ("proof_roots", "goal_sha256", "manifest_sha256",
                                                  "assumptions", "certificate")), "proof identity")
        compiler = result["compiler"]
        return dict(proof=result["proof_program_sha256"], elapsed=round(elapsed, 5),
                    cache=compiler["dependency_cache_hit"], **compiler["paired_original"])

    def baseline(instance, raw, *, is_return):
        return instance.get("return_value")

    with patch.object(ad, "_prefix_length", baseline if mode == "base" else ad._prefix_length):
        start, used = monotonic(), cpu()
        with ThreadPoolExecutor(max_workers=2) as pool:
            left, right = pool.map(run, ARMS, job)
        return dict(id=label, mode=mode, wall=round(monotonic() - start, 6),
                    cpu=round(cpu() - used, 6), left=left, right=right)


def summary(plan, trials):
    calls, old = reference()
    check(plan and len(trials) == len(plan) * len(ORDER), "trial inventory")
    totals = {m: dict(compilations=0, cpu=0.0, wall=0.0) for m in ("base", "norm")}
    rows = iter(trials)
    for label, spec in sorted(plan.items()):
        key = tuple(spec["call"])
        call = calls[key]
        entry = json.loads(spec["capture"])
        state = dict(complete=True, return_value=spec["returned"], final_memory=entry["memory"])
        check(label == "_".join(key) and call["repeat"]["same_entry"] is True
              and call["main_sha256"] == spec["main_sha256"]
              and sha256(spec["capture"].encode()).hexdigest() == call["entry_sha256"]
              and observed(dict(instance=state)) == call["repeat"]["outcome_sha256"],
              "call, entry or unchanged heap")
        roots = spec["roots"]
        check(roots and len(set(roots)) == len(roots) and spec["index"] >= 0
              and all(re.fullmatch(re.escape(call["function"]) + r"_return_wit_\d+", n)
                      for n in roots)
              and len(set(spec["programs"])) == len(set(spec["scripts"])) == 2,
              "different proof inventory")
        requests.hashes(spec["goal_sha256"], spec["log_sha256"], spec["compiler_sha256"],
                        *spec["programs"], *spec["scripts"])
        account = old["accounts"]["/".join(key[:2])]
        limit, = {account[arm]["limit_ms"] / 1000 for arm in ARMS}
        keys = {}
        for mode in ORDER:
            row = next(rows)
            left, right = row["left"], row["right"]
            shared = mode != "base"
            check(set(row) == {"id", "mode", "cpu", "wall", "left", "right"}
                  and row["id"] == label and row["mode"] == mode and all(
                type(t) in (int, float) and math.isfinite(t) and t > 0
                for t in (row["cpu"], row["wall"], left["elapsed"], right["elapsed"])
            ), "timing or ABBA order")
            for arm, data in zip(ARMS, (left, right)):
                index = int(shared or arm == "modular")
                request = data["request_sha256"]
                requests.hashes(request)
                check(set(data) == {"proof", "elapsed", "cache", "owner", "shared",
                                    "request_sha256", "program_sha256", "log_sha256", "compiler_sha256"}
                      and data["owner"] in ARMS and data["shared"] is (data["owner"] != arm)
                      and (mode == "warm" or data["cache"] is True)
                      and data["elapsed"] <= min(limit, row["wall"] + .00001)
                      and data["compiler_sha256"] == spec["compiler_sha256"]
                      and data["log_sha256"] == spec["log_sha256"]
                      and data["proof"] == spec["scripts"][index]
                      and data["program_sha256"] == spec["programs"][index]
                      and request == keys.setdefault(index, request), "different request")
            check(left["shared"] + right["shared"] == int(shared)
                  and (left["request_sha256"] == right["request_sha256"]) == shared,
                  "unpaired compilation")
            if mode != "warm":
                totals[mode]["compilations"] += 2 - int(shared)
                for metric in ("cpu", "wall"):
                    totals[mode][metric] += row[metric]
    return dict(calls=len(plan), repetitions=2, per_cohort={
        k: dict(compilations=group["compilations"] // 2,
                cpu=round(group["cpu"] / 2, 6), wall=round(group["wall"] / 2, 6))
        for k, group in totals.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drivers", type=Path)
    parser.add_argument("--trials", type=Path)
    parser.add_argument("--evidence", type=Path, default=DEFAULT)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if (args.write and not args.drivers) or (args.trials and not args.write):
        parser.error("--write requires --drivers and --trials requires --write")
    if args.drivers:
        plan, jobs = select(args.drivers.resolve())
    path = args.evidence
    if args.write:
        check(not path.exists(), "use a fresh output path")
        if args.trials:
            trials = [json.loads(r) for r in args.trials.read_text().splitlines()]
        else:
            accounts = reference()[1]["accounts"]
            trials = [measure(k, jobs[k], m, accounts["/".join(plan[k]["call"][:2])]["inline"]["limit_ms"] / 1000)
                      for k in sorted(plan) for m in ORDER]
        payload = dict(schema=SCHEMA, reference_sha256=sha(study.BOUNDARIES),
                       plan=plan, trials=trials, summary=summary(plan, trials))
        with path.open("x") as out:
            json.dump(dict(payload, sha256=digest(payload)), out, indent=2, sort_keys=True)
            out.write("\n")
    data = read(path)
    signature = data.pop("sha256")
    check(signature == digest(data) and data["schema"] == SCHEMA
          and data["reference_sha256"] == sha(study.BOUNDARIES)
          and (not args.drivers or plan == data["plan"]), "changed experiment")
    check(data["summary"] == summary(data["plan"], data["trials"]), "changed totals")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
