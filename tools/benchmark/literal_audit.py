"""Test the consistency of an imported heap resource at failed QCP entries.

Reproduce with the branches study directory, its original QCIP tree and coqc.

    python3 tools/benchmark/literal_audit.py "$STUDY" paper/evidence/literal-audit.json

Each selected VC gets two local Rocq proofs. Both depend on a QCP split
axiom outside Auto's trust policy. This experiment never supplies a proof to
the executor or edits a test result.
"""

import argparse
import json
import re
import sys
from hashlib import sha256
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.auto_decide import _audited_program
from spectest.auto_original_arm import _compile_original
from spectest.certificates import (
    ASSUMPTION_IDENTITIES,
    IDENT,
    assumption_audit_from_output,
    goal_interface,
    strip_comments,
)
from spectest.core import _runtime_coq_module
from tools.benchmark.effect_study import check, read, sha, unique
from tools.benchmark.ground_rejections import instance
from tools.benchmark.paired_admissions import ARMS, audit_job

LEDGER = ROOT / "paper/evidence/branches-rejections.json"
SL = "SimpleC.SL.SeparationLogic"
RULES = SL + ".naive_C_Rules."
RESOURCE = ("GlobalStrings", "GlobalStrings_missing", "GlobalStrings_split")

# The contradiction uses the universal domain of split. No C literal has to
# contain a NUL in its payload. The input VC remains byte-for-byte intact.
THEOREM = r"""
Module TeSpecAutoDecide.
Import SimpleC.SL.SeparationLogic.naive_C_Rules.
Definition nul := String.String (Ascii.ascii_of_N 0) EmptyString.
Lemma forbidden : ~ valid_stringLit nul.
Proof.
  intro H; change (Forall valid_char (0 :: nil)) in H.
  inversion H; subst. unfold valid_char in *. lia.
Qed.
Lemma checked_0 : forall lm, GlobalStrings lm |-- “False”.
Proof.
  intros lm m G.
  destruct (GlobalStrings_split lm nul m G) as (u & v & J & miss & VALID & _).
  exact (forbidden VALID).
Qed.
Ltac contradiction_from G :=
  lazymatch type of G with
  | GlobalStrings ?lm ?h => exact (checked_0 lm h G)
  | andp _ _ _ => let A := fresh in let B := fresh in
     destruct G as [A B]; first [contradiction_from A | contradiction_from B]
  | sepcon _ _ _ => let A := fresh in let B := fresh in
     destruct G as (? & ? & _ & A & B); first [contradiction_from A | contradiction_from B]
  end.
Lemma checked_1 : ~ ROOT.
Proof.
  unfold ROOT; intro H.
  repeat lazymatch type of H with ex _ => destruct H as [? H] end.
  apply H; intros m G. contradiction_from G.
Qed.
"""


def literal_parameter(raw, root):
    """Select a single global map reference in the actual Require definition."""
    code = strip_comments(raw.decode())
    check(goal_interface(code) == [("proof_of_" + root, root)], "entry interface")
    code = re.sub(r'"(?:[^"]|"")*"', '""', code)
    (body,) = re.findall(
        rf"\bDefinition\s+{re.escape(root)}\s*:=\s*(.*?)\.(?=\s|$)", code, re.DOTALL
    )
    names = re.findall(rf"\bGlobalStrings\s+({IDENT})\s*\)", body)
    if not names:
        return None
    (name,) = set(names)
    check(not re.search(rf"\b{re.escape(name)}\s*:", body), "locally bound map")
    return name


def imports(vc, name):
    """Require the declared map and the runtime objects recorded by the study."""
    modules = []
    for dep in vc["coq_dependencies"]:
        data = Path(dep["staged"]).read_bytes()
        check(sha256(data).hexdigest() == dep["sha256"], "import digest")
        if re.search(
            rf"\bParameter\s+{re.escape(name)}\s*:\s*string\s*->\s*(?:addr|Z)\s*\.",
            strip_comments(data.decode()),
        ):
            modules.append(dep["module"])
    check(len(modules) == 1, "unresolved or ambiguous literal map")
    runtime = unique(vc["runtime_dependencies"], lambda d: d["module"])
    check(SL in runtime and runtime[SL]["compiled_sha256"], "missing separation logic")
    return modules[0] + "." + name


def runtime_identity(qcip):
    # StringLib enters transitively through SeparationLogic. Verify that the
    # actual source corresponds to the distributed copy and record both objects.
    result = {}
    for module in (SL, "SimpleC.SL.StringLib"):
        path = _runtime_coq_module(module, qcip)
        shipped = _runtime_coq_module(module, ROOT / "runtime/qcip")
        check(path and shipped and sha(path) == sha(shipped), "runtime source")
        result[module] = {
            "source_sha256": sha(path),
            "object_sha256": sha(path.with_suffix(".vo")),
        }
    return result


