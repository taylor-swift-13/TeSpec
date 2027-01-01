"""Swap only the native executor on the previous release's fixed loop cohort.

Run each captured arm in both orders at its *original* limit. Check the
complete spec_test receipt in each order. Replay changed receipts outside
the timer and report all changes to path conditions separately.
Timing includes serialization, excludes the Python checker and ITP.
"""
import argparse
import json
import math
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.effect_study import check, digest, read, sha
from tools.benchmark.vc_transitions import cases

PAPER = ROOT / "paper/evidence"
COHORT = PAPER / "conditions-depth.json"
ORDERS = (("before", "after"), ("after", "before"))


def points():
    entries = {}
    for row in read(COHORT)["inputs"]:
        for arm in ("inline", "modular"):
            key = (row["task"], row["input"], arm)
            check(key not in entries, key)
            entries[key] = {k: row[k] for k in
                            ("main_sha256", "entry_sha256", "original_limit", "timeout_seconds")}
    return entries


def replay(cmd, binary, timeout, *, full=False):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        argv = cmd.copy()
        argv[0] = str(binary)
        src = Path(argv[2].split("=", 1)[1])
        local = path / src.name
        local.write_bytes(src.read_bytes())
        argv[2] = "--input-file=" + str(local)
        argv[argv.index("--coq-output-dir") + 1] = str(path / "vc")
        with (path / "raw").open("wb") as stream:
            usage = resource.getrusage(resource.RUSAGE_CHILDREN)
            start = time.monotonic()
            p = subprocess.run(argv, cwd=path, stdout=stream, stderr=subprocess.PIPE, timeout=timeout)
            wall = time.monotonic() - start
            end = resource.getrusage(resource.RUSAGE_CHILDREN)
        test = read(path / "raw")["spec_test"]
        check(test.get("limit_reason") == "loop_unroll_limit" and not test["completed"],
              "changed stop")
        if full:
            return test
        return dict(wall=round(wall, 6), cpu=round(
            end.ru_utime - usage.ru_utime + end.ru_stime - usage.ru_stime, 6),
            code=p.returncode, spec_sha256=digest(test), vcs=len(test["vc_results"]))


def measure(source, before, after, timings=None):
    binaries = {"before": before.resolve(), "after": after.resolve()}
    hashes = {label: sha(path) for label, path in binaries.items()}
    check(hashes["before"] == read(source / "run.json")["binary_sha256"], "wrong baseline")
    wanted = points()
    tasks = {}
    for (suite, name, uid, arm), _, case in cases(source):
        key = (suite + "/" + name, uid, arm)
        if key not in wanted:
            continue
        cmd = case["command"]
        src = Path(case["generated_source"])
        check(key not in tasks and case["reason"] == "loop_unroll_limit"
              and cmd[2] == "--input-file=" + str(src)
              and sha(src) == case["generated_source_sha256"]
              and cmd[cmd.index("--execution-strategy") + 1] == arm
              and ("--concrete-instance" if arm == "inline" else "--concrete-entry") in cmd
              and int(cmd[cmd.index("--loop-unroll-limit") + 1]) == wanted[key]["original_limit"],
              key)
        raw = read(src.parent / "executor.json")["spec_test"]
        check(raw["limit_reason"] == case["reason"], key)
        tasks[key] = (cmd, dict(key=list(key), **wanted[key], generated_sha256=sha(src),
                                code=case["returncode"], spec_sha256=digest(raw),
                                vcs=len(raw["vc_results"]), trials=[]))
    check(tasks.keys() == wanted.keys(), "cohort coverage")
    if timings is None:
        for order in ORDERS:
            for key, (cmd, row) in sorted(tasks.items()):
                for version in order:
                    trial = replay(cmd, binaries[version], row["timeout_seconds"])
                    row["trials"].append(dict(version=version, **trial))
                print(*key, order, [t["cpu"] for t in row["trials"][-2:]], flush=True)
    else:
        # A timed run can be checked against the archive without measuring again.
        check(hashes == timings["binaries"] and len(tasks) == len(timings["rows"]), "timing run")
        for measured in timings["rows"]:
            row = tasks[tuple(measured["key"])][1]
            check(not row["trials"] and all(measured[k] == v for k, v in row.items() if k != "trials"),
                  "changed timed input")
            row["trials"] = measured["trials"]
    for key, (cmd, row) in tasks.items():
        if row["trials"][1]["spec_sha256"] == row["spec_sha256"]:
            continue
        path = Path(cmd[2].split("=", 1)[1])
        old = read(path.parent / "executor.json")["spec_test"]
        new = replay(cmd, binaries["after"], row["timeout_seconds"], full=True)
        check(digest(new) == row["trials"][1]["spec_sha256"], (key, "changing receipt"))
        row["difference"] = difference(old, new)
    check(hashes == {label: sha(path) for label, path in binaries.items()}, "changed binaries")
    return dict(binaries=hashes, rows=[row for _, row in tasks.values()])


