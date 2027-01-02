"""Test a change of finite-word tactics on an earlier run's original open VCs.

Selection never reads a newer result. Retain the whole historical positive
proof group so that the other roots, the Ltac time shares and the hypothesis
context are identical across treatments. A replay is not a call verdict.
"""
import argparse
import ast
import json
import math
import multiprocessing
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad, auto_original_arm as compiler, auto_word_constraints as word, coq_objects
from spectest.auto_root_witnesses import root_bodies
from tools.benchmark import vc_transitions as vc
from tools.benchmark.effect_study import check, digest, read, record_policy, sha, unique

PREVIOUS = "cbd1fce5ac84228777cb1afd0048c7516f932812"
BEFORE = "f0b0dba274f5e012d19ddd71bd3da54a8ae51f542018b40a5cdaeb162eaf2b68"
PANEL = ROOT / "paper/evidence/trails-repeat.json"
ORDER = ("before", "after", "after", "before")
SCHEMA = "tespec-word-replay/v1"
LIMIT = 20000


def checksum(text):
    return sha256(text.encode()).hexdigest()


def literal(source):
    """Read only the old string literal. Never import or execute that module."""
    values = [s.value for s in ast.parse(source).body if isinstance(s, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == "TACTICS" for t in s.targets)]
    check(len(values) == 1 and isinstance(values[0], ast.Constant)
          and isinstance(values[0].value, str), "TACTICS literal")
    return values[0].value


def baseline():
    value = literal(subprocess.check_output(
        ["git", "show", PREVIOUS + ":spectest/auto_word_constraints.py"], cwd=ROOT))
    check(checksum(value) == BEFORE, "historical tactic")
    return value


def triggered(case, raw, record, match=None):
    group = ad.proof_group(record)
    if group is None or group[0] not in {"exact", "frame"}:
        return []
    guided = group[1] in ("return", "partial_solve")
    if not ad._use_post_views(case, raw, is_return=guided):
        return []
    names = record["vc"]["proof_roots"]
    bodies = root_bodies(raw, names)
    if match is not None:
        return match(names, bodies)
    return [r for r in names if word.eligible(bodies.get(r, ""))]


def archived(folder, panel):
    """The four callbacks use their actual C drivers, not numeric fallbacks."""
    check(sha(folder / "manifest.json") == panel["repeat"]["manifest_sha256"], "archive")
    yield from vc.cases(folder)
    extra = folder.parent / "callbacks"
    evidence = read(extra / "callbacks.json")
    check(digest(evidence) == panel["repeat"]["callbacks_sha256"], "callback archive")
    for row in evidence["inputs"]:
        work = extra / row["task"]
        report = read(work / "report.json")
        check(sha(work / "job.json") == report["provenance"]["job_sha256"], "callback job")
        for arm in ("inline", "modular"):
            branch = report["branches"][arm]
            data = read(Path(branch["report"]))
            case, = data["results"]
            check(case["id"] == row["input"] and not branch["itp"].get("model_calls"), "callback")
            yield (*row["task"].split("/"), row["input"], arm), data["provenance"], case


