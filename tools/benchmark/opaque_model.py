"""Check whether a transfer interface alone guarantees admission.

The empty interpretation assigns False on every heap to each abstract
resource. A successful replay disproves a universal admission claim. It
does not refute the original entry and cannot affect a run's verdict.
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
from spectest.auto_decide import _audited_program, _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.certificates import ASSUMPTION_IDENTITIES, IDENT, QUALIFIED, goal_interface
from spectest.core import _coq_dependency_code, _runtime_coq_module
from spectest.predicate_imports import _normalized_commands
from tools.benchmark.effect_study import check, read, sha, unique
from tools.benchmark.ground_rejections import instance
from tools.benchmark.literal_audit import runtime_identity, verify
from tools.benchmark.paired_admissions import ARMS, audit_job

DATA = ROOT / "paper/evidence"
LIB = "SimpleC.SL.StringLib"
LAYOUT = sorted(v for k, v in ASSUMPTION_IDENTITIES.items() if k.startswith("CNotation.sizeof_"))


def interface(raw):
    """Select one flat signature of abstract predicates and transfer laws."""
    symbols = {"Parameter": [], "Axiom": []}
    for command in _normalized_commands(raw):
        if re.match(r"(?:From|Require|Import|Export) ", command):
            continue
        if not re.search(r"\b(?:Parameters?|Axioms?|Hypotheses|Hypothesis|Admitted|Conjecture)\b",
                         _coq_dependency_code(command)):
            continue
        match = re.fullmatch(rf"(Parameter|Axiom) ({IDENT})\s*:\s*(.+)", command)
        check(match, "unsupported declaration")
        kind, name, ty = match.groups()
        check(kind == "Axiom" or re.search(r"\bAssertion$", ty), "non-resource parameter")
        check(all(name not in group for group in symbols.values()), "duplicate declaration")
        symbols[kind].append(name)
    check(all(symbols.values()), "incomplete transfer interface")
    return symbols


def parameters(raw, root, resources, deps):
    """Find the task's external parameters occurring in the original entry."""
    check(goal_interface(raw.decode()) == [("proof_of_" + root, root)], "entry interface")
    prefix = rf"Definition {re.escape(root)}\s*:=\s*(.+)"
    bodies = [m[1] for c in _normalized_commands(raw) if (m := re.fullmatch(prefix, c))]
    check(len(bodies) == 1, "entry definition")
    body = _coq_dependency_code(bodies[0])
    names = set(re.findall(rf"\b{IDENT}\b", body))
    if names.isdisjoint(resources):
        return None
    found = {}
    for dep in deps:
        data = Path(dep["staged"]).read_bytes()
        check(sha256(data).hexdigest() == dep["sha256"], "import digest")
        for c in _normalized_commands(data):
            match = re.match(rf"Parameter ({IDENT})\s*:", c)
            if match and match[1] in names:
                name = match[1]
                check(name not in found and not re.search(rf"\b{name}\s*:", body),
                      "ambiguous entry parameter")
                found[name] = dep["module"] + "." + name
    return sorted(found.values())


# One elimination procedure checks each law's antecedent and the spatial
# part of each entry. A rule with no empty premise must fail the experiment.
ELIMINATE = r"""
Ltac find_empty H :=
  first [exact (False_rect _ H) |
    lazymatch type of H with
    | andp _ _ _ => let L := fresh in let R := fresh in
      destruct H as [L R]; first [find_empty L | find_empty R]
    | sepcon _ _ _ => let L := fresh in let R := fresh in
      destruct H as (? & ? & _ & L & R); first [find_empty L | find_empty R]
    end].
"""


def program(signature, root, args):
    """Let Rocq infer every arity, abstract the declarations and check conversion."""
    resources, rules = signature["Parameter"], signature["Axiom"]
    check(re.fullmatch(IDENT, root) and resources and rules
          and all(re.fullmatch(IDENT, n) for n in resources + rules)
          and all(re.fullmatch(QUALIFIED, n) for n in args), "unsafe identifier")
    variables = " ".join(f"r{i}" for i in range(len(resources)))
    params = " ".join(f"p{i}" for i in range(len(args)))
    empty = " ".join(f"absent{i}" for i in range(len(resources)))
    original = " ".join(resources + args)
    proof = ["Module TeSpecAutoDecide.",
             "Import SimpleC.SL.SeparationLogic.naive_C_Rules.", ELIMINATE]
    for i, name in enumerate(resources):
        proof += [f"Definition absent{i} : ltac:(let T := type of {name} in exact T).",
                  "Proof. repeat first [exact (“False”) | intro]. Defined."]

    def abstract(name, term, symbols):
        applied = " ".join(symbols)
        # Only the typed body of the original expression enters the new proof.
        proof.append(f"""Definition {name} := ltac:(
  let T := {term} in
  let F := eval pattern {', '.join(symbols)} in T in
  lazymatch F with ?P {applied} => exact P end).
Goal ltac:(let T := {term} in exact (({name} {applied}) = T)).
Proof. reflexivity. Qed.""")

    for i, rule in enumerate(rules):
        abstract(f"law{i}", f"type of {rule}", resources)
    laws = r" /\ ".join(f"law{i} {variables}" for i in range(len(rules)))
    proof.append(f"Definition laws {variables} := {laws}.")
    abstract("entry", f"eval unfold {root} in {root}", resources + args)
    quantify = f"forall {params}," if args else ""
    exists = f"exists {params}," if args else ""
    proof.append(f"""Goal entry {original} = {root}. Proof. reflexivity. Qed.
Lemma checked_0 : laws {empty}.
Proof.
  unfold laws; repeat apply conj; repeat (hnf; intro);
  first [match goal with H : _ |- _ => solve [find_empty H] end
        |fail 1 "no empty resource premise"].
Qed.
Lemma checked_1 : {quantify} ~ entry {empty} {params}.
Proof.
  intros {params} H. unfold entry in H.
  repeat lazymatch type of H with ex _ => destruct H as [? H] end.
  apply H. intros h P. first [find_empty P | fail 1 "entry lacks a required resource"].
Qed.
Lemma checked_2 : ~ (forall {variables}, laws {variables} -> {exists} entry {variables} {params}).
Proof.
  intro H. specialize (H {empty} checked_0).
  repeat lazymatch type of H with ex _ => destruct H as [? H] end.
  exact (checked_1 {'_ ' * len(args)}H).
Qed.
""")
    return _audited_program("\n".join(proof), [], 3)


