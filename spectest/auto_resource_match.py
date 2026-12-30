"""Prove a frozen exact entailment by reusing its separated resources."""
from collections import defaultdict
import re

import z3

from .auto_definitions import (
    ID, RESERVED, TYPES, Branch, definitions_for, frozen_bytes, product, require,
    split_operator, typ, unparen,
)
from .certificates import strip_comments
from .core import JobError
from .rocq_predicates import _application_parts
from .heap_encoding import Unsupported


class _Sequent:
    def __init__(self, defs, visible):
        self.stack_addresses = {}
        self.defs = defs
        self.visible = visible
        self.z = z3.IntSort()
        self.l = z3.DeclareSort("FrameList")
        self.sorts = {"Z": self.z, "list Z": self.l}
        self.functions = {
            "cons": z3.Function("FrameCons", self.z, self.l, self.l),
            "app": z3.Function("FrameApp", self.l, self.l, self.l),
        }
        self.plus = z3.Function("FramePlus", self.z, self.z, self.z)
        self.nil = z3.Const("FrameNil", self.l)
        self.reserved = RESERVED | set(defs) | set(self.functions) | set(TYPES) | {"_"}

    def bind(self, header, env, guards=None):
        witnesses = []
        for group in _application_parts(header):
            require(group.startswith("(") and group.endswith(")"), "unsupported_binder")
            name, sep, annotation = unparen(group).partition(":")
            name, annotation = name.strip(), annotation.strip()
            require(sep and re.fullmatch(ID, name) and name not in env and name not in self.reserved,
                    "ambiguous_binder")
            if guards is not None and re.fullmatch(r"PreH[0-9]+", name):
                # Dropping an unsupported guard strengthens the implication.
                try:
                    guards.append(self.prop(annotation, env))
                except Unsupported:
                    pass
                env[name] = None
            else:
                sort = self.sorts[typ(annotation)]
                env[name] = z3.FreshConst(sort, name)
                witnesses.append(env[name])
        return witnesses

    def term(self, text, env):
        term = unparen(text)
        if term in env and env[term] is not None:
            return env[term]
        # Use the closed address expression from the original Coq root. It can
        # denote the same address as another symbol; never assert disequality.
        address = re.fullmatch(r'&\(\s*"([A-Za-z_]\w*)"\s*\)', term)
        if address:
            slot = address[1]
            if slot not in self.stack_addresses:
                self.stack_addresses[slot] = z3.FreshConst(self.z, "FrameStackAddress")
            return self.stack_addresses[slot]
        if term == "@nil Z":
            return self.nil
        if re.fullmatch(r"[0-9]{1,32}", term):
            return z3.Int("FrameNumeral_" + term)
        if term in {"INT_MIN", "INT_MAX", "UINT_MAX"}:
            return z3.Int("FrameConstant_" + term)
        plus = split_operator(term, " + ")
        if plus:
            # Require an unambiguous binary application of Z.add.
            require(not split_operator(plus[1], " + "), "ambiguous_sum")
            a, b = (self.term(t, env) for t in plus)
            require(a.sort() == self.z and b.sort() == self.z, "invalid_sum")
            return self.plus(a, b)
        parts = _application_parts(term)
        require(len(parts) == 3 and parts[0] in self.functions, "unsupported_ground_term")
        return self.functions[parts[0]](*(self.term(p, env) for p in parts[1:]))

    def prop(self, text, env):
        term = unparen(text)
        for op in (" <> ", " = "):
            pair = split_operator(term, op)
            if pair:
                a, b = (self.term(p, env) for p in pair)
                require(a.sort() == b.sort(), "different_term_sorts")
                return a == b if op == " = " else a != b
        raise Unsupported("unsupported_guard")

    def formula(self, text, env):
        term = unparen(text)
        if term.startswith("EX "):
            header, body = split_operator(term[3:], ",")
            require(not split_operator(body, "||"), "ambiguous_disjunction_scope")
            local = env.copy()
            witnesses = self.bind(header, local)
            branches = self.formula(body, local)
            for branch in branches:
                branch.exists.extend(witnesses)
            return branches
        for op in ("||", "&&", "**"):
            pair = split_operator(term, op, stop_at_binder=True)
            if pair:
                left, right = (self.formula(p, env) for p in pair)
                if op == "||":
                    require(len(left) + len(right) <= 32, "disjunction_budget")
                    return left + right
                return product(left, right, op)
        if term.startswith("“") and term.endswith("”"):
            return [Branch([self.prop(term[1:-1], env)], [], [], False)]
        if term == "emp":
            return [Branch([], [], [], True)]
        cell = re.fullmatch(r"(.+?)\s*#\s*(\w+)\s*\|->\s*(.+)", term)
        if cell:
            name = "#" + cell[2]
            require(cell[2] in TYPES, "unsupported_cell")
            args = [self.term(cell[i], env) for i in (1, 3)]
            sorts = [self.z, self.z]
        else:
            name, *terms = _application_parts(term)
            require(name in self.visible and name in self.defs and self.defs[name].result == "Assertion",
                    "unbound_spatial_predicate")
            args = [self.term(t, env) for t in terms]
            sorts = [self.sorts[t] for _, t in self.defs[name].args]
        require(len(args) == len(sorts) and all(a.sort() == s for a, s in zip(args, sorts)), "ill_typed_atom")
        return [Branch([], [(name, args)], [], True)]


