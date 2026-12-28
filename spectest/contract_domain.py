"""Check D(i) and not exists o,w. E(i,o,w), independently of the value sorts.

An omitted entry undermines universal coverage. An omitted exit prevents a
counterexample at that entry. Keeping the residuals separate is essential.
"""

import itertools
import re
from collections import Counter
from dataclasses import dataclass

import z3

from .contract_branch import checked_branch
from .heap_encoding import Unsupported


def solve(formula, output, name, budget, *, core=False):
    solver = z3.SolverFor("QF_LIA") if core else z3.Solver()
    solver.set(timeout=budget)
    solver.add(formula)
    (output / (name + ".smt2")).write_text(solver.to_smt2())
    result = solver.check()
    if result == z3.unknown:
        raise Unsupported("solver_unknown:" + solver.reason_unknown())
    return solver.model() if result == z3.sat else None


def variables(roots):
    """Free coordinates in a first-order, quantifier-free relation."""
    seen, todo, result = set(), list(roots), {}
    while todo:
        node = todo.pop()
        key = node.get_id()
        if key in seen:
            continue
        seen.add(key)
        if not z3.is_app(node):
            raise Unsupported("quantified_domain_guard")
        if node.decl().kind() == z3.Z3_OP_UNINTERPRETED:
            if node.num_args():
                raise Unsupported("opaque_domain_function")
            result[key] = node
        else:
            todo.extend(node.children())
    return result


def any_of(items):
    return z3.Or(items) if items else z3.BoolVal(False)


def project(formula, local):
    """Existential elimination, retaining any unsolved quantifiers."""
    if not local:
        return formula
    q = z3.Exists(local, formula)
    return z3.Tactic("qe-light")(q).as_expr()


def instances(formula, local):
    """Try terms already related to a witness as sufficient instantiations.

    No property of the binary predicate is assumed: substitute in the
    *entire* formula and keep only what actually satisfies the relation.
    """
    if not 1 <= len(local) <= 32:
        return []
    choices = {v.get_id(): {} for v in local}
    todo = [formula]
    seen = set()
    while todo and len(seen) < 512:
        atom = todo.pop()
        if atom.get_id() in seen:
            continue
        seen.add(atom.get_id())
        if z3.is_and(atom) or z3.is_or(atom):
            todo.extend(atom.children())
        elif atom.num_args() == 2 and z3.is_bool(atom):
            # Matching f(x) and f(t) suggests x := t, even for a
            # non-injective f. Never use the converse implication.
            pairs = [tuple(atom.children())]
            while pairs and len(seen) < 512:
                a, b = pairs.pop()
                key = (a.get_id(), b.get_id())
                if key in seen or a.eq(b):
                    continue
                seen.add(key)
                for x, term in ((a, b), (b, a)):
                    pool = choices.get(x.get_id())
                    if (
                        pool is not None
                        and term.sort() == x.sort()
                        and not choices.keys() & variables([term]).keys()
                    ):
                        pool[term.get_id()] = (0 if z3.is_eq(atom) else 1, term)
                if (
                    z3.is_eq(atom)
                    and a.decl() == b.decl()
                    and a.num_args() == b.num_args()
                ):
                    pairs.extend(zip(a.children(), b.children(), strict=True))
    options = [
        [
            (v, term)
            for _, term in sorted(
                choices[v.get_id()].values(), key=lambda pair: pair[0]
            )
        ]
        for v in local
    ]
    return [
        z3.simplify(z3.substitute(formula, *pairs))
        for pairs in itertools.islice(itertools.product(*options), 4)
    ]


@dataclass(frozen=True)
class Fiber:
    guard: z3.BoolRef
    shared: list
    exits: list
    missing: z3.BoolRef
    decode: object

    def close(self):
        # Inputs absent from Require can still occur freely in Ensure.
        fixed = variables([self.guard, *self.shared])
        exact, partial = [], []
        residual = False
        for arm in self.exits:
            local = [x for k, x in variables([arm]).items() if k not in fixed]
            projected = z3.simplify(project(arm, local))
            exact.append(projected)
            if any_quantified(projected):
                partial.extend(instances(arm, local))
                residual = True
            else:
                partial.append(projected)
        return Closed(
            self,
            list(fixed.values()),
            any_of(exact),
            any_of(partial) if residual else None,
        )


def any_quantified(formula):
    seen, todo = set(), [formula]
    while todo:
        t = todo.pop()
        if t.get_id() not in seen:
            if z3.is_quantifier(t):
                return True
            seen.add(t.get_id())
            todo.extend(t.children())
    return False


