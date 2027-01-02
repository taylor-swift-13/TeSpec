"""Recompute the article's paired counts and join proof receipts without a compiler.

Rebuilding proof objects from the driver archives is a separate operation.
This audit checks the exported identities, group membership and denominators.
"""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark import frontier_links as links
from tools.benchmark.effect_study import check, digest, read, sha, unique

E = Path(__file__).resolve().parents[1] / "evidence"
IDENTITY = ("roots", "entry_state_sha256", "goal_sha256", "context_sha256", "query_sha256")


def panel(name):
    return E / (name + "-resumed-c-main.csv")


def check_submission_phases(links_for_calls, delta):
    """Join the replay to the original decisions on the immediately preceding run."""
    pending = unique(delta["previous_open"], lambda r: (*links.KEY(r), r["arm"], r["index"]))
    phases = Counter()
    for row in links_for_calls:
        suite, task, uid = links.KEY(row)
        prior = pending.pop((suite, task, uid, row["arm"], row["before"]["index"]))
        check(prior["original_goal_sha256"] == row["after"]["goal_sha256"]
              and prior["roots"].split() == [r["name"] for r in row["before"]["roots"]],
              "different submission")
        if row["result"] == "UNKNOWN":
            check(prior["result"] == "UNKNOWN" and "proof_phase" not in row, "missing decision")
            continue
        phase = row["proof_phase"]
        check(prior["result"] == "VALID" and prior["certificate"] == "KERNEL_CHECKED"
              and prior["proof_sha256"] == row["evidence"]["program_sha256"]
              and phase in ("initial", "slack", "credit"), "different accepted proof")
        if phase == "credit":
            ledger = delta["accounts"][suite + "/" + task][row["arm"]]
            check(any(e["phase"] == "retry" and e["id"] == uid and e["per_group_ms"] > 0
                      for e in ledger["events"]), "missing reservation")
        phases[phase] += 1
    check(not any(p["result"] != "UNKNOWN" for p in pending.values()), "unmatched new decision")
    return phases


def audit(reference, name, experiment=None):
    experiment = experiment or name + "-recheck"
    study = read(E / (experiment + ".json"))
    source = E / (reference + "-frontier.csv")
    archive = study["archive"]
    check(archive["old_frontier_sha256"] == sha(source), "frontier hash")
    front = links.csv_rows(source)
    calls = unique(study["calls"], links.KEY)
    check(calls.keys() == front.keys(), "frontier changed")
    for stage, release, when in (("old", reference, "before"), ("new", name, "after")):
        rows = links.csv_rows(panel(release))
        run = read(E / (release + ".json"))
        check(archive[stage + "_panel_sha256"] == sha(panel(release))
              and archive[stage + "_manifest_sha256"] == run["run"]["manifest_sha256"]
              and archive[stage + "_binary_sha256"] == run["versions"][1]["binary_sha256"]
              and archive[stage + "_inputs"] == len(rows), "archive identity")
        for key, item in calls.items():
            case = item[when]
            actual = rows[key]
            check(all(actual[f] == case[f] for f in (*links.HASHES, "driver"))
                  and all(actual["joint_" + k] == case[k] for k in (*links.ARMS, "paired"))
                  and item["match"] == links.agree(item["before"], item["after"]),
                  "call association")

    pending = {
        (key, arm, int(index)): roots
        for key, row in front.items() for arm in links.ARMS
        for index, roots in json.loads(row[arm + "_vc_roots"] or "{}").items()
    }
    used = set()
    for item in study["links"]:
        a, b = item["before"], item["after"]
        names = pending.pop((links.KEY(item), item["arm"], a["index"]))
        check(a["status"] == "UNKNOWN" and names == [r["name"] for r in a["roots"]],
              "pending roots")
        for obs in (a, b):
            check(obs["identity"] == digest({k: obs[k] for k in IDENTITY}), "VC identity")
        check(calls[links.KEY(item)]["match"] == "MATCHED", "unconfirmed entry")
        if item["result"] == "UNKNOWN":
            check(links.compare(a, b) == "UNKNOWN" and "recheck" not in item, "unresolved VC")
            continue
        proof = item["evidence"]
        key = digest([b["manifest_sha256"], proof["program_sha256"]])
        replay = study["rechecks"][key]
        check(links.compare(a, b) == "VALID" and item["result"] == "KERNEL_CHECKED"
              and item["recheck"] == key and proof["proof_roots"] == names
              and proof["batch_size"] == len(replay["roots"])
              and links.proof_covered(replay, proof)
              and all(replay[f] == proof[f] for f in ("compiler_sha256", "assumptions"))
              and replay["same_program"] == (replay["proof_program_sha256"] == proof["program_sha256"]),
              "proof receipt")
        used.add(key)
    check(not pending and study["rechecks"].keys() == used, "coverage")
    counts = links.summarize(study["calls"], study["links"], front)
    check(study["summary"] == counts, "summary")
    if any("proof_phase" in link for link in study["links"]):
        delta = read(E / (name + ".json"))
        if delta["baseline_sha256"] == sha(E / (reference + ".json")):
            print(experiment, "proof phases", check_submission_phases(study["links"], delta))
    with (E / (experiment + ".csv")).open(newline="") as stream:
        for row, raw in zip(csv.DictReader(stream), links.evidence_rows(study), strict=True):
            check(row == {k: "" if v is None else str(v) for k, v in raw.items()}, "proof table")
    print(experiment, counts["per_vc"], counts["by_arm"], "rechecked", counts["rechecked_vcs"])


def variations(reference, series):
    base = links.csv_rows(panel(reference))
    protocol = sha(E.parents[1] / "tools/benchmark/payload_sweep.py")
    prior = None
    for name in series:
        evidence = read(E / (name + "-payloads.json"))
        run = read(E / (name + ".json"))
        check(evidence["panel"] == sha(panel(reference)) and evidence["protocol"] == protocol
              and evidence["executor"] == run["versions"][1]["binary_sha256"], "variation protocol")
        variants = {}
        totals = Counter()
        for row in evidence["rows"]:
            task = (*row["task"].split("/"), row["input"])
            key = (*task, row["operation"])
            old = base[task]
            check(key not in variants and old["joint_paired"] == "UNKNOWN"
                  and old["joint_complete"] == "1" and row["original"] == old["main_sha256"]
                  and row["source"] == old["source_sha256"], "variation source")
            variants[key] = row["main"], row["entry"], row["cells"]
            totals[row["paired"]] += 1
        check(totals == evidence["counts"] and (prior is None or variants == prior), "variations")
        print(name, "extra drivers", totals)
        prior = variants


def report(reference, series):
    base = links.csv_rows(panel(reference))
    for name in series:
        rows = links.csv_rows(panel(name))
        check(rows.keys() == base.keys(), "different population")
        for k, row in rows.items():
            check(all(row[f] == base[k][f]
                      for f in (*links.HASHES, "driver", "external", "limits")), "different controls")
        print(name, Counter(row["joint_paired"] for row in rows.values()),
              Counter((base[k]["joint_paired"], v["joint_paired"]) for k, v in rows.items()
                      if base[k]["joint_paired"] != v["joint_paired"]))


if __name__ == "__main__":
    report("scopes", ("scopes", "links", "markers", "scheduling", "events", "signatures", "resumption"))
    variations("scopes", ("links", "markers", "scheduling", "events", "signatures"))
    for series in ("links", "scheduling", "events", "signatures"):
        audit("scopes", series)
    audit("signatures", "events", "signatures-control")
    audit("signatures", "resumption")
