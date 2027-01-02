"""Export conditional diagnoses from trusted C-main reports. Never change a verdict.

Use FINAL --replay --output STUDY.json to recompile the frozen declarations.
Without --replay only structural checks and digest comparisons are performed.
--audit STUDY.json rechecks portable receipts, not the original source files.
"""

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_resource_laws as law
from tools.benchmark import statement_preflight as pre
from tools.benchmark.effect_study import check, digest, read, sha, unique

SCHEMA = "tespec-resource-law-study/v1"
LOOKUP = "TESPEC_LAW_LOOKUP"
NAME = "TESPEC_LAW_NAME "


def validate(row):
    a, heads = row["attempt"], row["heads"]
    suite, task, name, arm = row["key"]
    check(suite in ("qcp", "fe") and arm in ("inline", "modular")
          and all(s and Path(s).name == s for s in (task, name)), "invalid subject")
    pre.check_receipt(a, row["target"])
    r = a["resource_law"]
    rule, params = r["rule"], r["parameters"]
    general, local = r["universal_assumptions"], r["specialized_assumptions"]
    allowed = law.ad._ASSUMPTIONS
    check(type(a["candidate"]) is int and a["candidate"] == 0
          and a["reason"] == pre.OUTSIDE and "proof" not in a
          and row["outcome"] == ["UNKNOWN"] * 3, "admitted or changed outcome")
    check(r["schema"] == "tespec-resource-law/v1"
          and r["conclusion"] == "incompatible_under_imported_law"
          and 0 < len(heads) <= 6 and heads == sorted(set(heads) & set(a["outside"]))
          and len(params) <= len(heads) + 1 and params[-len(heads):] == heads
          and len(set(params + [rule])) == len(params) + 1
          and all(n.rsplit(".", 1)[-1] not in allowed for n in params + [rule]),
          "unbound law or parameters")
    check(general == sorted(set(general) & set(allowed.values()))
          and rule in local and local == sorted(set(local) & (allowed.keys() | set(params) | {rule})),
          "untracked or unconditional dependency")
    script = law.program(a["root"], rule, params)
    check(pre.checksum(script) == r["program_sha256"] and pre.HASH.fullmatch(r["audit_sha256"])
          and all(pre.HASH.fullmatch(row[k]) for k in ("executor_sha256", "manifest_sha256")),
          "law program or input digest")
    return script


def qualify(row, log):
    """Locate prints other suffix matches with an explicit shorter-name hint."""
    r = row["attempt"]["resource_law"]
    search, *blocks = log.split(NAME)
    candidates = list(dict.fromkeys(law.offers(search, row["heads"])))[:4]
    check((r["rule"], tuple(r["parameters"])) in candidates, "rule outside search")
    resolved = {}
    for block in blocks:
        name, output = block.split("\n", 1)
        choices = re.findall(rf"^Constant ({law.QUALIFIED})$", output, re.M)
        check(name not in resolved and len(choices) == 1 and "." in choices[0]
              and ("." + choices[0]).endswith("." + name)
              and choices[0] == law.ad._ASSUMPTIONS.get(name, choices[0]), "ambiguous assumption")
        resolved[name] = choices[0]
    check(list(resolved) == r["specialized_assumptions"], "missing assumption identity")
    return resolved


def recompile(row, manifest, raw, script):
    a = row["attempt"]
    r = a["resource_law"]

    def compile_text(text):
        compiler = {}
        log = law.ad._compile_original(manifest, None, raw, text, time.monotonic() + 20,
                                       compiler_evidence=compiler)
        check(compiler["sha256"] == a["compiler_sha256"], "different compiler")
        return log

    # Retain the exact preflight transcript before the independent lookup.
    extra = f'Goal True. idtac "{LOOKUP}". exact I. Qed.\nSet Printing Width 1000000.\n'
    extra += "".join(f"Search {n} (_ |-- _).\n" for n in row["heads"])
    extra += "".join(f'Goal True. idtac "{NAME}{n}". exact I. Qed.\nLocate {n}.\n'
                     for n in r["specialized_assumptions"])
    identity, lookup = compile_text(pre.df.program([a["root"]], {}) + extra).split(LOOKUP + "\n")
    proof = compile_text(script)
    check(pre.checksum(identity) == a["preflight"]["audit_sha256"]
          and pre.checksum(proof) == r["audit_sha256"], "changed audit transcript")
    return identity, lookup, proof


