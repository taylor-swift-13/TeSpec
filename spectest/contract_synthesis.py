"""Sufficient conditions for a legal exit on every input of an entry arm.

Witnesses are mathematical expressions over the original entry, never over
one finite specialization.  Each spatial factor consumes a distinct input
factor.  If any premise is unproved we keep the original projection query.
"""

import ast
import re

import z3

from . import contract_order as order
from . import qcp_import as qcp
from .auto_definitions import ID, require
from .contract_branch import checked_branch, parse_branch
from .contract_quotient import Quotient
from .heap_encoding import type_info


def _dependencies(rules, facts):
    rules.dependencies(facts)
    return rules.context[-1].get("functional_dependencies", {})


def _bag(info, calls, names, values):
    for fn, args in calls:
        if fn in info.get("multiset", ()) and len(args) == 2:
            a, b = args
            if b in values:
                a, b = b, a
            if a in values and b in names:
                return a, b
    return None


def permutation(rules, post, names, values):
    """A non-strict adjacent fold is satisfied by sorting any finite bag."""
    info = _dependencies(rules, post.facts)
    calls = list(order._calls(post.facts))
    if len(calls) != len(post.facts):
        return None
    pair = _bag(info, calls, names, values)
    if not pair:
        return None
    source, target = pair
    directions = set()
    for fn, args in calls:
        if fn in info["multiset"] and set(args) == {source, target} and len(args) == 2:
            continue
        direction = info["order"].get(fn)
        if args != (target,) or direction not in ("<=", ">="):
            return None
        directions.add(direction)
    if len(directions) > 1:
        return None
    return {
        "source": source,
        "target": target,
        "order": next(iter(directions), "identity"),
    }


# Missing syntax, providers or proof premises mean no certificate. These
# failures must never invalidate the previously constructed lower relation.
_DECLINE = (ValueError, KeyError, IndexError, OSError, RecursionError, z3.Z3Exception)


def _mentions(symbols, text):
    return set(re.findall(ID, text)) & set(symbols)


def _symbols(group):
    return {d["symbol"] for d in group}


