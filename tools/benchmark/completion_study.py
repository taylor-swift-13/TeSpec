"""Replay promising open calls once, independently of historical verdicts.

Keep the same driver, bounds, binding and proof budgets. Re-run both arms,
including sibling inputs in the same job. An isolated solved VC is never
spliced into a previous execution.
"""
import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark.automation import checked_timeout
from tools.benchmark.effect_study import check, collect, read, sha
from tools.benchmark.main_study import save, tasks, trial
from tools.benchmark.vc_transitions import cases, records


def reason(values, outstanding, confirmed_timeout):
    if values["paired"] != "UNKNOWN":
        return None
    if confirmed_timeout:
        return "entry_timeout"
    if ({values["inline"], values["modular"]} == {"PASS", "UNKNOWN"}
            and values["complete"] and values["same_entry"] and len(outstanding) == 1):
        return "one_remaining"
    return None


def plan(folder):
    meta, inputs = collect(folder)
    active = {key for key, (f, v) in inputs.items() if f["entry"] == "C" and v["paired"] == "UNKNOWN"}
    timed = set()
    pending = {}
    for key, _, case in cases(folder):
        if key[:3] not in active or case["status"] != "UNKNOWN":
            continue
        if checked_timeout(case):
            timed.add(key[:3])
        pending[key] = {i for i, r in enumerate(case.get("vc_results", [])) if r["status"] == "UNKNOWN"}

    evidence = dict(records(folder, wanted=set(pending)))
    selected = []
    for key in sorted(active):
        facts, values = inputs[key]
        owed = [(*k, i) for k, indices in pending.items() if k[:3] == key for i in indices]
        cause = reason(values, owed, key in timed)
        if not cause:
            continue
        row = dict(suite=key[0], task=key[1], input=key[2], cause=cause,
                   main_sha256=facts["main_sha256"], entry_sha256=facts["entry_sha256"])
        if cause == "one_remaining":
            root = evidence.get(owed[0])
            if not root or root["status"] != "UNKNOWN":
                continue
            row.update(arm=owed[0][3], index=owed[0][4], identity=root["identity"])
        selected.append(row)
    return meta, inputs, selected


def key(row):
    return row["suite"], row["task"], row["input"]


def summarize(before, after, selected, evidence):
    rows = []
    for row in selected:
        k = key(row)
        facts, old = before[k]
        other, new = after[k]
        check(facts == other and old["paired"] == "UNKNOWN", ("changed replay input", k))
        if old["complete"] and new["complete"]:
            check(old["outcome_sha256"] == new["outcome_sha256"], ("changed exit", k))
        result = dict(row, inline=new["inline"], modular=new["modular"], paired=new["paired"],
                      complete=new["complete"], same_entry=new["same_entry"])
        if row["cause"] == "one_remaining":
            vc = evidence.get((*k, row["arm"], row["index"]))
            if new["paired"] == "PASS":
                check(vc and vc["identity"] == row["identity"] and vc["status"] == "VALID"
                      and vc["certificate"] == "KERNEL_CHECKED" and vc["proof"], ("changed VC", k))
                result["proof_sha256"] = vc["proof"]
        if new["paired"] == "PASS":
            check(new["complete"] and new["same_entry"] and new["inline"] == new["modular"] == "PASS", k)
        rows.append(result)
    return rows


def study(args):
    original = args.source
    out = args.out
    meta, inputs, selected = plan(original)
    jobs = {"/".join(key(r)[:2]) for r in selected}
    if not args.verify:
        out.mkdir(parents=True, exist_ok=False)
        check(sha(args.binary) == meta["binary_sha256"], "executor changed")
        check(sorted(map(sha, (args.qcp, args.fe))) == sorted(meta["manifests"].values()),
              "driver manifests changed")
        save(out / "plan.json", selected)
        print("Open calls selected", len(selected), "jobs", len(jobs), flush=True)
        groups = tasks(args.qcp, args.fe, args.binary.resolve(), args.runtime.resolve(),
                       without_hints=True, callback_fallback=True)
        start = time.monotonic()
        runs = [trial(group, out=out) for group in groups if group[0] in jobs]
        duration = time.monotonic() - start
        save(out / "run.json", meta)
        save(out / "manifest.json", runs)
        save(out / "time.json", {"seconds": duration})
    check(read(out / "plan.json") == selected, "changed selection")
    new, after = collect(out)
    check(new == meta, "changed policy")
    check(set(after) == {k for k in inputs if "/".join(k[:2]) in jobs}, "incorrect replay set")
    check(all(inputs[k][0] == v[0] for k, v in after.items()), "different sibling input")
    desired = {(*key(r), r["arm"]) for r in selected if "arm" in r}
    rows = summarize(inputs, after, selected, dict(records(out, wanted=desired)))
    summary = dict(binary_sha256=meta["binary_sha256"], calls=len(inputs), jobs=len(jobs),
                   replayed=len(after), seconds=read(out / "time.json")["seconds"],
                   results=dict(Counter(r["paired"] for r in rows)), inputs=rows)
    if args.verify:
        check(read(out / "completion.json") == summary, "replay evidence mismatch")
    else:
        save(out / "completion.json", summary)
    print(json.dumps({k: v for k, v in summary.items() if k != "inputs"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--verify", action="store_true")
    for opt in ("binary", "runtime", "qcp", "fe"):
        parser.add_argument("--" + opt, type=Path)
    args = parser.parse_args()
    if not args.verify and not all([args.binary, args.runtime, args.fe, args.qcp]):
        parser.error("the run needs --binary, --runtime, --fe and --qcp")
    study(args)
