"""A necessary relation on observable exits, independent of unfolding depth.

Share linear resource and shape equations with functional congruence.
Encode the finitely many values of a putative witness by integer identifiers (actual integers retain their values).
An uninterpreted function describes each rigid operator, including each
exact, value-carrying resource constructor. No injectivity, inversion,
disjointness or existence is assumed. Unknown resources have no such key.
Only UNSAT in this quotient is informative.
"""

import ast
import operator
import re

import z3

from . import auto_definitions as defs
from . import qcp_import as qcp
from .heap_encoding import CONSTANTS, Expressions, Unsupported, boolean, type_info


def _linear(term):
    """Only ground integer arithmetic and congruence survive guard projection."""
    if not z3.is_app(term) or not (z3.is_int(term) or z3.is_bool(term)):
        return False
    kind = term.decl().kind()
    if kind == z3.Z3_OP_MUL:
        if sum(not z3.is_int_value(x) for x in term.children()) > 1:
            return False
    elif kind not in {
        z3.Z3_OP_UNINTERPRETED,
        z3.Z3_OP_ANUM,
        z3.Z3_OP_TRUE,
        z3.Z3_OP_FALSE,
        z3.Z3_OP_ADD,
        z3.Z3_OP_SUB,
        z3.Z3_OP_UMINUS,
        z3.Z3_OP_ITE,
        z3.Z3_OP_AND,
        z3.Z3_OP_OR,
        z3.Z3_OP_NOT,
        z3.Z3_OP_IMPLIES,
        z3.Z3_OP_EQ,
        z3.Z3_OP_DISTINCT,
        z3.Z3_OP_LE,
        z3.Z3_OP_LT,
        z3.Z3_OP_GE,
        z3.Z3_OP_GT,
    }:
        return False
    return all(_linear(x) for x in term.children())


def guards(facts, env):
    """Forget an unsupported conjunct as a whole, including its polarity."""
    for fact in facts:
        parser = Expressions()
        try:
            term = boolean(parser.parse(fact, env))
            if not parser.variables and _linear(term):
                yield term
        except Unsupported:
            continue