def evidence_header(ledger, runtime):
    library = _runtime_coq_module(LIB, ROOT / "runtime/qcip")
    check(library and sha(library) == runtime[LIB]["source_sha256"], "transfer library")
    return dict(schema="tespec-opaque-model/v1", verdict_changes=0, library=LIB,
                interface=interface(library.read_bytes()), runtime=runtime,
                binary_sha256=ledger["binary_sha256"], assumptions=LAYOUT)


def replay(folder, ledger):
    """Check both captures and compile once for each shared entry VC."""
    run = read(folder / "run.json")
    check(run["without_hints"] and run["binary_sha256"] == ledger["binary_sha256"], "study")
    results = []
    header = None
    entries = unique(ledger["inputs"], lambda r: (r["task"], r["input"]))
    for (task, name), row in entries.items():
        work = folder / "fe" / task
        audit_job(work, read(work / "drivers.json"), run["binary_sha256"], sha)
        source = work / "inputs" / name
        check(sha(source / "main.c") == row["main_sha256"]
              and sha(source / "entry.json") == row["entry_sha256"], "driver")
        report = read(work / "report.json")
        for branch in ARMS:
            path = Path(report["branches"][branch]["report"])
            case = unique(read(path)["results"], lambda c: c["id"])[name]
            key = instance(case, path.parent, report["function"], read(source / "entry.json"))
            check(key.items() <= row.items(), "entry")
            vc = case["vc"]
            qcip = Path(vc["qcip_root"]).resolve()
            runtime = runtime_identity(qcip)
            if header is None:
                header = evidence_header(ledger, runtime)
            check(header["runtime"] == runtime, "runtime identities")
        signature = header["interface"]
        raw = Path(vc["files"]["goal"]).read_bytes()
        check(sha256(raw).hexdigest() == key["goal_sha256"], "goal digest")
        args = parameters(raw, key["root"], signature["Parameter"], vc["coq_dependencies"])
        if args is None:
            continue
        script = program(signature, key["root"], args)
        meta = {}
        log = _compile_original(vc, None, raw, script, monotonic() + 60, compiler_evidence=meta)
        check(_verified_assumptions(log, 3) == LAYOUT, "extra assumption")
        results.append(dict(task=task, input=name, **key, parameters=args,
                            main_sha256=row["main_sha256"], entry_sha256=row["entry_sha256"],
                            program_sha256=sha256(script.encode()).hexdigest(),
                            compiler_sha256=meta["sha256"],
                            prelude_sha256=meta["qcp_prelude_object_sha256"]))
    check(results and runtime_identity(qcip) == header["runtime"], "missing or changed runtime")
    return dict(header, inputs=results)


def audit(result, ledger):
    """Bind the evidence to the independent forbidden-key cohort and regenerate scripts."""
    prior = read(DATA / "literal-audit.json")
    verify(prior, ledger, prior["binary_sha256"])
    header = evidence_header(ledger, prior["runtime"])
    check({k: v for k, v in result.items() if k != "inputs"} == header, "audit fields")
    signature = header["interface"]
    expected = unique(prior["inputs"], lambda r: (r["task"], r["input"]))
    for row in result["inputs"]:
        other = expected.pop((row["task"], row["input"]), None)
        check(other and all(row[k] == other[k] for k in ("root", "main_sha256", "entry_sha256",
              "binding_sha256", "goal_sha256", "generated_source_sha256", "context_sha256",
              "compiler_sha256", "prelude_sha256")), "cross-study entry")
        args = sorted(x for x in other["assumptions"]
                      if x not in LAYOUT and not x.startswith("SimpleC.SL.SeparationLogic."))
        check(row["parameters"] == args, "task parameters")
        script = program(signature, row["root"], args)
        check(sha256(script.encode()).hexdigest() == row["program_sha256"], "script")
    check(not expected, "missing countermodel")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", default="conditions")
    parser.add_argument("--run", type=Path, help="recheck the staged study with Rocq")
    parser.add_argument("--out", type=Path, help="write new evidence after rechecking")
    args = parser.parse_args()
    if args.out and not args.run:
        parser.error("--out requires --run")
    ledger = read(DATA / f"{args.series}-rejections.json")
    stored = DATA / f"{args.series}-opaque.json"
    data = replay(args.run.resolve(), ledger) if args.run else read(stored)
    audit(data, ledger)
    if args.out:
        args.out.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    elif args.run:
        check(data == read(stored), "archive mismatch")
    print(len(data["inputs"]), "entries,", len(data["interface"]["Axiom"]),
          "transfer laws, layout assumptions only")
