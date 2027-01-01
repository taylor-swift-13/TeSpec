"""Audit the second pass against the public input and unresolved-root ledgers."""
import argparse
import csv
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


def require(ok, detail):
    if not ok:
        raise ValueError(f"completion replay mismatch: {detail}")


def index(rows):
    keyed = {}
    for row in rows:
        k = row["suite"], row["task"], row["input"]
        require(k not in keyed, k)
        keyed[k] = row
    return keyed


def bottlenecks(remaining, vcs):
    """Relate each unfinished call to the entire set of its outstanding roots."""
    kinds, reasons, stages = Counter(), Counter(), Counter()
    budget = {"timeout", "group_budget_exhausted_before_start"}
    limited, one_arm = Counter(), Counter()
    sizes = []
    for key, row in index(remaining).items():
        roots = vcs.get(key, [])
        counts = Counter(vc["kind"] for vc in roots)
        published = dict(p.split("=") for p in row["submitted_by_kind"].split())
        require(counts == {kind: int(n) for kind, n in published.items()}
                and len(roots) == int(row["open_submitted"] or 0), ("submitted", key))
        stages[row["stage"]] += 1
        kinds.update(counts)
        reasons.update(vc["reason"] for vc in roots)
        if roots:
            sizes.append(len(roots))
            limited[key] = sum(vc["reason"] in budget for vc in roots)
            if row["stage"] == "proof_only" and row["inline"] == "PASS":
                require(all(vc["arm"] == "modular" for vc in roots), key)
                one_arm[key] = len(roots)
    print("Open calls by stage", dict(stages))
    print("Outstanding VCs by kind", dict(kinds), "by reason", dict(reasons))
    print("Modular proof only", len(one_arm), "calls,", sum(one_arm.values()),
          "VCs. Largest single call across both arms", max(sizes, default=0))
    print("Budget stops", sum(limited.values()), "in two largest groups",
          sum(n for _, n in limited.most_common(2)))


def check(folder, series):
    def rows(name):
        with (folder / f"{series}-{name}.csv").open(newline="") as f:
            return list(csv.DictReader(f))

    primary = index(rows("c-main"))
    result = json.loads((folder / f"{series}-completion.json").read_text())
    replay = index(result["inputs"])
    root = json.loads((folder / f"{series}.json").read_text())
    require(result["binary_sha256"] == root["binary_sha256"][-1], "binary")
    require(len(primary) == result["calls"], "population")
    jobs = {k[:2] for k in replay}
    require(len(jobs) == result["jobs"] and
            sum(k[:2] in jobs for k in primary) == result["replayed"], "jobs")
    require(Counter(r["paired"] for r in replay.values()) == result["results"], "totals")
    vcs = defaultdict(list)
    for vc in rows("reverse"):
        vcs[vc["suite"], vc["task"], vc["input"]].append(vc)
    plan = {}
    for k, row in primary.items():
        if row["paired"] != "UNKNOWN":
            continue
        if "execution_timeout_after_entry_proof" in (row["inline_reason"], row["modular_reason"]):
            plan[k] = "entry_timeout"
        elif (row["complete"] == "1" and {row["inline"], row["modular"]} == {"PASS", "UNKNOWN"}
              and len(vcs[k]) == 1):
            plan[k] = "one_remaining"
    require(plan == {k: v["cause"] for k, v in replay.items()}, "selection")
    for k, row in replay.items():
        base = primary[k]
        require(base["paired_after_schedule"] == "UNKNOWN", k)
        for field in ("main_sha256", "entry_sha256"):
            require(row[field] == base[field], (k, field))
        require(row["paired"] in ("PASS", "UNKNOWN"), k)
        if row["paired"] == "PASS":
            require(row["complete"] == 1 and row["same_entry"] is True
                    and row["inline"] == row["modular"] == "PASS", k)
        if plan[k] == "one_remaining":
            vc, = vcs[k]
            require(base[row["arm"]] == "UNKNOWN" and vc["arm"] == row["arm"]
                    and int(vc["index"]) == row["index"] and vc["before_identity"] == row["identity"], k)
            if row["paired"] == "PASS":
                require(re.fullmatch(r"[0-9a-f]{64}", row["proof_sha256"]), k)
    open_rows = rows("open")
    require(set(index(open_rows)) == {k for k, r in primary.items()
                                   if r["paired_after_schedule"] == "UNKNOWN"}, "open set")
    remaining = [r for k, r in index(open_rows).items() if replay.get(k, {}).get("paired") != "PASS"]
    bottlenecks(remaining, vcs)
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(open_rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(remaining)
    summary = Counter(replay.get(k, {}).get("paired", r["paired_after_schedule"])
                      for k, r in primary.items())
    require(summary["UNKNOWN"] == len(remaining), "remaining")
    print(dict(summary))
    return stream.getvalue().encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--series", choices=("conditions", "trails"), default="trails")
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    folder = args.data / "paper/evidence"
    content = check(folder, args.series)
    output = folder / f"{args.series}-remaining.csv"
    if args.write:
        output.write_bytes(content)
    else:
        require(output.read_bytes() == content, output)