def _inventory(cells):
    by_type = defaultdict(list)
    for name, args in cells:
        by_type[name].append(args)
    return by_type


def _multiplicity(args, group):
    return z3.Sum([z3.If(z3.And(*(a == b for a, b in zip(args, other, strict=True))),
                         1, 0) for other in group])


def _consequence(pre, post, guards, timeout_ms):
    """Test multiset equality pointwise, including aliases and repeated atoms.

    In each model, every equivalence class on the left must occur the same
    number of times on the right. Equal sizes then exclude extra classes.
    Witness scope covers the entire branch, including all pure constraints.
    """
    require(pre.exact, "unsupported_antecedent")
    owned = _inventory(pre.cells)
    choices = []
    budget = 32768
    for branch in post:
        if not branch.exact or len(pre.cells) != len(branch.cells):
            continue
        required = _inventory(branch.cells)
        if any(len(required[k]) != len(v) for k, v in owned.items()):
            continue
        constraints = list(branch.pure)
        for key, group in owned.items():
            budget -= len(group) ** 2
            require(budget >= 0, "resource_matching_budget")
            for args in group:
                constraints.append(_multiplicity(args, group) ==
                                   _multiplicity(args, required[key]))
        goal = z3.And(*constraints)
        choices.append(z3.Exists(branch.exists, goal) if branch.exists else goal)
    if not choices:
        return False
    # Left-hand existentials are fresh free constants in the refutation
    # query. An invalid implication needs only one choice of these constants.
    solver = z3.Solver()
    solver.set(timeout=timeout_ms)
    solver.add(*guards, *pre.pure, z3.Not(z3.Or(*choices)))
    return solver.check() == z3.unsat


def _prove(body, defs, visible, timeout_ms):
    require(body.startswith("forall ") and len(body) <= 32768, "unsupported_original_goal")
    header, formula = split_operator(body[7:], ",")
    lhs, rhs = split_operator(formula, "|--")
    seq = _Sequent(defs, visible)
    env, guards = {}, []
    seq.bind(header, env, guards)
    pre, = seq.formula(lhs, env)
    post = seq.formula(rhs, env)
    return _consequence(pre, post, guards, timeout_ms)


def _first_spatial_arm(body):
    """Accept a whole forall, or the first fully parenthesized arm of a printer disjunction."""
    text = body.strip()
    if text.startswith("forall "):
        return text
    pair = split_operator(text, "\\/")
    require(pair is not None and "\x00" not in text, "unsupported_original_disjunction")
    for arm in pair:
        require(arm.startswith("(") and arm.endswith(")"), "unsupported_original_disjunction")
        # Validate the *entire* enclosed arm, including quoted stack names.
        # This rejects "(A) \\/ (B) -> (C)", where proving A would be unsound.
        split_operator(arm[1:-1], "\x00")
    return pair[0][1:-1].strip()


def prove_original_resources(case, record, timeout_ms, *, allow_disjunction=False):
    """Positive-only rule for complete, exact resource inventories."""
    try:
        roots = record["vc"].get("proof_roots")
        require(record.get("check_mode") == "exact" and isinstance(roots, list) and 0 < len(roots) <= 8, "unmapped_entailment")
        defs, layout, visible = definitions_for(case)
        require(layout == record["layout"], "layout_mismatch")
        manifest = case["vc"]
        sha = manifest["immutable_sha256"]["goal"]
        source = strip_comments(frozen_bytes(manifest["files"]["goal"], sha).decode())
        for root in roots:
            require(re.fullmatch(ID, root), "invalid_root")
            match, = re.finditer(r"^Definition " + re.escape(root) + r"\s*:=\s*(.*?)\.(?=\s|$)",
                                  source, re.M | re.S)
            # Admit only earlier printer-generated definitions in the frozen goal.
            prefix = source[:match.start()].split("\nDefinition ", 1)
            if len(prefix) == 2:
                commands = re.split(r"\.(?=\s|$)", "Definition " + prefix[1])
                require(all(re.match(r"Definition\s+" + ID + r"\s*:=", c.strip())
                            for c in commands if c.strip()), "changed_goal_context")
            body = _first_spatial_arm(match[1]) if allow_disjunction else match[1]
            require(_prove(" ".join(body.split()), defs, visible, timeout_ms), "resource_match_unproved")
        return {"status": "VALID", "reason": "original_separated_resources_match",
                "proof_roots": roots, "goal_sha256": sha}
    except (Unsupported, JobError, OSError, ValueError, KeyError, TypeError, RecursionError, z3.Z3Exception):
        return None
