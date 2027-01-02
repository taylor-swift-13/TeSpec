"""Recheck semantic dependencies without changing the ground test outcomes.

The optional deletion models are a separate experiment on the five-clause
QCP literal interface. They do not supply preconditions or proofs to Auto.
For integrated C captures, direct diagnoses require matching evidence in
the pair and its own arm. Projections first checked afterwards using a
sibling's suggestion are counted separately. V1 evidence stays unchanged.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from string import Template
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad, auto_resource_laws as law, auto_sensitivity as pairs
from spectest.auto_safety import PARAMETER, RULES
from spectest.certificates import assumption_audit_from_output
from tools.benchmark import extern_sensitivity as old, open_frontier as frontier
from tools.benchmark.effect_study import captured_callbacks, check, digest, read, sha, unique

STUDIES = ROOT / "paper" / "theory" / "studies"
LEGACY = "tespec-semantic-dependencies/v1"
PAIRED = "tespec-semantic-dependencies/v2"


def projection(root, rule, residual, resource, index, background):
    for name in (root, rule, resource, residual, index):
        check(re.fullmatch(law.QUALIFIED, name), "invalid symbol")
    script = Template((STUDIES / "ResourceProjection.v.in").read_text()).substitute(
        root=root, rule=rule, resource=resource, residual=residual, index=index)
    n = 5
    if background:
        # The explicit model under test, kept outside the proof search engine.
        extras = [(STUDIES / "LiteralInterface.v.in").read_text(),
                  ad._COMMON_TACTICS.split("Module TeSpecAutoDecide.")[1],
                  RULES.split("Module TeSpecAutoDecide.")[1],
                  (STUDIES / "EntryModel.v.in").read_text()]
        point = "Lemma specialization :"
        check(script.count(point) == 1, "missing specialization")
        script = script.replace(point, "\n".join([*extras, point]))
        n += 3
    return ad._audited_program(law._TACTICS, [script], n), n


def obstruction(case, record, background):
    attempt = case["entry_match"]["attempts"][0]
    root, rule = attempt["root"], record["rule"]
    check(root == case["preconditions"][0]["goal"] and ad._valid_roots([root])
          and record["conclusion"] == "incompatible_under_imported_law", "entry mismatch")
    vc = case["vc"]
    raw = law.frozen_bytes(vc["files"]["goal"], attempt["goal_sha256"])
    residual, *names = record["parameters"]
    body = law.root_bodies(raw, [root])[root]
    check(len(names) == 2 and names == law.heads(body, attempt["outside"])
          and dict(law.goal_interface(raw.decode()))["proof_of_" + root] == root, "unary resource")
    # Identifier matching proposes an orientation only. The final proof
    # applies the abstraction to the original imported law and entry.
    (resource, index), = [(x, y) for x in names for y in names if x != y
                          and re.search(rf"(?<![\w.]){re.escape(x)}\s+{re.escape(y)}(?![\w.])", body)]
    script, n = projection(root, rule, residual, resource, index, background)
    compiler = {}
    log = ad._compile_original(vc, None, raw, script, monotonic() + 30, compiler_evidence=compiler)
    accepted = ad._verified_assumptions(log, n)
    _, instance = log.split("TESPEC_CONDITIONAL_INSTANCE\n")
    deps, unexpected = assumption_audit_from_output(instance.split("TESPEC_DECIDE_ASSUMPTIONS\n")[0])
    check(compiler["sha256"] == attempt["compiler_sha256"] and rule in deps and not unexpected
          and sorted(deps) == sorted(record["specialized_assumptions"]), "changed law context")
    return dict(root=root, rule=rule, resource=resource, residual=residual, index=index,
                statements=n, goal_sha256=attempt["goal_sha256"], compiler_sha256=compiler["sha256"],
                universal_assumptions=sorted(accepted), specialized_assumptions=sorted(deps),
                program_sha256=sha256(script.encode()).hexdigest())


def uniform_control(case, ev):
    """Re-run the original zero/one probe against the exact same Section."""
    roots = sorted(ev["owners"])
    raw = pairs.frozen_goal(case, case["target_layout"])
    prefix, context = pairs.prepare(case, raw, roots)
    check(context == ev["context"], "changed context for control")
    suffix, targets = old.program(roots)
    compiler = {}
    log = ad._compile_original(case["vc"], None, prefix, suffix, monotonic() + 30,
                               compiler_evidence=compiler)
    check(compiler["sha256"] == ev["proof"]["compiler_sha256"]
          and compiler["qcp_prelude_object_sha256"] == ev["proof"]["prelude_sha256"],
          "different control setup")
    return dict(program_sha256=sha256(suffix.encode()).hexdigest(), witnesses=old.witnesses(log, targets))


def check_pair(ev, row, arm):
    expected = json.loads(row[arm + "_vc_roots"])
    owners = {k: int(i) for i, names in expected.items() for k in names}
    base = ev["constant_results"]
    check(ev["schema"] == "tespec-interpretation-pairs/v1" and owners == ev["owners"]
          and len(owners) == int(row[arm + "_pending_roots"])
          and set(base) == ev["context"]["signatures"].keys()
          and ev["context"]["signatures"] == json.loads(row[arm + "_signatures"])
          and owners.keys() == ev["alternatives"].keys()
          and ev["proof"]["goal_sha256"] == ev["context"]["prefix_sha256"]
          and ev["proof"]["assumptions"] == ([PARAMETER] if ev["disjoint_stack_words"] else []),
          "different parent roots, signatures or assumptions")
    for alt in ev["alternatives"].values():
        (name, value), = alt["change"].items()
        check(type(value) is int and value != base[name] and alt["instances"], "no single change")


def subjects(rows):
    """Reuse only a unique conjecture from siblings of the same compiled job.

    A missing diagnostic may borrow a law name, never a theorem. Even with
    identical vocabulary the recipient must elaborate and prove everything.
    """
    offers = {}
    for row in rows:
        for arm in frontier.pair.ARMS:
            if proposal := row[arm + "_resource_law"]:
                group = (*frontier.pair.key(row)[:2], arm, row[arm + "_outside"])
                offers.setdefault(group, {}).setdefault(proposal, row)
    for row in rows:
        for arm in frontier.pair.ARMS:
            if row[arm] != "UNKNOWN":
                continue
            key = frontier.pair.key(row)
            donor = row
            if not row[arm + "_resource_law"] and not row[arm + "_signatures"]:
                group = (*key[:2], arm, row[arm + "_outside"])
                if (not group[-1] or row[arm + "_reason"] != "concrete_entry_unavailable"
                        or len(offers.get(group, {})) != 1):
                    continue
                donor, = offers[group].values()
            yield (*key, arm), (row, donor)


def entry_fields(attempt):
    return {k: attempt[k] for k in ("candidate", "root", "goal_sha256", "compiler_sha256", "resource_law")}


def entry_receipt(branch, case, parent, call, key, direct):
    """Keep the original proposal distinct from any subsequent model check."""
    arm = call[key[-1]]
    attempt = case["entry_match"]["attempts"][0]
    check(call["id"] == case["id"] == key[2] and ("resource_law" in attempt) == direct
          and ("entry_evidence" in arm) == direct, "misattributed entry evidence")
    if not direct:
        return None
    check(arm["entry_evidence"] == entry_fields(attempt), "paired entry differs from original")
    subject, _ = frontier.laws.subject(branch, case, parent, list(key))
    return dict(subject=subject, paired_sha256=digest(arm["entry_evidence"]))


def check_entry(batch, key, row, direct):
    receipt = batch["entry"]
    check((receipt is not None) == direct, "missing or extra paired entry")
    if not direct:
        return
    subject = receipt["subject"]
    frontier.laws.validate(subject)
    attempt, details = subject["attempt"], batch["obstruction"]
    diagnosis = attempt["resource_law"]
    fields = ("rule", "conclusion", "specialized_assumptions")
    check(tuple(subject["key"]) == key and receipt["paired_sha256"] == digest(entry_fields(attempt))
          and all(attempt[k] == details[k] for k in ("root", "goal_sha256", "compiler_sha256"))
          and set(attempt["outside"]) <= set(row[key[-1] + "_outside"].split())
          and diagnosis["parameters"] == [details["residual"], *subject["heads"]]
          and set(subject["heads"]) == {details["resource"], details["index"]}
          and {k: diagnosis[k] for k in fields} == json.loads(row[key[-1] + "_resource_law"]),
          "different paired entry, goal or law")


def audit(data, rows):
    check(data["schema"] in (LEGACY, PAIRED), "unknown semantic schema")
    paired = data["schema"] == PAIRED
    actual = unique(data["batches"], lambda b: tuple(b["key"]))
    expected = dict(subjects(rows))
    check(expected.keys() == actual.keys(), "missing semantic diagnostics")
    counts = Counter()
    direct = set()
    for key, (row, donor) in expected.items():
        arm, batch = key[-1], actual[key]
        check(("entry" in batch) == (paired and not row[arm + "_signatures"]), "wrong entry scope")
        if row[arm + "_signatures"]:
            ev = batch["pair"]
            check_pair(ev, row, arm)
            control = batch["zero_one_probe"]
            suffix, _ = old.program(sorted(ev["owners"]))
            check(control["program_sha256"] == sha256(suffix.encode()).hexdigest()
                  and control["witnesses"].keys() <= ev["owners"].keys()
                  and all({w["holds"], w["refuted"]} == {0, 1} for w in control["witnesses"].values()),
                  "different control probes")
            counts["zero_one_roots"] += len(control["witnesses"])
            counts["sensitive_roots"] += len(ev["owners"])
            counts["sensitive_arms"] += 1
        else:
            details = batch["obstruction"]
            imported = json.loads(donor[arm + "_resource_law"])
            check(batch["proposal_input"] == donor["input"], "changed law origin")
            if donor is not row:
                counts["borrowed_proposals"] += 1
            if paired:
                check_entry(batch, key, row, donor is row)
                if donor is row:
                    direct.add(key)
            script, n = projection(*(details[k] for k in ("root", "rule", "residual", "resource", "index")),
                                   data["literal_models"])
            check(details["rule"] == imported["rule"] and details["statements"] == n
                  and details["specialized_assumptions"] == sorted(imported["specialized_assumptions"])
                  and set(details["universal_assumptions"]) <= set(ad._ASSUMPTIONS.values())
                  and sha256(script.encode()).hexdigest() == details["program_sha256"], "changed law proof")
            counts["law_arms"] += 1
    if paired:
        counts["direct_law_arms"] = len(direct)
        counts["posthoc_law_arms"] = counts["law_arms"] - len(direct)
        counts["direct_law_pairs"] = sum(
            k[-1] == "inline" and (*k[:3], "modular") in direct for k in direct)
    counts["inputs"] = len({k[:3] for k in actual})
    return dict(counts)


def replay(folder, panel, rows, background):
    observed = frontier.extract(folder, panel)
    check([{k: str(v) for k, v in row.items()} for row in observed] == rows, "changed frontier")
    meta = read(folder / "run.json")
    binary = meta["binary_sha256"]
    paired = captured_callbacks(meta)
    batches = []
    for key, (row, donor) in subjects(rows):
        suite, task, uid, arm = key
        check(row["selected"] == "False", "diagnosis requires first-run subject")
        base = folder if row["driver"] == "main" else frontier.pair.callback_folder(folder)
        _, parent, call = frontier.reports(base / suite / task, binary)[uid]
        branch = read(Path(parent["branches"][arm]["report"]))
        case = unique(branch["results"], lambda c: c["id"])[uid]
        batch = dict(key=list(key))
        if row[arm + "_signatures"]:
            ev = pairs.diagnose(case, monotonic() + 30)
            check(ev == case["interpretation_evidence"] == call[arm]["interpretation_evidence"],
                  "kernel replay disagrees with either report")
            batch["pair"] = ev
            batch["zero_one_probe"] = uniform_control(case, ev)
        else:
            if paired:
                batch["entry"] = entry_receipt(branch, case, parent, call, key, donor is row)
            record = unique(branch["results"], lambda c: c["id"])[donor["input"]]
            hint = record["entry_match"]["attempts"][0]["resource_law"]
            batch["proposal_input"] = donor["input"]
            batch["obstruction"] = obstruction(case, hint, background)
        batches.append(batch)
    return dict(schema=PAIRED if paired else LEGACY, binary_sha256=binary,
                literal_models=background, panel_sha256=sha(panel), batches=batches)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", type=Path)
    p.add_argument("frontier", type=Path)
    p.add_argument("evidence", type=Path)
    p.add_argument("--source", type=Path, help="recompile all diagnoses from raw paired reports")
    p.add_argument("--literal-models", action="store_true", help="also verify both deletion models")
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    with args.frontier.open() as f:
        rows = list(csv.DictReader(f))
    if args.source:
        data = replay(args.source.resolve(), args.panel, rows, args.literal_models)
        data.update(frontier_sha256=sha(args.frontier), summary=audit(data, rows))
        if args.write:
            args.evidence.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
        else:
            check(data == read(args.evidence), "different proof evidence")
    else:
        check(not args.write, "writing requires fresh kernel replay")
        data = read(args.evidence)
    check(data["literal_models"] == args.literal_models
          and data["panel_sha256"] == sha(args.panel) and data["frontier_sha256"] == sha(args.frontier)
          and audit(data, rows) == data["summary"], "changed semantic evidence")
    print(data["summary"])


if __name__ == "__main__":
    main()