class Quotient:
    def __init__(self, shared, lists, rules=None):
        self.rules = rules
        self.lists = lists
        self.functions = {}
        self.shared = {key: z3.Int("var::" + key) for key in shared}
        self.shared.update({key: z3.Int("sequence::" + key) for key in lists})

    def apply(self, tag, *args):
        key = tag, len(args)
        if key not in self.functions:
            sorts = [z3.IntSort()] * (len(args) + 1)
            self.functions[key] = z3.Function(
                "operator::" + str(len(self.functions)), *sorts
            )
        return self.functions[key](*args)

    def term(self, node, env):
        def sub(t):
            return self.term(t, env)

        if isinstance(node, ast.Constant) and type(node.value) is int:
            return z3.IntVal(node.value)
        if isinstance(node, ast.Name):
            if node.id in env:
                return env[node.id]
            if node.id in CONSTANTS:
                return z3.IntVal(CONSTANTS[node.id])
            raise Unsupported("unresolved_abstract_name")
        if isinstance(node, ast.UnaryOp) and isinstance(
            node.op, (ast.USub, ast.UAdd, ast.Invert)
        ):
            value = sub(node.operand)
            if isinstance(node.op, ast.USub):
                return -value
            if isinstance(node.op, ast.UAdd):
                return value
            return self.apply(("unary", type(node.op)), value)
        if isinstance(node, ast.BinOp):
            x, y = sub(node.left), sub(node.right)
            if isinstance(node.op, ast.Add):
                return x + y
            if isinstance(node.op, ast.Sub):
                return x - y
            if isinstance(node.op, ast.Mult) and (
                z3.is_int_value(x) or z3.is_int_value(y)
            ):
                return x * y
            return self.apply(("binary", type(node.op)), x, y)
        if isinstance(node, ast.Subscript):
            return self.apply("index", sub(node.value), sub(node.slice))
        if isinstance(node, ast.Call) and not node.keywords:
            name = ast.unparse(node.func)
            if (
                re.fullmatch(r"[a-zA-Z_]\w*(?:\.\w+)*", name)
                and name.split(".")[0] not in env
            ):
                return self.apply(("application", name), *map(sub, node.args))
        raise Unsupported("nonfirstorder_term")

    @staticmethod
    def parse(text):
        # Preserve explicit type arguments in operator identity. Only accept
        # a first-order application with this unambiguous printer syntax.
        if "__typed__" in text or not text.isascii() or re.search(r"[#'\x22]", text):
            raise Unsupported("unsupported_abstract_syntax")
        text = re.sub(r"\{([A-Za-z_]\w*)\}", r"__typed__\1", text)
        try:
            return ast.parse(text.strip(), mode="eval").body
        except (ValueError, SyntaxError, RecursionError) as exc:
            raise Unsupported("unsupported_abstract_syntax") from exc

    def length(self, symbol):
        return self.apply(("application", "Zlength__typed__Z"), symbol)

    def proposition(self, fact, env):
        # A rigid predicate denotes one truth value per argument tuple.
        # Only an entire top-level literal may contribute a constraint.
        implication = defs.split_operator(fact, " -> ")
        if implication:
            left, right = implication
            return z3.Implies(
                self.proposition(defs.unparen(left), env),
                self.proposition(defs.unparen(right), env),
            )
        negated = fact.startswith("!") and not fact.startswith("!=")
        root = self.parse(fact[1:] if negated else fact)
        if isinstance(root, ast.Compare) and len(root.ops) == 1 and not negated:
            op = {
                ast.Eq: operator.eq,
                ast.NotEq: operator.ne,
                ast.Lt: operator.lt,
                ast.LtE: operator.le,
                ast.Gt: operator.gt,
                ast.GtE: operator.ge,
            }.get(type(root.ops[0]))
            if op:
                return op(
                    self.term(root.left, env), self.term(root.comparators[0], env)
                )
        if isinstance(root, ast.Call):
            value = self.term(root, env)
            return value != 1 if negated else value == 1
        raise Unsupported("unsupported_abstract_literal")

    def atom(self, text, env, constraints):
        """Return a sufficient key for equality of the owned bytes and their count."""
        name, args = qcp.call(text)
        if name in {"store", "has_permission"} and len(args) == (
            3 if name == "store" else 2
        ):
            size = type_info(qcp.scalar_type(args[-1]), 32).size
            operands = args[:-1]
            tag = (name, args[-1])
            deterministic = name == "store"
            initialized = size if deterministic else 0
        else:
            module, _, op = name.partition(".")
            stride = self.rules.invariants.array_stride(name) if self.rules else None
            if self.rules and name in self.rules.invariants.structural:
                relation = self.rules.invariants.structural[name]
                values = [self.term(self.parse(t), env) for t in args]
                return relation.project(self, name, values, constraints)
            if (module not in qcp.ARRAYS and stride is None) or (
                op,
                len(args),
            ) not in {
                ("full", 3),
                ("full_shape", 2),
                ("undef_full", 2),
                ("seg", 4),
                ("seg_shape", 3),
                ("undef_seg", 3),
                ("missing_i", 5),
            }:
                summary = self.rules and self.rules.invariants.find(name)
                if not summary or summary.arity != len(args):
                    return None, None, 0, 0
                values = [self.term(self.parse(t), env) for t in args]
                length = 0
                if summary.parameter is not None:
                    length = self.length(values[summary.parameter])
                constraints.append(summary.constraints(values, length))
                intercept, slope = summary.lower
                lower = intercept + slope * length
                key = (
                    self.apply(("definition", name), *values) if summary.rigid else None
                )
                return key, lower if summary.affine else None, lower, lower
            size = None
            try:
                if "full" in op:
                    length = self.term(self.parse(args[1]), env)
                else:
                    i = 2 if op == "missing_i" else 1
                    length = self.term(self.parse(args[i + 1]), env) - self.term(
                        self.parse(args[i]), env
                    )
                    if i == 2:
                        length -= 1
                width = (
                    stride
                    if stride is not None
                    else type_info(qcp.ARRAYS[module], 32).size
                )
                size = width * length
                constraints.append(length >= 0)
                if op in {"full", "seg"} and module in qcp.ARRAYS:
                    try:
                        seq = self.term(self.parse(args[-1]), env)
                        constraints.append(self.length(seq) == length)
                    except Unsupported:
                        pass
            except Unsupported:
                pass
            operands = args
            deterministic = op in {"full", "seg", "missing_i"}
            tag = name
            initialized = size if size is not None and not op.startswith("undef") else 0
        if deterministic:
            try:
                return (
                    self.apply(
                        ("resource", tag),
                        *(self.term(self.parse(t), env) for t in operands),
                    ),
                    size,
                    (size if size is not None else 0),
                    initialized,
                )
            except Unsupported:
                pass
        return None, size, (size if size is not None else 0), initialized

    def branch(self, item, label, binder, result, value, heap, count, initialized):
        (part,) = qcp.assertion_parts(item["text"])
        locals_ = qcp.existential_names(part)
        if part["local"].strip() or locals_ != [d["symbol"] for d in item["exists"]]:
            raise Unsupported("unclosed_abstract_branch")
        env = self.shared.copy()
        if binder:
            env[binder["symbol"]] = z3.Int(label + "::binder::result")
        if set(locals_) & env.keys() or len(locals_) != len(set(locals_)):
            raise Unsupported("shadowed_abstract_name")
        env.update({k: z3.Int(label + "::local::" + k) for k in locals_})
        constraints = []
        if result is not None:
            try:
                constraints.append(value == self.term(self.parse(result), env))
            except Unsupported:
                pass
        facts = qcp.split_top(part["pure"], ";")
        for fact in facts:
            try:
                constraints.append(self.proposition(fact.strip(), env))
            except Unsupported:
                continue
        if self.rules is not None and not label.startswith("entry"):
            for tag, inputs, output in self.rules.dependencies(facts):
                try:
                    args = [self.term(self.parse(t), env) for t in inputs]
                    constraints.append(
                        self.term(self.parse(output), env)
                        == self.apply(("dependency", tag), *args)
                    )
                except Unsupported:
                    continue
            info = self.rules.context[-1].get("functional_dependencies", {})
            for a, b in info.get("disjoint", ()):
                for fact in facts:
                    pair = defs.split_operator(fact, " -> ")
                    if not pair:
                        continue
                    try:
                        name, args = qcp.call(defs.unparen(pair[1]))
                        if name not in (a, b) or {a, b} & env.keys():
                            continue
                        values = [self.term(self.parse(x), env) for x in args]
                        constraints.append(
                            z3.Or(
                                self.apply(("application", a), *values) != 1,
                                self.apply(("application", b), *values) != 1,
                            )
                        )
                    except Unsupported:
                        continue
        cells = []
        for text in qcp.split_top(part["spatial"], ";"):
            try:
                if "&(" in text and self.rules:
                    from .contract_library import checked_layout
                    from .contract_terms import _fields

                    checked_layout(self.rules.layout, self.rules.context[-1])
                    text = _fields(text, self.rules.layout)
                cells.append(self.atom(text, env, constraints))
            except Unsupported:
                cells.append((None, None, 0, 0))
        # Forgetting a spatial conjunct must preserve the possibility of
        # extra ownership. In particular, an opaque predicate is never emp.
        if all(c[0] is not None for c in cells):
            constraints.append(heap == self.apply("sep", *(c[0] for c in cells)))
        lower = sum(c[2] for c in cells)
        constraints.append(
            count == lower if all(c[1] is not None for c in cells) else count >= lower
        )
        constraints.extend(
            [initialized >= sum(c[3] for c in cells), initialized <= count]
        )
        return z3.And(constraints)

    def entry(self, item, before=None, label="entry"):
        """One admissible input, in the same algebra as every exit."""
        count, init = z3.Ints(label + "::bytes " + label + "::initialized")
        cond = self.branch(
            item, label, None, None, None, z3.Int(label + "::heap"), count, init
        )
        if before is not None:
            cond = z3.And(
                cond, count == len(before), init == sum(v >= 0 for v in before.values())
            )
        return cond

    def necessary(self, contract, vary, outcome, after, *, before=None, assumptions=()):
        outputs = []
        conditions = [
            self.length(self.shared[n]) == len(xs)
            for n, xs in self.lists.items()
            if xs is not None
        ]
        conditions.extend(assumptions)
        entries = []
        require = contract.get("require", [])
        if self.rules is not None:
            self.rules.entry_facts = []
        for i, item in enumerate(require):
            try:
                entries.append(self.entry(item, before, "entry" + str(i)))
                if self.rules is not None and len(require) == 1 and not item["exists"]:
                    (part,) = qcp.assertion_parts(item["text"])
                    self.rules.entry_facts = qcp.split_top(part["pure"], ";")
            except (Unsupported, ValueError, RecursionError):
                entries.append(z3.BoolVal(True))
        if entries:
            conditions.append(z3.Or(entries))
        for copy in range(2 if vary else 1):
            value, heap, count = z3.Ints(f"o{copy}::ret o{copy}::heap o{copy}::bytes")
            initialized = z3.Int(f"o{copy}::initialized")
            outputs.append((value, heap))
            branches = []
            for j, item in enumerate(contract["ensure"]):
                try:
                    branches.append(
                        self.branch(
                            item,
                            f"o{copy}b{j}",
                            contract["return_binder"],
                            contract["result"],
                            value,
                            heap,
                            count,
                            initialized,
                        )
                    )
                except (Unsupported, ValueError, RecursionError):
                    branches.append(z3.BoolVal(True))
            conditions.append(z3.Or(branches))
            if outcome.get("return") is not None:
                conditions.append(value == outcome["return"])
            if after is not None:
                conditions.append(count == len(after))
                conditions.append(initialized == sum(v >= 0 for v in after.values()))
        if vary:
            (a, x), (b, y) = outputs
            conditions.append(
                z3.Or(
                    a != b
                    if vary != "memory" and contract["return_type"] != "void"
                    else False,
                    x != y if vary != "return" else False,
                )
            )
        if self.rules is not None and hasattr(self.rules, "context"):
            self.rules.context[-1]["symbolic_constraints"] = {
                "entries": len(entries),
                "outputs": len(outputs),
                "operators": len(self.functions),
                "shared": len(self.shared),
            }
        return z3.And(conditions)
