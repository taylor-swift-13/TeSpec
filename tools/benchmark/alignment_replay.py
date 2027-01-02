"""Replay the first positive batch on the sole regression between two fixed panels.

--audit checks the published selection and timings. With --source GUARDED_FINAL,
--verify also checks the original VC, budget, full batch and emitted searches.
--run writes fresh timings. Only --run starts Rocq. The first call primes the
dependency cache. Wall time covers prove_original_batch, without slack retries.
No trial contributes a verdict to either study.
"""
import argparse
import json
import math
import re
import sys
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from time import monotonic
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad, coq_objects, paired_entry
from tools.benchmark import next_study as study, vc_transitions as vc
from tools.benchmark.effect_study import check, digest, read, sha, unique

BASE = "unshelve aligned_guards fiber_fact"
EXTRA = f"first [solve [{BASE}] | unshelve close_aligned]"
ORDER = ("aligned", "baseline", "aligned", "aligned", "baseline")
SCHEMA = "tespec-alignment-replay/v1"


@lru_cache(maxsize=1)
def reference():
    panel, _, _ = study.published(sha(study.INTERFACES))
    delta = read(study.GUARDED)
    check(delta["baseline_sha256"] == sha(study.INTERFACES), "panel lineage")
    after = study.panel_after(panel, delta)
    pairs = list(zip(panel["inputs"], after["inputs"], strict=True))
    check(all(study.pair.key(a) == study.pair.key(b) for a, b in pairs), "changed calls")
    lost, = [b for a, b in pairs if a["repeat"]["paired"] == "PASS" and b["repeat"]["paired"] != "PASS"]
    key = study.pair.key(lost)
    (target, row), = [(k, r) for k, r in vc.reopened(delta).items() if k[:3] == key]
    suite, task, _, arm, _ = target
    check(lost["repeat"][arm] == "UNKNOWN" and row["reason"] == "batch_open_root"
          and row["before_identity"] == row["after_identity"], "changed regression")
    pending, = [r for r in delta["pending"] if (*study.pair.key(r), r["arm"]) == target[:4]]
    return dict(queries=pending["attempted"], reference_sha256=sha(study.GUARDED), calls=len(pairs), target=list(target),
                main_sha256=lost["main_sha256"], identity=row["before_identity"],
                pending=row["roots"].split(), goal_sha256=row["original_goal_sha256"],
                limit_ms=delta["accounts"][f"{suite}/{task}"][arm]["limit_ms"])


def programs(control, roots):
    """The entire control must come from one first-pass proof receipt."""
    lines = re.findall(r"(?m)^Definition checked_\d+ := .*", control)
    check(len(lines) == len(roots) and EXTRA not in control, "batch size or control")
    offered, limits = [], set()
    for i, (name, line) in enumerate(zip(roots, lines, strict=True)):
        hit = re.search(r"unfold (\w+); timeout (\d+) ", line)
        check(hit and hit[1] == name and line.startswith(f"Definition checked_{i} :"), "batch order")
        limits.add(int(hit[2]))
        if f"timeout 1 ({BASE})" in line:
            offered.append(name)
    seconds, = limits
    check(offered and control.count(BASE) == len(offered), "uncontrolled occurrence")
    hashes = {k: sha256(s.encode()).hexdigest()
              for k, s in (("baseline", control), ("aligned", control.replace(BASE, EXTRA)))}
    return dict(roots=roots, offered=offered, programs=hashes, root_s=seconds, alignment_s=1)


def select(folder):
    ref = reference()
    suite, task, name, arm, index = ref["target"]
    delta = read(study.GUARDED)
    check(sha(folder / "manifest.json") == delta["run"]["manifest_sha256"], "study manifest")
    parent = read(folder / suite / task / "report.json")
    driver = unique(parent["results"], lambda r: r["id"])[name]["driver"]
    check(sha(Path(driver["path"])) == driver["sha256"] == ref["main_sha256"], "C main")
    report = read(Path(parent["branches"][arm]["report"]))
    check(report["proof_credits"] == delta["accounts"][f"{suite}/{task}"][arm]
          and report["vc_policy"]["rocq_timeout_ms"] == ref["limit_ms"], "batch budget")
    case = unique(report["results"], lambda r: r["id"])[name]
    goal, ctx = vc.context(report["provenance"], case)
    check(goal == ref["goal_sha256"], "changed goal")
    queries = {}
    for row in case["auto_route"]["results"]:
        path = Path(row["artifact"])
        check(sha(path) == row["sha256"], "artifact")
        q = read(path)
        i = row["vc_index"]
        check(q["vc_index"] == i and i not in queries
              and vc.parent_status(case, case["vc_results"][i], row) == q["status"], "decision")
        queries[i] = q
    target = queries[index]
    check(target["status"] == "UNKNOWN" and digest([ctx, target["input"]]) == ref["identity"]
          and target["input"]["vc"]["proof_roots"] == ref["pending"], "original query")
    rows = [q["input"] for q in queries.values()]
    roots = [root for row in rows for root in row["vc"]["proof_roots"]]
    first = [q for q in queries.values() if q.get("batch_roots") == roots and "recovered_with_slack_ms" not in q]
    check(first, "missing first-pass batch")
    control = first[0]["proof_program"]
    batch = programs(control, roots)
    manifest = sha(Path(case["vc"]["manifest"]))
    check(all(q["certificate"] == "KERNEL_CHECKED" and q["proof_program"] == control
              and q["proof_program_sha256"] == batch["programs"]["baseline"]
              and q["goal_sha256"] == goal and q["manifest_sha256"] == manifest
              for q in first), "first-pass receipt")
    with patch.object(ad, "_compile_original", side_effect=StopIteration) as compile_once:
        try:
            ad.prove_original_batch(case, rows, ref["limit_ms"])
        except StopIteration:
            pass
        check(compile_once.call_count == 1 and compile_once.call_args.args[3] == control.replace(BASE, EXTRA),
              "changed production search")
    plan = dict(ref, **batch, indices=list(queries), manifest_sha256=manifest,
                compiler_sha256=first[0]["compiler"]["sha256"], assumptions=first[0]["assumptions"])
    return plan, (case, rows, ref["limit_ms"], control, roots, arm)


