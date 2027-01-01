"""Compare two releases varying the executor and the witness proposal module.

--verify reconstructs both sides from the fixed-limit runs. --audit checks the
portable records. A changed original proposition has no transferable verdict.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import credit_study as credit, next_study as prev, paired_repeat as pair
from tools.benchmark.effect_study import check, digest, read, sha

SCHEMA = "tespec-snapshot-delta/v1"
BASELINE = credit.EVIDENCE / "schemes.json"


def published():
    prior = read(BASELINE)
    check(prior["baseline_sha256"] == sha(prev.BASELINE), "unexpected interval baseline")
    check(prior["summary"] == prev.summarize(prior), "previous totals")
    panel, _, _ = prev.published()
    return dict(panel, repeat=prior["run"],
                inputs=credit.apply_changes(panel["inputs"], prior["changes"])), prior


def release(folder):
    frozen = {}
    for row in (folder.parent / "frozen.sha256").read_text().splitlines():
        fingerprint, name = row.split("  ", 1)
        check(name not in frozen and re.fullmatch("[0-9a-f]{64}", fingerprint), "frozen inventory")
        frozen[name] = fingerprint
    (stamp,) = [p for p in frozen if p.endswith(".build.json")]
    binary = stamp.removesuffix(".build.json")
    data = read(Path(stamp))
    check(sha(Path(stamp)) == frozen.pop(stamp)
          and sha(Path(binary)) == frozen.pop(binary) == data["binary_sha256"]
          and data["sac_branch"] == "tespec" and data["build_type"] == "Release"
          and not data["source_dirty"] and not data["smt_source_dirty"], "executor")
    check({"spectest/auto_interval_views.py", "tools/benchmark/main_study.py"} <= frozen.keys(),
          "incomplete frontend")
    build = {k: data[k] for k in ("binary_sha256", "sac_revision", "smt_revision")}
    build["proposals_sha256"] = frozen.pop("spectest/auto_root_witnesses.py")
    return build, digest(frozen)


def check_pair(releases, binary):
    a, b = releases
    for stamp in (a, b):
        check(set(stamp) == {"binary_sha256", "sac_revision", "smt_revision", "proposals_sha256"}
              and re.fullmatch("[0-9a-f]{64}", stamp["proposals_sha256"])
              and re.fullmatch("[0-9a-f]{64}", stamp["binary_sha256"])
              and all(re.fullmatch("[0-9a-f]{40}", stamp[k]) for k in ("sac_revision", "smt_revision")),
              "malformed release")
    check(a["binary_sha256"] == binary != b["binary_sha256"]
          and a["sac_revision"] != b["sac_revision"]
          and a["proposals_sha256"] != b["proposals_sha256"]
          and a["smt_revision"] == b["smt_revision"], "release pair")
    return a["binary_sha256"], b["binary_sha256"]


def build(previous, current):
    panel, prior = published()
    old, before = release(previous)
    new, after = release(current)
    check(before == after, "frontend or protocol changed")
    releases = [old, new]
    executors = check_pair(releases, panel["fixed"]["binary_sha256"])
    external = {pair.key(r) for r in panel["inputs"] if r["external"]}
    runs = pair.compare(credit.extract(previous), credit.extract(current), external,
                        executor_pair=executors)
    check(runs["primary"] == prior["run"]
          and credit.accounts(previous, panel["inputs"], executors[0])
          == (prior["accounts"], prior["reuse"]), "previous archive")
    controls = dict(panel["fixed"], binary_sha256=executors[1])
    data = credit.delta(previous, current, dict(panel, fixed=controls),
                        runs, "repeat", SCHEMA, BASELINE)
    return dict(data, releases=releases, controls_sha256=before)


def summarize(data, *, table=None):
    check(data["schema"] == SCHEMA and data["baseline_sha256"] == sha(BASELINE)
          and data["comparison_sha256"] == sha(credit.COMPARISON)
          and re.fullmatch("[0-9a-f]{64}", data["controls_sha256"]), "snapshot baseline")
    check(not re.search(r'"/|[a-zA-Z]:\\\\|/Users/|/home/|/private/|/tmp/|/var/folders/',
                        json.dumps(data, ensure_ascii=False)), "nonportable evidence")
    panel, prior = published()
    check_pair(data["releases"], panel["fixed"]["binary_sha256"])
    prev.check_inventory(prior, data)
    return credit.summarize_runs(data, panel, table=table)


def panel_after(data):
    check(data["summary"] == summarize(data), "snapshot totals")
    panel, _ = published()
    return dict(panel, repeat=data["run"],
                fixed=dict(panel["fixed"], binary_sha256=data["releases"][1]["binary_sha256"]),
                inputs=credit.apply_changes(panel["inputs"], data["changes"]))


if __name__ == "__main__":
    credit.run_cli(__doc__, ("previous", "current"), build, summarize)