def select(folder, *, panel=None, trigger=triggered):
    if panel is None:
        panel = read(PANEL)
    fixed = panel["fixed"]
    expected = {(r["suite"], r["task"], r["input"], a): r
                for r in panel["inputs"] for a in ("inline", "modular")}
    stats = Counter()
    groups, work, inventory = [], [], []
    for key, prov, case in archived(folder, panel):
        old = expected.pop(key)
        check(prov["binary_sha256"] == fixed["binary_sha256"]
              and prov["runtime_source_sha256"] == old["runtime_sha256"]
              and case["status"] == old["repeat"][key[-1]]
              and fixed["policies"][key[-1]]["rocq_timeout_ms"] == LIMIT, key)
        native = case.get("vc_results", [])
        pending = {i for i, v in enumerate(native) if v["status"] == "UNKNOWN"}
        if not pending:
            continue
        stats["raw_unknown"] += len(pending)
        items = unique(case.get("auto_route", {}).get("results", []), lambda d: d["vc_index"])
        stats["unsubmitted"] += len(pending - items.keys())
        if not pending.intersection(items):
            continue
        goal, context = vc.context(prov, case)
        raw = Path(case["vc"]["files"]["goal"]).read_bytes()
        candidates, batches = {}, defaultdict(list)
        for i, item in items.items():
            path = Path(item["artifact"])
            check(sha(path) == item["sha256"], path)
            obj = read(path)
            record = obj["input"]
            source = native[i]
            status = vc.parent_status(case, source, item)
            check(obj["status"] == item["status"] and obj["vc_index"] == i
                  and obj["certificate"] == item["certificate"]
                  and all(source[k] == record["vc"][k] for k in ("path", "goal", "kind", "proof_roots")),
                  "query binding")
            if i in pending:
                check("proof" in obj.get("original_decision", {}), "missing submission")
                stats["submitted"] += 1
                inventory.append(((*key, i), source["kind"], source["proof_roots"],
                                  goal, digest([context, record])))
                if hits := trigger(case, raw, record):
                    candidates[i] = hits
            elif status != "VALID" or item["reason"] != "original_decide_kernel_checked":
                continue
            batches[ad.proof_group(record)].append((i, record))
        if not candidates:
            continue
        workdir = (folder if old["driver"] == "main" else folder.parent / "callbacks").joinpath(*key[:2])
        job = read(workdir / "job.json")
        driver = workdir / "inputs" / key[2]
        bind = unique(job["binds"], lambda b: b["id"])[key[2]]
        check(sha(driver / "main.c") == old["main_sha256"]
              and sha(driver / "entry.json") == old["entry_sha256"]
              and read(driver / "entry.json") == {k: bind[k] for k in ("args", "memory")}
              and digest(bind) == old["bind_sha256"]
              and sha(Path(job["source"])) == old["source_sha256"], "changed driver")
        branch = read(workdir / "report.json")["branches"][key[-1]]
        record_policy(dict(fixed["policies"]), key[-1], branch, read(Path(branch["report"])), job["qcp"])
        for group, pairs in batches.items():
            if not any(i in candidates for i, _ in pairs):
                continue
            rows = [dict(index=i, roots=r["vc"]["proof_roots"], identity=digest([context, r]),
                         triggers=candidates.get(i, []), open=i in pending) for i, r in pairs]
            groups.append(dict(key=list(key), group=list(group), goal=goal,
                               manifest=sha(Path(case["vc"]["manifest"])),
                               main=old["main_sha256"], entry=old["entry_sha256"],
                               bind=old["bind_sha256"], rows=rows))
            work.append((case, [r for _, r in pairs]))
    check(not expected and groups, "incomplete selection")
    return dict(archive=panel["repeat"], limit_ms=LIMIT, counts=dict(stats),
                inventory=digest(sorted(inventory)), groups=groups), work


def shape(program, tactic):
    check(program.count(tactic) == 1 and "timeout 3 finite_words" in program, "word tactic not offered")
    return checksum(program.replace(tactic, "<TACTICS>"))


def attempt(case, records, tactic):
    with patch.object(word, "TACTICS", tactic):
        return run_group(case, records, tactic, shape)


def run_group(case, records, tactic, normalize, *, warm=False):
    """Fresh process per treatment. Observe the actual script sent to Rocq."""
    original, resolve = ad._compile_original, compiler._decision_compiler
    seen, tools = [], []

    def identify(*args, **kwargs):
        identity = resolve(*args, **kwargs)
        tools.append(identity["sha256"])
        return identity

    def observe(manifest, receipt, raw, suffix, deadline, **options):
        deps = {name: sha256(b).hexdigest() for name, b in compiler._ground_support(suffix).items()}
        seen.append(dict(common=normalize(suffix, tactic), program=checksum(suffix), support=deps,
                         goal=sha256(raw).hexdigest(), manifest=sha(Path(manifest["manifest"]))))
        return original(manifest, receipt, raw, suffix, deadline, **options)

    check(coq_objects.enabled.get() is warm, "object cache mode")
    notes = [{} for _ in records]
    with (patch.object(ad, "_compile_original", observe),
          patch.object(compiler, "_decision_compiler", identify)):
        start = time.monotonic()
        proofs = ad.prove_original_batch(case, records, LIMIT, diagnostics=notes)
        seconds = time.monotonic() - start
    check(len(seen) == len(tools) == 1, "split or substituted proof group")
    result = seen[0]
    answers = []
    for record, proof, note in zip(records, proofs, notes, strict=True):
        if proof is None:
            answers.append(dict(open=note["reason"]))
            continue
        check(proof["status"] == "VALID" and proof["certificate"] == "KERNEL_CHECKED"
              and proof["proof_roots"] == record["vc"]["proof_roots"]
              and proof["goal_sha256"] == result["goal"] and proof["manifest_sha256"] == result["manifest"]
              and proof["proof_program_sha256"] == checksum(proof["proof_program"]) == result["program"]
              and bool(proof["compiler"].get("dependency_cache_hit")) is warm, "unconfirmed receipt")
        answers.append(dict(roots=proof["proof_roots"], proof=result["program"],
                            compiler=proof["compiler"]["sha256"], assumptions=proof["assumptions"]))
    return dict(result, seconds=seconds, compiler=tools[0], answers=answers, tactic=checksum(tactic))