class Arm:
    """One original Require, independent of the chosen finite entry model."""

    def __init__(self, contract, rules, pre):
        from .contract_query import _range

        self.contract = contract
        self.rules = rules
        self.pre = pre
        self.result = contract["result"]
        self.args = {d["symbol"]: d["layout"] for d in contract["args"]}
        self.shared = _symbols(
            contract["args"] + contract["with"] + contract.get("globals", [])
        )
        self.sorts = {
            d["symbol"]: m[1]
            for d in contract["with"]
            if (m := re.fullmatch(r"list\((" + ID + r")\)", "".join(d["type"].split())))
        }
        self.lists = {
            d["symbol"]
            for d in contract["with"]
            if "".join(d["type"].split()) == "list(Z)"
        }
        self.scalar = _symbols(
            [d for d in contract["args"] + contract["with"] if d["type"] == "Z"]
        )
        self.env = {k: z3.Int("param::" + k) for k in self.scalar}
        self.guards = [
            _range(self.env[a], layout, 32)
            for a, layout in self.args.items()
            if layout["kind"] != "struct"
        ]
        self.lengths = {k: z3.Int("length::" + k) for k in self.sorts}
        self.guards.extend(x >= 0 for x in self.lengths.values())
        # Every value read from a typed store is representable, even
        # when other parts of the input have local existential witnesses.
        for _, op, args in pre.calls():
            if op == "store" and len(args) == 3 and args[1] in self.env:
                try:
                    ty = type_info(qcp.scalar_type(args[-1]), 32)
                except _DECLINE:
                    continue
                v = self.env[args[1]]
                self.guards.extend([v >= ty.lower, v <= ty.upper])
        self._product = None
        self._tried = False
        if not pre.names:
            for fact in pre.facts:
                try:
                    test = self.expression(fact)
                    if z3.is_bool(test):
                        self.guards.append(test)
                except _DECLINE:
                    pass
            for _, name, args in pre.calls():
                if (
                    name.partition(".")[0] in qcp.ARRAYS
                    and name.endswith(".full")
                    and len(args) == 3
                    and args[2] in self.lists
                ):
                    try:
                        n = self.expression(args[1])
                        if z3.is_int(n):
                            self.guards.append(n == self.lengths[args[2]])
                    except _DECLINE:
                        pass

    def product(self):
        if not self._tried:
            self._tried = True
            from .contract_products import _load

            self._product = _load(
                self.contract,
                *self.rules.context[:3],
                self.rules.layout,
                self.rules.context[-1],
            )
        require(self._product is not None, "no_product_scope")
        return self._product

    def sequence_scope(self, sort):
        from .finite_qcp_terms import prelude_terms

        required = {
            "Zlength",
            "Znth",
            "replace_Znth",
            "Forall",
            "Permutation",
            "sublist",
        }
        require(not self.shared & required, "shadowed_sequence_operator")
        if sort != "Z":
            lib = self.product()
            require(
                lib.aliases.get(sort, sort) in lib.types
                and not required & lib.functions.keys(),
                "unknown_sequence_sort",
            )
        elif not prelude_terms.get():
            info = _dependencies(self.rules, self.pre.facts or self.pre.atoms)
            require(
                "AUXLib.ListLib" in info.get("definitions", {}),
                "unverified_sequence_operators",
            )

    def expression(self, text):
        """Only exact, typed mathematical operations enter the antecedent."""
        from .heap_encoding import Expressions

        env = dict(self.env)
        for k, x in self.lengths.items():
            head = "Zlength{" + self.sorts[k] + "}(" + k + ")"
            if head not in text:
                continue
            self.sequence_scope(self.sorts[k])
            fresh = "__fsm_len_" + k
            require(fresh not in text, "length_capture")
            text = re.sub(r"\b" + re.escape(head), fresh, text)
            env[fresh] = x
        require(re.fullmatch(r"[\w +()!<>=*\-]+", text), "unsupported_entry_fact")
        parser = Expressions()
        term = parser.parse(text, env)
        for k, v in parser.variables.items():
            require(k not in self.shared and k != self.result, "unbound_input")
            value = self.rules.integer(k)
            require(type(value) is int, "unknown_constant")
            term = z3.substitute(term, (v, z3.IntVal(value)))
        return term

    def entails(self, *goals):
        if not goals:
            return True
        solver = z3.Solver()
        solver.set(timeout=150)
        solver.add(*self.guards, z3.Not(z3.And(*goals)))
        return solver.check() == z3.unsat

    def bounds(self, value):
        """Enclose polynomial ranges by interval extension of proven bounds."""
        if z3.is_int_value(value):
            return (value.as_long(),) * 2
        if z3.is_const(value):
            limits = []

            def collect(g):
                if z3.is_and(g):
                    for sub in g.children():
                        collect(sub)
                if z3.is_le(g) or z3.is_ge(g) or z3.is_eq(g):
                    for a, b in (g.children(), g.children()[::-1]):
                        if a.eq(value) and z3.is_int_value(z3.simplify(b)):
                            limits.append(z3.simplify(b).as_long())

            for guard in self.guards:
                collect(guard)
            limits = sorted(set(limits))
            lo = next((k for k in reversed(limits) if self.entails(value >= k)), None)
            hi = next((k for k in limits if self.entails(value <= k)), None)
            require(lo is not None and hi is not None, "missing_bounds")
            return lo, hi
        ops = {
            z3.Z3_OP_ADD: lambda a, b: a + b,
            z3.Z3_OP_SUB: lambda a, b: a - b,
            z3.Z3_OP_MUL: lambda a, b: a * b,
        }
        require(value.decl().kind() in ops and value.num_args() == 2, "not_polynomial")
        op = ops[value.decl().kind()]
        xs, ys = map(self.bounds, value.children())
        ends = [op(x, y) for x in xs for y in ys]
        return min(ends), max(ends)

    def representable(self, value):
        from .contract_query import _range

        return self.entails(_range(value, self.contract["return_layout"], 32))

    def reorder(self, post, names):
        """A bag, exterior frame and order share one sorted witness."""
        info = _dependencies(self.rules, post.facts)
        calls = list(order._calls(post.facts))
        product = None
        if self.sorts.keys() - self.lists:
            product = self.product()
            aliases = {
                fn
                for fn, (params, kind, body, scope) in product.functions.items()
                if not params
                and scope in product.permutation_scopes
                and not scope
                and re.fullmatch(r"@Permutation " + ID, body)
            }
            info = info | {"multiset": aliases}
        pair = _bag(info, calls, names, self.sorts)
        if not pair:
            return None
        source, target = pair
        sort = self.sorts[source]
        self.sequence_scope(sort)
        remaining = []
        for fact in post.facts:
            if product:
                try:
                    fn, args = qcp.call(fact)
                    if args == [target] and fn + "(" + source + ")" in self.pre.facts:
                        xs, _, ty, body = order._relation(product, fn)
                        if (
                            ty == "Prop"
                            and len(xs) == 1
                            and xs[0] != "Forall"
                            and (
                                m := re.fullmatch(
                                    rf"Forall \(fun ({ID}) => ({ID}) \1\) {xs[0]}", body
                                )
                            )
                            and xs[0] not in m.groups()
                        ):
                            continue
                except _DECLINE:
                    pass
            m = re.fullmatch(
                r"Zlength\{" + sort + r"\}\(" + target + r"\) == (" + ID + ")", fact
            )
            if (
                m
                and m[1] in self.env
                and self.entails(self.lengths[source] == self.env[m[1]])
            ):
                continue
            remaining.append(fact)
        # The branch parser has already verified the binders of the original.
        plain = parse_branch("PROP[" + "; ".join(remaining) + "]\nLOCAL[]\nSEP[]")
        plan = None if product else permutation(self.rules, plain, names, self.lists)
        if plan:
            return plan
        lib, commands = order._scope(self.rules, product)
        span = None
        op = None
        pivot = False
        for fact in remaining:
            if self.result and re.fullmatch(
                rf"(?:{ID} <= {self.result}|{self.result} <= {ID})", fact
            ):
                continue
            fn, args = qcp.call(fact)
            if fn in info["multiset"] and len(args) == 2 and set(args) == set(pair):
                continue
            if (
                fn in lib.functions
                and len(args) == 4
                and set(args[:2]) == set(pair)
                and order._frame(lib, fn)
            ):
                bounds = tuple(args[2:])
            elif (
                len(args) == 4
                and args[0] == target
                and not pivot
                and args[-1] == self.result
                and order._split(lib, fn, construct=True)
            ):
                bounds = tuple(args[1:3])
                pivot = True
            elif len(args) == 3 and args[0] == target and op is None:
                at, indices, n = (
                    order._ordered(lib, fn, construct=True)
                    if fn in lib.functions
                    else order._inductive(lib, commands, fn, construct=True)
                )
                require((at, indices, n) == (0, (1, 2), 3), "noncanonical_range")
                op = fn
                bounds = tuple(args[1:3])
            else:
                return None
            require(not span or span == bounds, "inconsistent_interval")
            span = bounds
        if not span or not (pivot or op):
            return None
        lo, hi = (self.env[x] for x in span)
        require(self.entails(0 <= lo, hi < self.lengths[source]), "unverified_interval")
        if self.result:
            require(
                pivot and self.entails(lo <= hi) and self.representable(hi),
                "invalid_pivot",
            )
            for fact in remaining:
                if "<=" in fact:
                    require(
                        self.entails(
                            self.expression(
                                re.sub(rf"\b{self.result}\b", span[-1], fact)
                            )
                        ),
                        "pivot_guard",
                    )
        require(not (pivot and op), "multiple_orders")
        return {
            "source": source,
            "target": target,
            "order": op or "<=",
            "interval": list(span),
            "pivot": span[1] if pivot else None,
        }

    def accepts_contents(self, name, args, before):
        """Construct a value at every owned slot. No extra storage is assumed."""
        from .finite_qcp_terms import prelude_terms

        if name == "store":
            value = self.expression(args[1])
            ty = type_info(qcp.scalar_type(args[2]), 32)
            return z3.is_int(value) and self.entails(
                value >= ty.lower, value <= ty.upper
            )
        module, _, op = name.partition(".")
        if op in ("full_shape", "undef_full"):
            return True
        text = args[2]
        if module in qcp.ARRAYS:
            ty = type_info(qcp.ARRAYS[module], 32)
            m = re.fullmatch(r"repeat_Z\{Z\}\((" + ID + r"|-?\d+), (.+)\)", text)
            if prelude_terms.get() and (
                (m and m[2] == args[1]) or text == "zeros(" + args[1] + ")"
            ):
                value = self.expression(m[1] if m else "0")
                return z3.is_int(value) and self.entails(
                    value >= ty.lower, value <= ty.upper
                )
        if len(before) != 3 or before[2] not in self.sorts:
            return False
        source = before[2]

        sort = self.sorts[source]
        self.sequence_scope(sort)
        if sort != "Z":
            # Inline a transparent, first-order composition of reads and writes.
            lib = self.product()
            fn, actuals = qcp.call(text)
            params, _, kind, body = order._relation(lib, fn)
            require(
                kind == "list " + sort and not {"Znth", "replace_Znth"} & set(params),
                "unknown_update",
            )
            env = dict(zip(params, actuals, strict=True))
            require(
                all(re.fullmatch(ID, a) and a in self.shared for a in actuals),
                "nonvariable_arguments",
            )

            def inline(t, default=False):
                parts = order._application_parts(order.unparen(t))
                if len(parts) == 1 and re.fullmatch(ID, parts[0]):
                    require(default or parts[0] in env, "unbound_update_parameter")
                    return env.get(parts[0], parts[0])
                require(
                    len(parts) == 4 and parts[0] in ("Znth", "replace_Znth"),
                    "unsupported_update",
                )
                return (
                    parts[0]
                    + "{"
                    + sort
                    + "}("
                    + ", ".join(
                        inline(p, parts[0] == "Znth" and i == 2)
                        for i, p in enumerate(parts[1:])
                    )
                    + ")"
                )

            text = inline(body)

        # Chained writes of in-range reads from the same sequence. The
        # original length and every element's representability are preserved.
        def writes(node):
            if isinstance(node, ast.Name):
                return node.id == source
            if (
                not isinstance(node, ast.Call)
                or not isinstance(node.func, ast.Name)
                or node.func.id != "replace_Znth__typed__" + sort
                or len(node.args) != 3
                or node.keywords
            ):
                return False
            idx, v, tail = node.args
            if (
                not isinstance(v, ast.Call)
                or not isinstance(v.func, ast.Name)
                or v.func.id != "Znth__typed__" + sort
                or len(v.args) != 3
                or v.keywords
                or not writes(v.args[1])
            ):
                return False
            for k in (idx, v.args[0]):
                index = self.expression(ast.unparse(k))
                if not self.entails(0 <= index, index < self.lengths[source]):
                    return False
            return writes(tail)

        return writes(Quotient.parse(text))

    def spatial(self, post, locals_, reorder):
        """Unify existential slots, then consume one disjoint factor per atom."""
        used = {}
        steps = []
        pool = [(i, op, args) for i, (_, op, args) in enumerate(self.pre.calls())]
        aliases = set(locals_)
        if self.result and self.contract["return_layout"]["kind"] == "pointer":
            aliases.add(self.result)
        for _, op, args in post.calls():
            for pos, (index, src, before) in enumerate(pool):
                bindings = used.copy()
                module, _, kind = op.partition(".")
                mode = "reuse"
                if (
                    op == "store"
                    and src in ("store", "has_permission")
                    and len(args) == 3
                    and before[-1] == args[-1]
                ):
                    pairs = [(args[0], before[0])]
                    if src == "store" and (args[1] in aliases or args[1] == before[1]):
                        pairs.append((args[1], before[1]))
                    else:
                        mode = "fill"
                elif (
                    module in qcp.ARRAYS
                    and kind in ("full", "full_shape", "undef_full")
                    and src
                    in {module + "." + k for k in ("full", "full_shape", "undef_full")}
                ):
                    pairs = list(zip(args[:2], before[:2], strict=True))
                    if (
                        kind == "full"
                        and reorder
                        and args[2] == reorder["target"]
                        and len(before) == 3
                        and before[2] == reorder["source"]
                    ):
                        mode = "permute"
                    elif src == op and (kind != "full" or args[2] == before[2]):
                        pass
                    else:
                        mode = "fill"
                elif (
                    src == op
                    and kind == "full"
                    and len(args) == len(before) == 3
                    and before[2] in self.sorts
                    and args[2] != before[2]
                ):
                    lib = self.product()
                    sort = self.sorts[before[2]]
                    require(
                        lib.arrays[op].sort == lib.aliases.get(sort, sort),
                        "unverified_element_layout",
                    )
                    pairs = list(zip(args[:2], before[:2], strict=True))
                    mode = (
                        "permute"
                        if reorder
                        and args[2] == reorder["target"]
                        and before[2] == reorder["source"]
                        else "fill"
                    )
                elif src == op and len(before) == len(args):
                    pairs = list(zip(args, before, strict=True))
                else:
                    continue
                for dst, origin in pairs:
                    if dst in aliases:
                        if origin not in self.scalar:
                            break
                        if dst == self.result and (
                            origin not in self.args
                            or self.args[origin] != self.contract["return_layout"]
                        ):
                            break
                        bindings.setdefault(dst, origin)
                    if bindings.get(dst, dst) != origin:
                        break
                else:
                    if mode == "fill" and (
                        _mentions(
                            aliases | ({reorder["target"]} if reorder else set()),
                            args[1 if op == "store" else 2] if len(args) > 2 else "",
                        )
                        or not self.accepts_contents(op, args, before)
                    ):
                        continue
                    steps.append({"resource": op, "source": index, "action": mode})
                    pool.pop(pos)
                    used = bindings
                    break
            else:
                return None
        # An alias is substituted only at verified argument positions. Other
        # occurrences cannot refer to an undefined scalar or output.
        for x in aliases:
            if x in used or _mentions([x], post.match["spatial"]):
                require(
                    len(re.findall(rf"\b{x}\b", post.match["spatial"]))
                    == sum(a.count(x) for _, _, a in post.calls())
                    and x in used,
                    "nested_alias",
                )
        return {"steps": steps, "slots": used}

    def _result(self, text):
        """Check representability of a computed scalar, independent of its use."""
        try:
            if self.representable(self.expression(text)):
                return "integer"
        except _DECLINE:
            pass
        node = Quotient.parse(text)
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.BitAnd, ast.BitOr, ast.BitXor)
        ):
            # A nonnegative operand masks all high bits of an AND. OR
            # and XOR require both operands to fit the unsigned width.
            from .finite_qcp_terms import prelude_terms

            layout = self.contract["return_layout"]
            require(layout["kind"] == "basic", "noninteger_bits")

            def fits(n):
                if (
                    prelude_terms.get()
                    and isinstance(n, ast.Call)
                    and not n.keywords
                    and ast.unparse(n.func) == "unsigned_last_nbits"
                    and len(n.args) == 2
                    and isinstance(n.args[1], ast.Constant)
                    and type(n.args[1].value) is int
                    and 0 <= n.args[1].value <= 128
                ):
                    return self.representable(z3.IntVal(2 ** n.args[1].value - 1))
                try:
                    v = self.expression(ast.unparse(n))
                    return self.entails(v >= 0) and self.representable(v)
                except _DECLINE:
                    return False

            if (any if isinstance(node.op, ast.BitAnd) else all)(
                fits(n) for n in [node.left, node.right]
            ):
                return "bit_bound"
        if (
            self.rules.context[0]
            and isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and not node.keywords
        ):
            lib = self.product()
            fn = node.func.id
            names, types, kind, body = order._relation(lib, fn)
            require(kind == "Z" and len(names) == len(node.args), "noninteger_result")
            # A case tree whose every leaf is representable never needs
            # the truth values of its tests. Ignore only *whole* tests.
            if self.leaves(lib, fn, ()):
                return "case_range"
            if all(t == "Z" for t in types):
                values = [self.expression(ast.unparse(a)) for a in node.args]
                term = order._Comparison(lib).term(
                    body, dict(zip(names, values, strict=True))
                )
                if z3.is_int(term) and all(
                    self.representable(z3.IntVal(v)) for v in self.bounds(term)
                ):
                    return "arithmetic_range"

    def leaves(self, lib, fn, stack):
        from .rocq_predicates import _application_parts

        if fn in stack or len(stack) > 8:
            return False
        names, _, kind, body = order._relation(lib, fn)
        if kind != "Z":
            return False
        forbidden = set(names)
        # Fail on nested control inside a scrutinee or a branch that
        # cannot be delimited by this small first-order grammar.
        while True:
            if re.fullmatch(r"-?\d+", body):
                return self.representable(z3.IntVal(body))
            if m := re.fullmatch(r"let (" + ID + r") := (.*?) in (.+)", body):
                if re.search(r"\b(?:let|if|match|fun|in)\b", m[2]):
                    return False
                forbidden.add(m[1])
                body = m[3]
            elif m := re.fullmatch(r"if (.*?) then (-?\d+) else (.+)", body):
                if re.search(
                    r"\b(?:let|if|match|fun|then|else)\b", m[1]
                ) or not self.representable(z3.IntVal(m[2])):
                    return False
                body = m[3]
            else:
                parts = _application_parts(body)
                if (
                    not parts
                    or not all(re.fullmatch(ID, x) for x in parts)
                    or parts[0] in forbidden
                ):
                    return False
                args, _, _, _ = order._relation(lib, parts[0])
                return len(parts) == len(args) + 1 and self.leaves(
                    lib, parts[0], (*stack, fn)
                )

    def provide(self, item, post, abstract):
        from .contract_fold_range import derive
        from .contract_product_entry import outcome
        from .contract_query import _type
        from .contract_rethread import transport

        if proof := transport(self.contract, self.rules, self.pre, post):
            return z3.BoolVal(True), {"recursive": proof}
        if (
            self.result
            and not post.names
            and not post.atoms
            and post.facts
            and not _mentions(self.pre.names, post.match.string)
        ):
            # A constant inhabitant of a pure result constraint needs
            # neither the hidden input witnesses nor the incoming heap.
            try:
                closed = [
                    re.sub(r"\b" + re.escape(self.result) + r"\b", "(0)", fact)
                    for fact in post.facts
                ]
                goals = [self.expression(f) for f in closed]
                if all(z3.is_bool(g) for g in goals) and self.entails(*goals):
                    return z3.BoolVal(True), {
                        "range": {"rule": "constant", "term": "0"}
                    }
            except _DECLINE:
                pass
        if self.pre.names:
            from .contract_fold_support import cover

            if proof := cover(self.contract, self.rules):
                return z3.BoolVal(True), {"range": proof}
            return None
        slots = {d["symbol"] for d in item["exists"] if _type(d) == "Z"}
        lists = {
            d["symbol"]
            for d in item["exists"]
            if re.fullmatch(r"list\(" + ID + r"\)", "".join(d["type"].split()))
        }
        if (slots | lists) != set(post.names) or _mentions(slots, post.match["pure"]):
            return None
        choice = self.reorder(post, lists) if lists else None
        if lists and (not choice or lists != {choice["target"]}):
            return None
        resources = self.spatial(post, slots, choice)
        if resources is None:
            return None
        if choice:
            if (
                self.result
                and _mentions([self.result], post.match["pure"])
                and _mentions([self.result], post.match["spatial"])
            ):
                return None
            return z3.BoolVal(True), {"permutation": choice, **resources}
        pure = post.facts
        if self.result and _mentions([self.result], post.match["pure"]):
            if _mentions([self.result], post.match["spatial"]):
                return None
            if self.result in resources["slots"]:
                return None
            equations = [f for f in pure if _mentions([self.result], f)]
            if len(equations) != 1 or not equations[0].startswith(self.result + " == "):
                if selector := outcome(self.contract, self.rules, self.pre, post):
                    return z3.BoolVal(True), {"range": selector, **resources}
                return None
            fact = equations[0]
            term = fact.split(" == ", 1)[1]
            if _mentions([self.result], term):
                return None
            # Prove only the result equation here. Every other fact must
            # still hold in the same branch of the guard cover.
            equation = parse_branch("PROP[" + fact + "]\nLOCAL[]\nSEP[]")
            proof = derive(self.contract, self.rules, self.pre, equation)
            if not proof:
                method = self._result(term)
                if not method:
                    return None
                proof = {"term": term, "rule": method}
            resources["range"] = proof
            pure = [f for f in pure if f != fact]
        # A residual literal is a condition on the input, not a
        # postcondition to discard. Keep its identity across branches.
        rest = [f for f in pure if f not in self.pre.facts]
        guard = z3.And([abstract.proposition(f, abstract.shared) for f in rest])
        if rest:
            resources["guards"] = rest
        return guard, resources

    def cover(self):
        abstract = Quotient(self.shared - self.lists, {k: None for k in self.lists})
        abstract.shared.update(self.env)
        candidates = []
        guards = []
        for j, item in enumerate(self.contract["ensure"]):
            try:
                post = checked_branch(item)
                if (
                    _mentions(post.names, self.pre.match.string)
                    or set(post.names) & (self.shared | {self.result})
                    or len(post.names) != len(set(post.names))
                ):
                    continue
                result = self.provide(item, post, abstract)
            except _DECLINE:
                continue
            if not result:
                continue
            guard, proof = result
            witness = {"ensure_branch": j, **proof}
            if z3.is_true(z3.simplify(guard)):
                return [witness]
            guards.append(guard)
            candidates.append(witness)
        # Interpret every opaque operator arbitrarily but consistently.
        # Only a validity check may discharge this obligation.
        if guards and self.entails(z3.Or(guards)):
            return candidates


