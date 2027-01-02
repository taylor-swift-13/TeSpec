"""Offline safety comparison. Run from the TeSpec repository root.
python3 -B tools/benchmark/safety_comparison.py --series boundaries [--details]

Keep launch failures, ordinary P/F verdicts, and checked safety stops separate.
Rows refer to case names. Distinct observations additionally collapse repeated
executed harnesses and captured states under the very same contract pair.
No C execution, Rocq compilation, absolute paths or verdict rewriting.
"""
import argparse
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import access_agreement as access, access_proof as proof, audit_replay as cn
from tools.benchmark.effect_study import check, digest, read, sha, unique
from tools.benchmark.effects_comparison import shape

PROFILES = {"cn": "original", "adapted": "compat"}
HEX = set("0123456789abcdef")


def access_receipts(folder, archive):
    """Bind the archived statements to the recorded first accesses. No coqc."""
    data = read(folder / "access.json")
    claims, subjects = {}, {}
    for name, w in sorted((data["witnesses"] | data["read_obstructions"]).items()):
        subjects[name] = claims.setdefault(proof.statement(w), len(claims))
    program = proof.statement_program(claims)
    check(archive["subjects"] == subjects and archive["assumptions"] == []
          and archive["panel_sha256"] == sha(folder / "legacy.csv")
          and archive["access_sha256"] == sha(folder / "access.json")
          and archive["theory_sha256"] == sha(proof.THEORY)
          and archive["proof_sha256"] == sha256(program.encode()).hexdigest(), "access proof input")


def subject(row, trial, pair):
    # Distinct planned addresses that give the same actual harness and normalized
    # C-main state remain separate in the raw analysis, not in the sensitivity run.
    src = [pair["pair_id"], pair["cn_function"], pair["qcp_function"],
           pair["cn_sha256"], pair["qcp_sha256"]]
    body = [row["body_sha256"], row["main_sha256"], row["entry_sha256"],
            trial["original_harness_sha256"], trial["compat_harness_sha256"],
            trial["compat_c_tokens_sha256"]]
    check(all(len(h) == 64 and set(h) <= HEX for h in src[3:] + body), "missing fingerprint")
    return digest([src, body])


def count(rows, field):
    stops = [r for r in rows if r["qcp"] == "CRASH"]
    decided = [r for r in rows if r["qcp"] in ("PASS", "FAIL")]
    matched = [r for r in stops if r["matched"]]
    return dict(calls=len(rows), groups=len({r["group"] for r in rows}),
                qcp_cn=Counter(r["qcp"] + "/" + r[field] for r in rows),
                functional_decisions=len(decided), functional_agreement=sum(r["qcp"] == r[field] for r in decided),
                functional_differences=Counter(r["pair"] for r in decided if r["qcp"] != r[field]),
                safety=Counter(r["kind"] + "/" + r[field + "_reason"] for r in stops),
                matched_first_access=Counter(r["kind"] for r in matched),
                other_cn_pass=Counter(r["kind"] for r in stops if r[field] == "PASS"),
                safety_groups=len({r["group"] for r in stops}),
                safety_origin=Counter(r["origin"] for r in stops),
                unexplained_stops=sum(r["kind"] not in ("uninitialized_read", "arithmetic_vc")
                                and not r["matched"] for r in stops))


def compare(series, details):
    folder, pub = ROOT / "benchmark/comparison" / series, ROOT / "paper/evidence"
    hashes = read(pub / f"{series}-paired-availability.json")["source_sha256"]
    check(all(hashes[f] == sha(folder / f) for f in ("legacy.csv", "legacy.json")),
          "changed published panel")
    # audit() checks both CN profiles and logs, panel joins, control inputs,
    # first operation, and the separate signed-overflow proof receipts.
    evidence = access.audit(folder, safety=pub / f"{series}-safety.json", details=True)
    access_receipts(folder, read(pub / f"{series}-access.json"))
    issues = unique(evidence["rows"], access.key)
    pairs = unique(cn.table(cn.CATALOG / "pairs.csv"), lambda x: x["pair_id"])
    check(all(sha(ROOT / pair[k + "_source"]) == pair[k + "_sha256"]
              for pair in pairs.values() for k in ("cn", "qcp")), "changed contract source")
    trials = unique(cn.table(cn.ARCHIVE / "comparison.csv"), access.key)
    legacy = unique(cn.table(folder / "legacy.csv"), access.key)
    controls = unique(read(folder / "legacy.json")["original_safety"]["rows"], access.key)
    result, rows = {}, []
    for key, row in legacy.items():
        pair, t = pairs[key[0]], trials[key]
        check(all(row[k] == pair[k] for k in ("group", "cn_function", "qcp_function")),
              "different function")
        left = shape(pair["cn_source"], pair["cn_function"])
        right = shape(pair["qcp_source"], pair["qcp_function"])
        check(row["same_code"] == str(bool(left and left == right)), "code match")
        if row["same_code"] != "True":
            continue
        check(row["capture"] == "ok" and row["inline_precondition"] == "SAT"
              and row["latest_same_entry"] == "True", "unmatched capture")
        issue = issues.get(key, {})
        if issue.get("diagnosis") == "uninitialized_read":
            ctrl = controls[key]
            check(ctrl["harness_sha256"] == t["original_harness_sha256"]
                  and ctrl["clang_sha256"] == t["clang_sha256"]
                  and "garbage value" in ctrl["warnings"], "static control")
        item = dict(subject=subject(row, t, pair), group=row["group"], origin=row["origin"],
                    pair=key[0], qcp=row["latest_paired"], kind=issue.get("diagnosis", "none"),
                    matched=issue.get("matching_access", False))
        for field, profile in PROFILES.items():
            launched = (t[profile + "_stage"] == "execute"
                        and t[profile + "_direct_call"] == t[profile + "_instrumented"] == "True")
            check(launched == (row[field] in ("PASS", "FAIL")), "unexpected launch result")
            item[field] = row[field]
            item[field + "_reason"] = row[field + "_reason"]
        rows.append(dict(item, case=key[1]))
    for field in PROFILES:
        launched = [r for r in rows if r[field] in ("PASS", "FAIL")]
        distinct = {}
        for r in launched:
            observation = {k: v for k, v in r.items() if k != "case"}
            check(distinct.setdefault(r["subject"], observation) == observation, "conflicting copies")
        result[field] = dict(not_launched=Counter(r[field] for r in rows if r[field] not in ("PASS","FAIL")),
                             raw=count(launched, field), distinct=count(list(distinct.values()), field))
    common = [r for r in rows if all(r[f] in ("PASS", "FAIL") for f in PROFILES)]
    result["both_launched"] = dict(n=len(common), profiles=Counter(
        "/".join([r["qcp"], r["cn"], r["adapted"]]) for r in common))
    if details:
        result["detail"] = [r for r in rows if r["qcp"] == "CRASH"
                            or any(r[f] in ("PASS","FAIL") and r["qcp"] != r[f] for f in PROFILES)]
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--series", default="boundaries")
    p.add_argument("--details", action="store_true")
    args = p.parse_args()
    print(json.dumps(compare(args.series, args.details), indent=2, sort_keys=True))