def subject(branch, case, parent, key):
    _, _, name, arm = key
    a = case["entry_match"]["attempts"][0]
    native = unique(read(Path(branch["native_report"]))["results"], lambda c: c["id"])[name]
    pair = unique(parent["results"], lambda c: c["id"])[name]
    check(all(case[k] == v for k, v in native.items()) and "proof" not in case["entry_match"]
          and not case["instance"]["complete"] and case["instance"]["entry_branch"] == 0
          and case["satisfied"] is None and pair[arm]["status"] == pair[arm]["auto_status"]
          == case["status"] == case["overall"] == "UNKNOWN"
          and case["precondition_result"] == case["test_result"] == "UNKNOWN",
          "changed native outcome or admission")
    manifest = case["vc"]
    disk = Path(manifest["manifest"])
    executor = Path(case["stdout"])
    raw = read(executor)
    result = raw["spec_test"]
    check(result["schema"] == "sac-spec-test/v1" and manifest["case_id"] == name
          and manifest == dict(read(disk), manifest=str(disk))
          and disk.parent == executor.parent / "vc" and Path(manifest["files"]["goal"]).parent == disk.parent
          and raw["fileName"] == manifest["source"] == case["generated_source"]
          and raw["functionName"] == manifest["function"] == branch["function"]
          and result["execution_strategy"] == case["execution_strategy"] == arm
          and result["overall"] == result["precondition_result"] == result["test_result"] == "UNKNOWN"
          and raw["preconditions"] == case["preconditions"] and len(case["preconditions"]) == 1
          and case["preconditions"][0]["status"] == "UNKNOWN"
          and result["instance"]["entry_branch"] == 0, "unbound native report")
    target = pre.origin(branch, case, "entry", 0)
    goal = law.frozen_bytes(manifest["files"]["goal"], target["goal"])
    root = a["root"]
    heads = law.heads(law.root_bodies(goal, [root])[root], a["outside"])
    return dict(key=key, attempt=a, target=target, heads=heads, manifest_sha256=sha(disk),
                executor_sha256=sha(executor),
                outcome=[case["entry_match"]["status"], case["status"], pair["status"]]), goal


def collect(root, replay=False):
    rows, logs, cache = [], {}, {}
    reports = 0
    for suite in ("qcp", "fe"):
        for path in sorted((root / suite).glob("*/pair-*/*/report.json")):
            arm = path.parent.name
            if arm not in ("inline", "modular"):
                continue
            reports += 1
            data = path.read_bytes()
            if b'"resource_law"' not in data:
                continue
            branch = json.loads(data)
            job = path.parents[2]
            parent = read(job / "report.json")
            check(Path(parent["branches"][arm]["report"]).resolve() == path.resolve(), "wrong pair")
            for case in branch["results"]:
                attempts = case.get("entry_match", {}).get("attempts", [])
                check(not any("resource_law" in a for a in attempts[1:]), "later proposal")
                if not attempts or "resource_law" not in attempts[0]:
                    continue
                row, raw = subject(branch, case, parent, [suite, job.name, case["id"], arm])
                script = validate(row)
                if replay:
                    a = attempts[0]
                    k = digest([row["target"], a["compiler_sha256"], a["resource_law"], a["preflight"]["audit_sha256"]])
                    if k not in cache:
                        identity, lookup, proof = recompile(row, case["vc"], raw, script)
                        logs.update({pre.checksum(t): t for t in (identity, lookup, proof)})
                        cache[k] = pre.checksum(lookup)
                    row["lookup"] = cache[k]
                rows.append(row)
    return dict(schema=SCHEMA, arm_reports=reports, records=rows, transcripts=logs if replay else None)


def audit(data):
    rows, logs = data["records"], data["transcripts"]
    check(data["schema"] == SCHEMA and data["arm_reports"] > 0, "missing study")
    keys = unique(rows, lambda r: tuple(r["key"]))
    used, rules = set(), Counter()
    for row in rows:
        validate(row)
        check(("lookup" in row) == (logs is not None), "missing or extraneous lookup")
        a = row["attempt"]
        r = a["resource_law"]
        rule = r["rule"]
        if logs is not None:
            ids = a["preflight"]["audit_sha256"], row["lookup"], r["audit_sha256"]
            used.update(ids)
            identity, lookup, proof = (logs[i] for i in ids)
            check(pre._outside(identity) == a["outside"], "preflight assumptions")
            checked = law.audit(proof, rule, r["parameters"])
            check(all(r[k] == v for k, v in checked.items()), "different proof assumptions")
            rule = qualify(row, lookup)[rule]
        rules[rule] += 1
    check(used == set(logs or {}) and all(pre.checksum(logs[i]) == i for i in used),
          "transcript integrity")
    return dict(inputs=len({k[:3] for k in keys}), arms=len(keys),
                both_arms=sum(k[-1] == "inline" and (*k[:3], "modular") in keys for k in keys),
                rules=rules, transcripts_checked=logs is not None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?")
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if bool(args.root) == bool(args.audit) or (args.audit and (args.output or args.replay)):
        parser.error("use FINAL [--output FILE] [--replay] or --audit FILE")
    data = read(args.audit) if args.audit else collect(args.root.resolve(), args.replay)
    summary = audit(data)
    if args.audit:
        check(summary == data["summary"], "changed totals")
    elif args.output:
        with args.output.open("x") as stream:
            json.dump(dict(data, summary=summary), stream, indent=2, sort_keys=True)
            stream.write("\n")
    print(json.dumps(summary, sort_keys=True))