def synthesize(contract, rules):
    from .contract_choice import choices
    from .contract_extended_cover import cover
    from .contract_image import cover as image_cover
    from .contract_parametric_rethread import rethread

    return (
        _synthesize(contract, rules)
        or choices(contract, rules)
        or cover(contract, rules)
        or rethread(contract, rules)
        or image_cover(contract, rules)
    )


def _synthesize(contract, rules):
    """Derive a sufficient family of witnesses on the unspecialized DNF."""
    from .contract_query import _range

    try:
        require(rules.layout["architecture_bits"] == 32, "unsupported_layout")
        ret = contract["return_binder"]
        params = contract["args"] + contract["with"] + contract.get("globals", [])
        symbols = _symbols(params)
        require(
            len(symbols) == len(params) and not contract["type_parameters"],
            "unresolved_parameters",
        )
        if contract["return_type"] != "void":
            require(
                ret
                and ret["type"] == "Z"
                and ret["symbol"] == contract["result"]
                and contract["result"] not in symbols,
                "unsupported_result",
            )
            _range(z3.IntVal(0), contract["return_layout"], 32)
        # Keep proof generation independent of all sampled branches, solver
        # caches and the particular specialisation attempted by the caller.
        from .contract_terms import Terms

        memo = {}
        state = rules.context[-1]
        rules = Terms(rules.layout, *rules.context[:3], memo)
        result = []
        for i, item in enumerate(contract["require"]):
            pre = checked_branch(item)
            if contract["result"] and _mentions([contract["result"]], item["text"]):
                return None
            if set(pre.names) & (symbols | {contract["result"]}):
                return None
            alternatives = Arm(contract, rules, pre).cover()
            if not alternatives:
                return None
            result.append({"require_branch": i, "alternatives": alternatives})
        receipts = {}
        modules = [
            group.get("definitions", {})
            for group in (memo, memo.get("functional_dependencies", {}))
        ]
        modules.extend(
            item["modules"] for item in memo.get("integer_definitions", {}).values()
        )
        for group in modules:
            for name, digest in group.items():
                require(
                    receipts.setdefault(name, digest) == digest
                    and state.get("definitions", {}).get(name, digest) == digest,
                    "changed_source",
                )
        if receipts:
            result[0]["definitions"] = receipts
        return result
    except _DECLINE:
        return None