def dependencies(log, parameter):
    """Audit extra assumptions locally. Auto's trusted names are unchanged."""
    name = parameter.rsplit(".", 1)[1]
    expected = {
        k.rsplit(".", 1)[-1]: v
        for k, v in ASSUMPTION_IDENTITIES.items()
        if k.startswith("CNotation.sizeof_")
    }
    expected.update({k: RULES + k for k in RESOURCE})
    _, audit = log.split("TESPEC_DECIDE_ASSUMPTIONS\n")
    proofs, *bindings = audit.split("TESPEC_LOCATE ")
    preamble, base, entry = proofs.split("TESPEC_DECIDE_ROOT ")
    check(not preamble.strip(), "unexpected proof output")
    located = unique([b.split("\n", 1) for b in bindings], lambda pair: pair[0])
    for i, block in enumerate((base, entry)):
        if i:
            check(name not in expected, "shadowed map name")
            expected[name] = parameter
        index, body = block.split("\n", 1)
        actual, extra = assumption_audit_from_output(body)
        check(
            index == str(i)
            and body.startswith("Axioms:\n")
            and body.count("Axioms:") == 1
            and actual == expected.keys()
            and not extra,
            "axiom set",
        )
    for alias, target in expected.items():
        # The library defines a second rule module with the same field names.
        # Locate prints the binding visible without qualification first.
        first, *others = located[alias][1].strip().splitlines()
        check(first == "Constant " + target, "assumption identity")
        for other in others:
            check(
                alias in RESOURCE
                and other.startswith(f"Constant {SL}.CRules.{alias} (shorter name "),
                "ambiguous assumption",
            )
    return sorted(expected.values())


def diagnose(case, key, timeout):
    vc = case["vc"]
    raw = Path(vc["files"]["goal"]).read_bytes()
    check(sha256(raw).hexdigest() == key["goal_sha256"], "entry digest")
    name = literal_parameter(raw, key["root"])
    if not name:
        return None
    parameter = imports(vc, name)
    program = _audited_program(
        THEOREM.replace("ROOT", key["root"]), [], 2, extra_names=(*RESOURCE, name)
    )
    compiler = {}
    log = _compile_original(
        vc, None, raw, program, monotonic() + timeout, compiler_evidence=compiler
    )
    return {
        **key,
        "program_sha256": sha256(program.encode()).hexdigest(),
        "assumptions": dependencies(log, parameter),
        "compiler_sha256": compiler["sha256"],
        "prelude_sha256": compiler["qcp_prelude_object_sha256"],
    }


def audit(folder, timeout=30):
    folder = folder.resolve()
    study = read(LEDGER)
    run = read(folder / "run.json")
    check(
        run["without_hints"] and run["binary_sha256"] == study["binary_sha256"], "study"
    )
    qcip = runtime = None
    hits = []
    rows = unique(study["inputs"], lambda row: (row["task"], row["input"]))
    for task in sorted({k[0] for k in rows}):
        work = folder / "fe" / task
        group = read(work / "drivers.json")
        audit_job(work, group, run["binary_sha256"], sha)
        report = read(work / "report.json")
        paths = [Path(report["branches"][a]["report"]) for a in ARMS]
        arms = [unique(read(p)["results"], lambda r: r["id"]) for p in paths]
        for (owner, name), row in rows.items():
            if owner != task:
                continue
            src = work / "inputs" / name
            check(
                sha(src / "main.c") == row["main_sha256"]
                and sha(src / "entry.json") == row["entry_sha256"],
                "driver",
            )
            point = read(src / "entry.json")
            for cases, branch in zip(arms, paths, strict=True):
                case = cases[name]
                key = instance(case, branch.parent, report["function"], point)
                check(key.items() <= row.items(), "archived entry")
                path = Path(case["vc"]["qcip_root"]).resolve()
                if qcip is None:
                    qcip, runtime = path, runtime_identity(path)
                check(path == qcip, "different QCIP")
            result = diagnose(arms[0][name], key, timeout)
            if result:
                hits.append(
                    dict(
                        result,
                        task=task,
                        input=name,
                        entry_sha256=row["entry_sha256"],
                        main_sha256=row["main_sha256"],
                    )
                )
    check(hits and runtime == runtime_identity(qcip), "no proofs or changed runtime")
    return {
        "schema": "tespec-literal-audit/v1",
        "scope": "Failed FormalEval admissions from branches, diagnostic only",
        "conclusion": "No heap satisfies GlobalStrings under the imported split axiom. Each listed original Require root is refuted under the reported assumptions.",
        "verdict_changes": 0,
        "ledger_sha256": sha(LEDGER),
        "binary_sha256": run["binary_sha256"],
        "runtime": runtime,
        "examined": len(rows),
        "affected_tasks": len({r["task"] for r in hits}),
        "affected_inputs": len(hits),
        "inputs": hits,
    }


def verify(report, current, baseline_binary):
    """Only transfer a diagnosis when both studies used the identical entry VC."""
    baseline = read(LEDGER)
    check(
        report["binary_sha256"] == baseline["binary_sha256"] == baseline_binary
        and report["ledger_sha256"] == sha(LEDGER)
        and report["examined"] == len(baseline["inputs"])
        and report["verdict_changes"] == 0,
        "diagnostic provenance",
    )
    hits = report["inputs"]
    check(
        hits and len(hits) == report["affected_inputs"]
        and len({row["task"] for row in hits}) == report["affected_tasks"],
        "diagnostic counts",
    )
    split = RULES + "GlobalStrings_split"
    check(split not in ASSUMPTION_IDENTITIES.values(), "changed trust policy")
    fields = ("main", "entry", "goal", "context", "generated_source", "binding")
    for ledger in (baseline, current):
        entries = unique(ledger["inputs"], lambda r: (r["task"], r["input"]))
        for hit in hits:
            entry = entries.pop((hit["task"], hit["input"]), None)
            check(
                entry and entry["decision"] == "UNKNOWN" and entry["root"] == hit["root"]
                and split in hit["assumptions"]
                and all(entry[f + "_sha256"] == hit[f + "_sha256"] for f in fields),
                "changed diagnostic entry",
            )
    return len(hits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    result = audit(args.study)
    args.out.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