def difference(old, new):
    # Never identify obligations by name alone. Record paths apart from the
    # goal text, roots and disposition. A changed path can change the VC.
    def view(test):
        vcs = test["vc_results"]
        events = Counter()
        for ev in test["abstraction_events"]:
            events[ev["kind"]] += ev["count"]
        return dict(spec_sha256=digest(test),
                    entry=digest(test["instance"]["initial_memory"]),
                    paths=digest([v["path"] for v in vcs]),
                    targets=digest([{k: x for k, x in v.items() if k != "path"} for v in vcs]),
                    scope=test["result_scope"], events=dict(events),
                    queries=test["branch_evaluation"])
    left, right = old["vc_results"], new["vc_results"]
    check(len(left) == len(right), "changed VC count")
    return dict(before=view(old), after=view(new),
                changed_paths=sum(l["path"] != r["path"] for l, r in zip(left, right)))


def audit(data, current):
    check(data["binaries"] == {"before": read(COHORT)["binary_sha256"], "after": current},
          "wrong binary")
    expected = points()
    result = {}
    for row in data["rows"]:
        key = tuple(row["key"])
        check(key in expected and expected.pop(key).items() <= row.items(), key)
        check(len(row["trials"]) == 4, key)
        receipts = {"before": row["spec_sha256"], "after": row["trials"][1]["spec_sha256"]}
        changed = receipts["before"] != receipts["after"]
        check(changed == ("difference" in row), (key, "missing or extra difference"))
        if changed:
            diff = row["difference"]
            a, b = diff["before"], diff["after"]
            check(all(diff[v]["spec_sha256"] == h for v, h in receipts.items())
                  and a["entry"] == b["entry"] and a["targets"] == b["targets"]
                  and 0 <= diff["changed_paths"] <= row["vcs"]
                  and (a["paths"] != b["paths"]) == bool(diff["changed_paths"]),
                  (key, "changed entry, targets or paths"))
        group = result.setdefault("changed" if changed else "identical",
                                  dict(arms=0, vcs=0, runs=[dict(cpu=0, wall=0) for _ in range(4)]))
        group["arms"] += 1
        group["vcs"] += row["vcs"]
        for i, trial in enumerate(row["trials"]):
            version = ORDERS[i // 2][i % 2]
            check(trial["version"] == version and trial["spec_sha256"] == receipts[version]
                  and all(trial[k] == row[k] for k in ("code", "vcs"))
                  and all(math.isfinite(trial[k]) and trial[k] > 0 for k in ("wall", "cpu")),
                  (key, i, "receipt mismatch"))
            for k in ("wall", "cpu"):
                group["runs"][i][k] = round(group["runs"][i][k] + trial[k], 6)
    check(not expected, "missing inputs")
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path)
    ap.add_argument("--timings", type=Path, help="recheck archived measurements")
    ap.add_argument("--before", type=Path)
    ap.add_argument("--after", type=Path)
    ap.add_argument("--record", type=Path, default=PAPER / "trails-native.json")
    args = ap.parse_args()
    if args.source:
        if not args.before or not args.after:
            ap.error("measurement requires --before and --after")
        data = measure(args.source, args.before, args.after,
                       read(args.timings) if args.timings else None)
        audit(data, sha(args.after))
        with args.record.open("x") as out:
            json.dump(data, out, indent=2)
            out.write("\n")
    data = read(args.record)
    current = sha(args.after) if args.after else read(PAPER / "trails-depth.json")["binary_sha256"]
    print(json.dumps(audit(data, current)))


if __name__ == "__main__":
    main()
