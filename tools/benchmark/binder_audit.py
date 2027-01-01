"""Screen unresolved QCP roots for unconstrained inputs in constant equalities.

--plan reads the frozen C-main archive without compiling. --run checks only
independent, single-variable pure split leaves with Rocq. --verify repeats
the source selection and --audit checks the public counts and transcripts.
A leaf counterexample says nothing about the validity of the parent root.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad
from spectest.auto_decide_negative import _closed_value, _witness_term
from spectest.auto_definitions import ID, split_operator, unparen
from spectest.certificates import strip_comments
from spectest.core import JobError, _consume_balanced
from spectest.heap_encoding import Unsupported
from tools.benchmark import declaration_footprint as df
from tools.benchmark.effect_study import check, digest, read

SCHEMA = "tespec-binder-audit/v1"
TYPES = {"Z", "bool", "list Z"}
DEFAULT = ROOT / "paper/evidence/credit-declarations.json"


def open_binders(text):
    header, body = split_operator(text, ",") or ("", "")
    check(header and body, "unsupported binders")
    binders = {}
    while header:
        expr, end = _consume_balanced(header, 0, "(", ")")
        name, typ = map(str.strip, expr.split(":", 1))
        check(re.fullmatch(ID, name) and name not in binders and
              name not in {"nil", "cons", "Z", "list", "bool", "false", "true"}, "ambiguous binder")
        typ = " ".join(unparen(typ).split())
        binders[name] = "list Z" if typ == "@list Z" else typ
        header = header[end:].strip()
    return binders, body


def equality(term, variables):
    pair = split_operator(unparen(term), " = ")
    if pair:
        name, literal = pair
        if name in variables:
            typ = variables[name]
            value = _closed_value(typ, literal)
            if value is not None:
                return name, typ, tuple(value) if typ == "list Z" else value


def unbound(body, *, pure=False, strict=False):
    """Intersect alternatives and collect only direct positive conjuncts."""
    def post(text, scope):
        text = unparen(text)
        if text.startswith("EX "):
            hidden, rest = open_binders(text[3:])
            return post(rest, {v: t for v, t in scope.items() if v not in hidden})
        if arms := split_operator(text, "||"):
            return post(arms[0], scope) & post(arms[1], scope)
        if parts := split_operator(text, "&&"):
            return post(parts[0], scope) | post(parts[1], scope)
        if re.fullmatch("“[^“”]+”", text, re.S):
            if fact := equality(text[1:-1], scope):
                return {fact}
        return set()

    try:
        body = unparen(body)
        if not pure and (arms := split_operator(body, r"\/")):
            return unbound(arms[0], strict=strict) & unbound(arms[1], strict=strict)
        if not body.startswith("forall "):
            check(not strict, "unsupported outer quantifier")
            return set()
        binders, clause = open_binders(body[7:])
        variables = {v: t for v, t in binders.items() if t in TYPES}
        if pure:
            if len(variables) != 1 or any(not re.fullmatch(r"PreH\d+", v)
                                          for v in binders.keys() - variables.keys()):
                return set()
            pre, goal = "", clause
        else:
            sides = split_operator(clause, "|--")
            if not sides:
                check(not strict, "unsupported entailment")
                return set()
            pre, goal = sides
        premises = pre + " " + " ".join(binders.values())
        free = {v: t for v, t in variables.items() if not re.search(rf"\b{v}\b", premises)}
        if pure:
            fact = equality(goal, free)
            return {fact} if fact else set()
        return post(goal, free)
    except (ValueError, Unsupported, JobError, RecursionError):
        if strict:
            raise
        return set()


def program(leaf, fact, sizes):
    check(re.fullmatch(ID + r"_split_goal_\d+", leaf), "expected a split leaf")
    _, typ, value = fact
    other = {"Z": 0 if value else 1, "list Z": [] if value else [1], "bool": not value}[typ]
    proof = f"""
Lemma checked_0 : ~ {leaf}.
Proof.
  unfold {leaf}. intro claim.
  assert (F : {_witness_term(typ, other)} = {_witness_term(typ, value)}) by
    (apply claim; try reflexivity; try lia; intros; split_index; vm_compute; easy).
  discriminate.