@dataclass(frozen=True)
class Closed:
    source: Fiber
    fixed: list
    exact: z3.BoolRef
    sufficient: z3.BoolRef | None

    def replay(self, model, output, budget):
        pins = [v == model.eval(v, model_completion=True) for v in self.fixed]
        entry = z3.And(self.source.guard, *pins)
        if solve(entry, output, "candidate", budget) is None:
            raise Unsupported("domain_entry_recheck_failed")
        # Reopen *every* local, including the result and permission bytes.
        # Even an approximate proposal must exclude every missing region.
        exits = z3.And(entry, z3.Or(self.source.missing, any_of(self.source.exits)))
        answer = solve(exits, output, "extensions", budget)
        if answer is None:
            return self.source.decode(model), None
        for name in ("candidate", "extensions"):
            (output / (name + ".smt2")).unlink()
        # Fix only the *exit* coordinates of an actual extension. The
        # resulting formula certifies every input that admits that output.
        fixed = {x.get_id() for x in self.fixed}
        for arm in self.source.exits:
            if z3.is_true(answer.eval(arm, model_completion=True)):
                local = [x for k, x in variables([arm]).items() if k not in fixed]
                subst = [(v, answer.eval(v, model_completion=True)) for v in local]
                return None, z3.simplify(z3.substitute(arm, *subst))
        raise Unsupported("unresolved_exit_region")


def _search(closed, entry_gap, report, output, budget):
    """A violating input, or None only if the entire input domain is covered."""
    report["quantified_entries"] = sum(c.sufficient is not None for c in closed)
    index = z3.FreshInt("slice")
    gap = z3.simplify(entry_gap)
    same = z3.is_false(gap) and all(z3.is_false(c.source.missing) for c in closed)
    # Stop learning after a finite number of refinements. Every step
    # underapproximates existence. The final query uses exact projection.
    coverage = [c.exact if c.sufficient is None else c.sufficient for c in closed]
    rounds = 3 if report["quantified_entries"] else 0
    remaining = rounds
    while True:
        possible = [
            z3.And(c.source.guard, z3.Not(covered if remaining else c.exact))
            for c, covered in zip(closed, coverage, strict=True)
        ]
        secure = [
            z3.And(index == i, p, z3.Not(c.source.missing))
            for i, (c, p) in enumerate(zip(closed, possible, strict=True))
        ]
        # With omitted entries, reserve a short search for quantified
        # counterexamples on the retained part. A timeout proves nothing.
        report["quantified_search"] = bool(rounds and not remaining)
        limit = budget
        if not remaining and rounds and not z3.is_false(gap):
            limit = min(150, budget)
            report["fallback_timeout_ms"] = limit
        model = solve(any_of(secure), output, "relation", limit)
        if model is not None:
            i = model.eval(index).as_long()
            witness, region = closed[i].replay(model, output, budget)
            if witness is not None:
                report["decision"] = "empty_fiber"
                return witness
            if not remaining:
                raise Unsupported("domain_candidate_inconclusive")
            coverage[i] = z3.Or(coverage[i], region)
            remaining -= 1
            report["refinements"] = rounds - remaining
            continue
        # UNSAT of the guarded search excludes defects only where every
        # exit was translated. The upper test drops that restriction.
        if (
            same
            or solve(z3.Or(gap, any_of(possible)), output, "coverage", budget) is None
        ):
            report["decision"] = "covered_by_terms" if remaining else "total"
            return None
        if not remaining or z3.is_true(gap):
            break
        # The guarded part is covered. Only exact projection could improve
        # the upper bound on the unguarded part.
        remaining = 0
    report["decision"] = "gap"
    raise Unsupported(
        next(iter(report.get("unresolved", [])), "incomplete_domain_projection")
    )


def check_total(fibers, entry_gap, record, output, budget):
    report = record.setdefault("bounds", {}).setdefault("relation", {})
    witness = _search([f.close() for f in fibers], entry_gap, report, output, budget)
    if witness is not None:
        record["witness"] = witness
    record.update(
        stage="complete",
        relation="ADMITTED" if witness is not None else "REJECTED",
        status="FAIL" if witness is not None else "PASS",
        reason="empty_fiber" if witness is not None else "total",
    )


def transfer(contract):
    """Match an Ensure subheap per Require arm, with no unfolding.

    Exact predicate applications preserve their meaning even for recursive
    definitions. Discarded factors need not be returned by a declaration.
    Only substitute the result at whole argument positions of spatial calls.
    No local binder, expression rewriting or alias reasoning is needed.
    """
    binder = contract["return_binder"]
    result = contract["result"]
    if contract["return_type"] != "void" and (
        not binder or result != binder["symbol"] or binder["type"] != "Z"
    ):
        return None
    choices = [None] + [
        d["symbol"]
        for d in contract["args"]
        if d["layout"] == contract["return_layout"]
    ]

    def match(pre):
        available = Counter((name, args) for _, name, args in pre.calls())
        for j, item in enumerate(contract["ensure"]):
            post = checked_branch(item)
            if post.names or set(post.facts) - set(pre.facts):
                continue
            uses = (
                len(re.findall(r"\b" + re.escape(result) + r"\b", item["text"]))
                if result
                else 0
            )
            calls = [(name, args) for _, name, args in post.calls()]
            if uses != sum(args.count(result) for _, args in calls):
                continue
            for value in choices:
                if uses and value is None:
                    continue
                requested = Counter(
                    (name, tuple(value if x == result else x for x in args))
                    for name, args in calls
                )
                if requested <= available:
                    return {"ensure_branch": j, "return_argument": value}

    try:
        certificate = []
        for item in contract["require"]:
            pre = checked_branch(item)
            if pre.names or not (proof := match(pre)):
                return None
            certificate.append(proof)
        return certificate
    except (Unsupported, ValueError):
        return None