def run(case, rows, limit_ms, control, roots, arm):
    """Switch a single alternative before certificate construction."""
    trials = []
    search = ad.fair_search
    with coq_objects.entry_dependency_cache(), paired_entry.Admissions().arm(arm):
        for mode in ORDER:
            def controlled(*args, **kwargs):
                text = search(*args, **kwargs)
                return text if mode == "aligned" else text.replace(EXTRA, BASE)

            with patch.object(ad, "fair_search", controlled):
                start = monotonic()
                results = ad.prove_original_batch(case, rows, limit_ms)
                elapsed = round(monotonic() - start, 4)
            valid = [r for r in results if r]
            check(valid and all(r["certificate"] == "KERNEL_CHECKED" and r["batch_roots"] == roots
                  and r["proof_program"] == valid[0]["proof_program"] for r in valid),
                  "expected one audited batch")
            proof = valid[0]
            expected = control if mode == "baseline" else control.replace(BASE, EXTRA)
            check(proof["proof_program"] == expected, "uncontrolled program difference")
            compiler = proof["compiler"]
            trials.append(dict(mode=mode, program_sha256=proof["proof_program_sha256"], wall=elapsed,
                               cache=compiler["dependency_cache_hit"], compiler_sha256=compiler["sha256"],
                               assumptions=proof["assumptions"],
                               checked=[root for r in valid for root in r["proof_roots"]]))
            print(mode, len(trials[-1]["checked"]), elapsed, flush=True)
    return trials


def summary(data):
    plan, trials = data["plan"], data["trials"]
    check(data["schema"] == SCHEMA and digest([plan, trials]) == data["sha256"], "changed evidence")
    check(all(plan[k] == v for k, v in reference().items()), "regression selection")
    roots, offered, indices = plan["roots"], plan["offered"], plan["indices"]
    check(len(roots) == len(set(roots)) and len(indices) == plan["queries"]
          and indices == sorted(set(indices)) and plan["target"][-1] in indices
          and set(plan["pending"]) <= set(offered) <= set(roots)
          and offered == [r for r in roots if r in offered]
          and plan["root_s"] == ad._root_seconds(roots, (plan["limit_ms"] - 1) // 1000)
          and plan["alignment_s"] == 1, "root inventory or budget")
    check(set(plan["programs"]) == set(ORDER) and len(set(plan["programs"].values())) == 2
          and all(re.fullmatch("[a-f0-9]{64}", h) for h in
                  [*plan["programs"].values(), plan["compiler_sha256"], plan["manifest_sha256"]]),
          "script or compiler hashes")
    results = []
    for i, (mode, row) in enumerate(zip(ORDER, trials, strict=True)):
        check(row["mode"] == mode and row["cache"] is (i != 0)
              and row["program_sha256"] == plan["programs"][mode]
              and row["compiler_sha256"] == plan["compiler_sha256"]
              and row["assumptions"] == plan["assumptions"], "trial or compilation")
        checked, wall = row["checked"], row["wall"]
        check(checked == [r for r in roots if r in checked] and type(wall) in (int, float)
              and math.isfinite(wall) and wall > 0, "proof roots or time")
        results.append(dict(mode=mode, checked=len(checked), wall=wall))
    return dict(roots=len(roots), warmup=results[0], abba=results[1:])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    p.add_argument("--source", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    for name in ("audit", "verify", "run"):
        mode.add_argument("--" + name, action="store_true")
    a = p.parse_args()
    if not a.audit:
        if not a.source:
            p.error("supply --source GUARDED_FINAL")
        plan, work = select(a.source.resolve())
    if a.run:
        check(not a.evidence.exists(), "use fresh output")
        trials = run(*work)
        data = dict(schema=SCHEMA, plan=plan, trials=trials, sha256=digest([plan, trials]))
        data["summary"] = summary(data)
        with a.evidence.open("x") as out:
            json.dump(data, out, indent=2)
            out.write("\n")
    else:
        data = read(a.evidence)
        check(a.audit or data["plan"] == plan, "changed archive or production")
        check(data["summary"] == summary(data), "changed totals")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