Qed.
"""
    return ad._audited_program(ad._COMMON_TACTICS + df.size_checks(sizes), [proof], 1,
                               extra_names=sizes)


def original_definitions(raw):
    blocks = re.findall(rf"^Definition ({ID}) :=\s*(.*?)\.$",
                        strip_comments(raw.decode()), re.M | re.S)
    definitions = dict(blocks)
    check(len(definitions) == len(blocks), "ambiguous definitions")
    return definitions


def screen(raw, module):
    definitions = original_definitions(raw)
    result = {}
    for root in module["roots"]:
        check(root in definitions and re.fullmatch(ID, root), "missing original definition " + root)
        hits = unbound(definitions[root])
        if not hits:
            continue
        leaves = {}
        for name, body in definitions.items():
            if re.fullmatch(root + r"_split_goal_\d+", name) and name not in module["roots"]:
                if facts := hits & unbound(body, pure=True):
                    (fact,) = facts
                    leaves[name] = dict(fact=fact, program=digest(program(name, fact, module["sizes"])))
        result[root] = dict(hits=sorted(hits), leaves=leaves)
    return json.loads(json.dumps(result))


def selection(source, declarations, credits):
    modules, jobs = df.selection(source, credits)
    check(modules == declarations["plan"], "changed declarations")
    plan = {g: screen(jobs[g][2], m) for g, m in modules.items()}
    return plan, jobs


def compile_leaf(job, leaf, fact, sizes):
    manifest, guard, raw = job
    evidence = {}
    try:
        log = df._compile_original(manifest, guard, raw, program(leaf, fact, sizes),
                                   time.monotonic() + df.LIMIT, compiler_evidence=evidence)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError, Unsupported, JobError) as exc:
        return dict(status="unverified", reason=type(exc).__name__)
    check(log.count(df.BEGIN) == 1, "assumption marker")
    return dict(status="compiled", compiler=evidence["sha256"], log=df.BEGIN + log.split(df.BEGIN)[1])


def summarize(data, declarations, credits, *, preview=False):
    check(data["schema"] == SCHEMA and data["reference"] == digest(declarations), "reference")
    modules = declarations["plan"]
    check(modules.keys() == data["plan"].keys(), "module inventory")
    index = df.cohort(credits)
    screened, flagged, expected = set(), set(), set()
    leaves = Counter()
    for group, roots in data["plan"].items():
        m = modules[group]
        check(roots.keys() <= set(m["roots"]), "unknown root")
        for k in map(tuple, m["keys"]):
            screened.add(k)
            if roots.keys() & set(index[k]["roots"].split()):
                flagged.add(k)
        for root, item in roots.items():
            hits = item["hits"]
            check(hits and hits == sorted(hits) and all(
                re.fullmatch(ID, v) and t in TYPES for v, t, _ in hits), "invalid matches")
            for leaf, record in item["leaves"].items():
                fact = record["fact"]
                check(re.fullmatch(root + r"_split_goal_\d+", leaf) and leaf not in m["roots"]
                      and fact in item["hits"] and record["program"] == digest(
                          program(leaf, fact, m["sizes"])), "incorrect leaf")
                key = f"{group}/{leaf}"
                expected.add(key)
                if preview:
                    continue
                check(key in data["reports"], "missing leaf")
                report = data["reports"][key]
                if report["status"] == "unverified":
                    check(report["reason"], "missing diagnostic")
                    leaves["unverified"] += 1
                    continue
                check(report["status"] == "compiled" and report["compiler"] ==
                      declarations["reports"][group]["compiler"], "compiler mismatch")
                status = df.inspect(report["log"], [leaf], m["sizes"])[leaf]["status"]
                leaves["verified" if status == "allowed" else status] += 1
    check(preview or expected == data["reports"].keys(), "leaf inventory")

    def counts(keys, roots):
        return dict(inputs=len({k[:3] for k in keys}), queries=len(keys), roots=roots)

    return dict(screened=counts(screened, sum(len(m["roots"]) for m in modules.values())),
                flagged=counts(flagged, sum(map(len, data["plan"].values()))),
                proposed_leaves=len(expected), leaves=dict(leaves))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", nargs="?", type=Path)
    p.add_argument("--declarations", type=Path, default=DEFAULT)
    p.add_argument("--source", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    for option in ("plan", "run", "verify", "audit"):
        mode.add_argument("--" + option, action="store_true")
    args = p.parse_args()
    if (not args.audit and not args.source) or (not args.plan and not args.evidence):
        p.error("supply evidence except for --plan and --source except for --audit")
    credits, decl = read(df.CREDITS), read(args.declarations)
    check(df.summarize(decl, credits) == decl["summary"], "declaration audit")
    if not args.audit:
        plan, jobs = selection(args.source.resolve(), decl, credits)
    if args.plan or args.run:
        data = dict(schema=SCHEMA, reference=digest(decl), plan=plan, reports={})
        if args.run:
            check(not args.evidence.exists(), "use new evidence path")
            for g, roots in plan.items():
                for item in roots.values():
                    for name, record in item["leaves"].items():
                        data["reports"][f"{g}/{name}"] = compile_leaf(
                            jobs[g], name, record["fact"], decl["plan"][g]["sizes"])
        data["summary"] = summarize(data, decl, credits, preview=args.plan)
        if args.run:
            with args.evidence.open("x") as out:
                json.dump(data, out, separators=(",", ":"))
                out.write("\n")
    else:
        data = read(args.evidence)
        check(args.audit or data["plan"] == plan, "changed screening")
        check(data["summary"] == summarize(data, decl, credits), "summary")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