def summary(data, credits=None, *, panel=None, schema=SCHEMA, expected_tactics=None):
    plan = data["plan"]
    counts = plan["counts"]
    if panel is None:
        panel = read(PANEL)
    if expected_tactics is None:
        expected_tactics = {"before": BEFORE, "after": checksum(word.TACTICS)}
    inputs = {(r["suite"], r["task"], r["input"]): r for r in panel["inputs"]}
    check(data["schema"] == schema and plan["limit_ms"] == LIMIT
          and plan["archive"] == panel["repeat"]
          and counts["raw_unknown"] == counts["submitted"] + counts["unsubmitted"], "population")
    previous = None
    if credits is not None:
        previous = unique(credits["previous_open"], lambda r: tuple(
            r[k] for k in ("suite", "task", "input", "arm", "index")))
        inventory = sorted((k, r["kind"], r["roots"].split(), r["original_goal_sha256"],
                            r["before_identity"]) for k, r in previous.items())
        check(len(previous) == counts["submitted"] and digest(inventory) == plan["inventory"],
              "submitted inventory")
    seen, compilers = set(), set()
    targets = 0
    totals = [dict(treatment=t, verified=0, other_verified=0, seconds=0.0, open=Counter()) for t in ORDER]
    for g, trials in zip(plan["groups"], data["trials"], strict=True):
        source = inputs[tuple(g["key"][:3])]
        check(all(g[k] == source[k + "_sha256"] for k in ("main", "entry", "bind")), "frozen entry")
        check(len(trials) == len(ORDER) and any(r["triggers"] for r in g["rows"]), "empty group")
        for row in g["rows"]:
            k = (*g["key"], row["index"])
            check(k not in seen and row["roots"] and set(row["triggers"]) <= set(row["roots"])
                  and (not row["triggers"] or row["open"]), "duplicate or foreign root")
            seen.add(k)
            targets += bool(row["triggers"])
            if previous is not None and row["open"]:
                old = previous[k]
                check(old["kind"] == g["group"][1] and old["roots"].split() == row["roots"]
                      and old["original_goal_sha256"] == g["goal"]
                      and old["before_identity"] == row["identity"], "previous VC")
        programs = {}
        for total, run in zip(totals, trials, strict=True):
            t = total["treatment"]
            compilers.add(run["compiler"])
            check(run["goal"] == g["goal"] and run["manifest"] == g["manifest"]
                  and run["support"] == trials[0]["support"] and re.fullmatch("[0-9a-f]{64}", run["compiler"])
                  and run["tactic"] == expected_tactics[t]
                  and run["common"] == trials[0]["common"]
                  and programs.setdefault(t, run["program"]) == run["program"]
                  and math.isfinite(run["seconds"]) and run["seconds"] > 0, "changed treatment")
            total["seconds"] += run["seconds"]
            for row, answer in zip(g["rows"], run["answers"], strict=True):
                if "open" in answer:
                    check(set(answer) == {"open"} and answer["open"], "ambiguous result")
                    total["open"][answer["open"]] += 1
                else:
                    check(answer["roots"] == row["roots"] and answer["proof"] == run["program"]
                          and answer["compiler"] == run["compiler"], "foreign proof")
                    total["verified" if row["triggers"] else "other_verified"] += 1
        check(programs["before"] != programs["after"], "identical programs")
    check(0 < targets <= counts["submitted"] and len(compilers) <= 1, "compiler or selection")
    return dict(groups=len(plan["groups"]), targets=targets, other=len(seen) - targets, runs=totals)


def replay(plan, work, *, schema=SCHEMA, tactics=None, worker=attempt, summarize=summary):
    if tactics is None:
        tactics = {"before": baseline(), "after": word.TACTICS}
    data = dict(schema=schema, plan=plan, trials=[])
    for case, records in work:
        trials = []
        for treatment in ORDER:
            with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
                trials.append(pool.submit(worker, case, records, tactics[treatment]).result())
        data["trials"].append(trials)
    data["summary"] = summarize(data)
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    p.add_argument("--source", type=Path, help="prior repeat/final directory")
    p.add_argument("--credits", type=Path, help="optional independent previous_open inventory")
    modes = p.add_mutually_exclusive_group(required=True)
    for flag in ("plan", "run", "verify", "audit"):
        modes.add_argument("--" + flag, action="store_true")
    args = p.parse_args()
    if not args.audit:
        if not args.source:
            p.error("supply --source")
        plan, work = select(args.source.resolve())
        if args.plan:
            print(json.dumps(plan, indent=2))
            return
    if args.run:
        check(not args.evidence.exists(), "use a fresh file")
        data = replay(plan, work)
        with args.evidence.open("x") as f:
            json.dump(data, f, separators=(",", ":"))
            f.write("\n")
    else:
        data = read(args.evidence)
        if args.verify:
            check(data["plan"] == plan, "changed input or proof context")
    check(data["summary"] == summary(data, read(args.credits) if args.credits else None), "summary")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
