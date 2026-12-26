"""A necessary relation on observable exits, independent of unfolding depth.

Keep equality and functional congruence. Encode the finitely many values of a
putative witness by integer identifiers (actual integers retain their values).
An uninterpreted function describes each rigid operator, including each
exact, value-carrying resource constructor. No injectivity, inversion,
disjointness or existence is assumed. Unknown resources have no such key.
Only UNSAT in this quotient is informative.
"""

import ast
import re

import z3

from . import qcp_import as qcp
from .heap_encoding import CONSTANTS, Unsupported, type_info


class Quotient:
    def __init__(self, shared, lists):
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
            return self.apply(("unary", type(node.op)), sub(node.operand))
        if isinstance(node, ast.BinOp):
            return self.apply(
                ("binary", type(node.op)), sub(node.left), sub(node.right)
            )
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

    def atom(self, text, env):
        """Return a sufficient key for equality of the owned bytes and their count."""
        name, args = qcp.call(text)
        if name in {"store", "has_permission"} and len(args) == (
            3 if name == "store" else 2
        ):
            size = type_info(qcp.scalar_type(args[-1]), 32).size
            operands = args[:-1]
            tag = (name, args[-1])
            deterministic = name == "store"
        else:
            module, _, op = name.partition(".")
            if module not in qcp.ARRAYS or (op, len(args)) not in {
                ("full", 3),
                ("full_shape", 2),
                ("undef_full", 2),
                ("seg", 4),
                ("seg_shape", 3),
                ("undef_seg", 3),
                ("missing_i", 5),
            }:
                return None, None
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
                size = type_info(qcp.ARRAYS[module], 32).size * length
            except Unsupported:
                pass
            operands = args
            deterministic = op in {"full", "seg", "missing_i"}
            tag = name
        if deterministic:
            try:
                return self.apply(
                    ("resource", tag),
                    *(self.term(self.parse(t), env) for t in operands),
                ), size
            except Unsupported:
                pass
        return None, size

    def branch(self, item, label, binder, result, value, heap, count):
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
        for fact in qcp.split_top(part["pure"], ";"):
            try:
                root = self.parse(fact)
                if (
                    isinstance(root, ast.Compare)
                    and len(root.ops) == 1
                    and isinstance(root.ops[0], ast.Eq)
                ):
                    constraints.append(
                        self.term(root.left, env) == self.term(root.comparators[0], env)
                    )
            except Unsupported:
                continue
        cells = []
        for text in qcp.split_top(part["spatial"], ";"):
            try:
                cells.append(self.atom(text, env))
            except Unsupported:
                cells.append((None, None))
        # Forgetting a spatial conjunct must preserve the possibility of
        # extra ownership. In particular, an opaque predicate is never emp.
        if all(k is not None for k, _ in cells):
            constraints.append(heap == self.apply("sep", *(k for k, _ in cells)))
        known = sum(n for _, n in cells if n is not None)
        if all(n is not None for _, n in cells):
            constraints.append(count == known)
        else:
            constraints.append(count >= known)
        return z3.And(constraints)

    def necessary(self, contract, vary, outcome, after):
        outputs, conditions = [], []
        for copy in range(2 if vary else 1):
            value, heap, count = z3.Ints(f"o{copy}::ret o{copy}::heap o{copy}::bytes")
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
                        )
                    )
                except (Unsupported, ValueError, RecursionError):
                    branches.append(z3.BoolVal(True))
            conditions.append(z3.Or(branches))
            if outcome.get("return") is not None:
                conditions.append(value == outcome["return"])
            if after is not None:
                conditions.append(count == len(after))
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
        return z3.And(conditions)
