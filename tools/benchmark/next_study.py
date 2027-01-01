"""Compare two independent fixed-budget C-driver runs against the published panel.

Give --previous a published study's final directory and --current the new final
directory. Both require their own callbacks and final.log siblings. --verify
re-extracts raw reports. --audit checks portable evidence against the published
inputs, call outcomes and VC identities. Neither operation pools verdicts.
"""
import json
import re
import sys
from collections import Counter, defaultdict
from operator import itemgetter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import credit_study as credit, paired_repeat as pair
from tools.benchmark.effect_study import check, read, sha, unique

BASELINE = credit.EVIDENCE / "credits.json"
SNAPSHOT = credit.EVIDENCE / "snapshot.json"
SCHEMA = "tespec-paired-delta/v1"
vc_key = itemgetter(*pair.panel.KEY, "arm", "index")


def published(fingerprint=None):
    """Keep the first run for the CN join and the latest for the comparison."""
    if fingerprint is not None and fingerprint != sha(BASELINE):
        from tools.benchmark import snapshot_study

        check(fingerprint == sha(SNAPSHOT), "unknown published baseline")
        prior = read(SNAPSHOT)
        return (snapshot_study.panel_after(prior), prior,
                read(snapshot_study.BASELINE)["run"]["manifest_sha256"])
    ref, prior = read(credit.REFERENCE), read(BASELINE)
    check(prior["summary"] == credit.summarize(prior), "previous study")
    panel = dict(ref, repeat=prior["run"], inputs=credit.apply_changes(ref["inputs"], prior["changes"]))
    return panel, prior, ref["repeat"]["manifest_sha256"]


def build(previous, current):
    for a, b in ((previous, current), (previous.parent / "callbacks", current.parent / "callbacks"),
                 (previous.parent / "final.log", current.parent / "final.log")):
        check(not a.samefile(b), "need independent archives")
    manifest = sha(previous / "manifest.json")
    sources = [p for p in (BASELINE, SNAPSHOT) if read(p)["run"]["manifest_sha256"] == manifest]
    check(len(sources) == 1, "expected one published reference archive")
    baseline, = sources
    panel, prior, _ = published(sha(baseline))
    external = {pair.key(r) for r in panel["inputs"] if r["external"]}
    runs = pair.compare(credit.extract(previous), credit.extract(current), external)
    check(runs["primary"] == prior["run"], "wrong previous archive")
    check(credit.accounts(previous, panel["inputs"], panel["fixed"]["binary_sha256"])
          == (prior["accounts"], prior["reuse"]), "previous proof receipts")
    return credit.delta(previous, current, panel, runs, "repeat", SCHEMA, baseline)


def check_inventory(prior, data):
    """Recover every formerly open query, including newly opened old successes."""
    expected = {}
    for group, prefix in (("previous_open", "after"), ("current_only", "before")):
        for item in prior[group]:
            if prefix == "after" and item["result"] != "UNKNOWN":
                continue
            k = vc_key(item)
            check(k not in expected, "duplicate historical VC")
            expected[k] = (item[prefix + "_identity"], item[prefix + "_local"], item)
    forward = unique(data["previous_open"], vc_key)
    reverse = unique(data["current_only"], vc_key)
    check(forward.keys() == expected.keys(), "missing or extra historical VC")
    for k, r in forward.items():
        identity, local, old = expected[k]
        check(identity == r["before_identity"] and local == r["before_local"] and
              all(r[f] == old[f] for f in ("kind", "roots", "original_goal_sha256")),
              ("different historical VC", k))
        if k in reverse:
            other = reverse[k]
            check(r["result"] == other["result"] == "CHANGED"
                  and r["before_identity"] == other["after_identity"]
                  and r["after_identity"] == other["before_identity"], "inconsistent reverse VC")
    # Unresolved pairs may have different underlying VC inventories even
    # when every arm retains its verdict. Match kinds per input and arm.
    pending = defaultdict(Counter)
    for k, r in forward.items():
        if r["result"] == "UNKNOWN":
            pending[k[:4]][r["kind"]] += 1
    for k, r in reverse.items():
        check(r["result"] != "UNKNOWN", "duplicate current VC")
        pending[k[:4]][r["kind"]] += 1
    for r in data["pending"]:
        check(dict(pending[(*pair.key(r), r["arm"])]) == r["queries"], "per-arm open VCs")


def summarize(data, *, table=None):
    check(data["schema"] == SCHEMA and isinstance(data["baseline_sha256"], str)
          and data["comparison_sha256"] == sha(credit.COMPARISON), "published baseline")
    # New evidence contains logical IDs and digests. Fail before publication if
    # a compiler diagnostic, a file name or a host-specific path slips through.
    check(not re.search(r'"/|[a-zA-Z]:\\\\|/Users/|/home/|/private/|/tmp/|/var/folders/',
                        json.dumps(data, ensure_ascii=False)), "nonportable evidence")
    panel, prior, older = published(data["baseline_sha256"])
    check(data["run"]["manifest_sha256"] != older, "archive reused")
    check_inventory(prior, data)
    return credit.summarize_runs(data, panel, table=table)


def main():
    credit.run_cli(__doc__, ("previous", "current"), build, summarize)


if __name__ == "__main__":
    main()
