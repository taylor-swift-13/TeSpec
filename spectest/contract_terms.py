"""Adapters from typed QCP contract diagnostics to Auto's finite terms."""

import itertools
import re

from . import auto_definitions as defs
from . import qcp_import
from .contract_branch import parse_branch
from .contract_dependencies import branch_dependencies, infer_dependencies
from .contract_invariants import Invariants
from .contract_library import checked_layout, closed_integer, load_reduction
from .contract_pure import lower_pure
from .finite_qcp_terms import normalize_builtin_type_arguments, numeral, pure_terms
from .heap_encoding import Unsupported


def _guards(prop):
    if not prop.startswith("forall "):
        return [prop]
    match = re.fullmatch(
        r"forall \((\w+) : Z\), \(\(([^<>=]+) <= \1\) && \(\1 (<|<=) ([^<>=]+)\)\) -> (.+)",
        prop,
        re.DOTALL,
    )
    if not match or re.search(r"\b(?:exists|forall)\b", match[5]):
        raise Unsupported("unsupported_quantifier_guard")
    lo, hi = numeral(match[2]), numeral(match[4]) + (match[3] == "<=")
    if hi - lo > 128:
        raise Unsupported("quantifier_expansion_budget")
    return [
        re.sub(r"\b" + re.escape(match[1]) + r"\b", f"({i})", match[5])
        for i in range(lo, hi)
    ]


def _fields(text, layout):
    def offset(m):
        offsets = {
            f["offset"] if f["computational"] else None
            for ag in layout["aggregates"]
            for f in ag["fields"]
            if f["name"] == m[2]
        }
        if len(offsets) != 1 or None in offsets:
            raise Unsupported("ambiguous_field:" + m[2])
        return f"({m[1]} + {offsets.pop()})"

    text = re.sub(r"&\((\w+)->(\w+)\)", offset, text)
    if "pointer_offset(" in text:
        text = qcp_import.normalize_pointer_offsets(text, layout["architecture_bits"])
    return text


def _reversals(part, lists):
    """Normalize verified list operations before and after local specialization."""
    if "rev{Z}" not in part.match[0]:
        return part

    def reverse(match):
        values = lists.get(match[1])
        return match[0] if values is None else defs.native_list(values[::-1])

    text = re.sub(r"(?<![\w.])rev\{Z\}\(\s*(\w+)\s*\)", reverse, part.match[0])
    return parse_branch(text)


def _local_lists(red, item, part, lists):
    """Specialize typed existential lists before reducing spatial predicates.

    Lengths read from a required equality are exact. Otherwise demand a
    bound, and let the caller retain the unsearched remainder. In both
    cases carry the original equations forward, element for element.
    """
    pending = {
        var["symbol"]
        for var in item.get("exists", ())
        if "".join(var["type"].split()) == "list(Z)"
    }
    if not pending:
        return part, lists
    names = list(part.names)
    defs.require(
        pending <= set(names) and not pending.intersection(lists),
        "shadowed_list_binder",
    )
    finite = {k: v for k, v in lists.items() if v is not None}
    equations = []
    for fact in part.facts:
        pair = defs.split_operator(normalize_builtin_type_arguments(fact), "==")
        if pair:
            equations.extend((pair, pair[::-1]))

    def infer():
        for lhs, rhs in equations:
            try:
                if lhs in pending:
                    return lhs, len(qcp_import.list_values(rhs, finite))
                m = re.fullmatch(r"Zlength\(Z_1,\s*(\w+)\)", lhs)
                if m and m[1] in pending:
                    return m[1], max(0, numeral(rhs))
            except Unsupported:
                continue
        return min(pending), None

    fresh = []
    while pending:
        name, size = infer()
        pending.remove(name)
        finite[name] = red.sequence(name, size)
        names.remove(name)
        fresh.extend(finite[name])
    new_names = names + fresh
    header = ("EX " + " ".join(new_names) + " \n") if new_names else ""
    text = header + part.match[0][part.match.end("ex") :]
    return parse_branch(text), finite


def _shape_equalities(text, part, item, lists):
    """A concrete spine fixes the extent existential of a full resource.

    Retain the implied equality so shared scalar occurrences, including
    any stores of the length itself, still constrain the same witness.
    """
    local = {d["symbol"] for d in item.get("exists", []) if d["type"] == "Z"}
    if not local or not lists:
        return text
    atoms = list(part.atoms)
    extra = []
    for i, (_, op, args) in enumerate(part.calls()):
        if (
            op in {k + ".full" for k in qcp_import.ARRAYS}
            and len(args) == 3
            and args[1] in local
            and lists.get(args[2]) is not None
        ):
            length = len(lists[args[2]])
            extra.append(f"{args[1]} == {length}")
            atoms[i] = f"{op}({args[0]}, {length}, {args[2]})"
    if not extra:
        return text
    pure = [*part.facts, *extra]
    return (
        text[: part.match.start("pure")]
        + "; ".join(pure)
        + text[part.match.end("pure") : part.match.start("spatial")]
        + "; ".join(atoms)
        + text[part.match.end("spatial") :]
    )


class Terms:
    ground_models = True
    order_dependencies = True

    def __init__(self, layout, modules, source, config, record):
        self.layout = layout
        self.context = (modules, source, config, record)
        self.red = None
        self.lengths = {}
        self.invariants = Invariants(self)
        self._rules = None
        self._integers = {}
        self.entry_facts = []
        self._bound = set()

    def integer(self, name):
        if name not in self._integers:
            self._integers[name] = closed_integer(name, *self.context)
        return self._integers[name]

    def dependencies(self, facts):
        if not facts:
            return []
        if self._rules is None:
            self._rules = infer_dependencies(*self.context)
        result = branch_dependencies(facts, self.context[-1])
        for fact in facts:
            try:
                name, args = qcp_import.call(fact)
            except Unsupported:
                continue
            for inputs, output in self._rules.get(name, ()):
                if set(inputs) | {output} == set(range(len(args))):
                    result.append(
                        (
                            (name, inputs, output),
                            tuple(args[j] for j in inputs),
                            args[output],
                        )
                    )
        if self.order_dependencies and len(facts) > 1 and self.context[0]:
            from .contract_order import order_keys

            result.extend(order_keys(self, facts))
        return result

    def pure(self, text, lists):
        """Exact finite images of verified folds, including multiplicities."""
        if "sum(" in text and self.context[0]:
            self.dependencies([text])
            info = self.context[-1].get("functional_dependencies", {})
            if info.get("integer_sum"):

                def expand(m):
                    xs = lists.get(m[1])
                    if xs is None:
                        return m[0]
                    return "(" + " + ".join(["0"] + [f"({x})" for x in xs]) + ")"

                text = re.sub(r"(?<![\w.])sum\((\w+)\)", expand, text)
        try:
            return pure_terms(text, lists)
        except Unsupported as error:
            if not str(error).startswith("unsupported_finite_function:"):
                raise
            failure = error
        name, args = qcp_import.call(text)
        self.dependencies([text])
        info = self.context[-1].get("functional_dependencies", {})
        direction = info.get("order", {}).get(name)
        if direction and len(args) == 1:
            xs = qcp_import.list_values(args[0], lists)
            return [f"({x}) {direction} ({y})" for x, y in itertools.pairwise(xs)]
        if name in info.get("multiset", ()) and len(args) == 2:
            xs, ys = [qcp_import.list_values(arg, lists) for arg in args]
            if len(xs) != len(ys):
                return ["False"]
            if len(xs) > 32:
                raise Unsupported("multiplicity_budget")

            def count(v, seq):
                return " + ".join(f"(1 if ({w}) == ({v}) else 0)" for w in seq)

            return [
                f"({count(v, xs)}) == ({count(v, ys)})" for v in dict.fromkeys(xs + ys)
            ]
        if self.context[0]:
            try:
                return [self._ground_equation(name, args, lists)]
            except (ValueError, KeyError, TypeError, RecursionError, IndexError):
                pass
        raise failure

    def _ground_equation(self, name, args, lists):
        """Reduce a whole positive proposition with a single open Z argument."""
        from .contract_ground import Ground
        from .contract_query import _checked_symbol

        values = []
        target = None
        for arg in args:
            x = defs.unparen(arg)
            if x in lists:
                row = lists[x]
                defs.require(
                    row is not None and all(re.fullmatch(r"-?\d+", v) for v in row),
                    "symbolic_ground_sequence",
                )
                values.append(list(map(int, row)))
            elif re.fullmatch(r"-?\d+", x):
                values.append(int(x))
            else:
                defs.require(target is None, "open_ground_arguments")
                target = _checked_symbol(x)
                values.append(None)
        defs.require(target and name not in self._bound, "shadowed_ground_call")
        record = self.context[-1]
        context = {}
        lib = Ground(*self.context[:3], context)
        result = lib.determine(
            name, values, bound=self._bound | {target} | lists.keys()
        )
        hashes = record.setdefault("definitions", {})
        defs.require(
            all(hashes.get(k, v) == v for k, v in context["definitions"].items()),
            "definition_dependency_hash_mismatch",
        )
        hashes.update(context["definitions"])
        used = record.setdefault("ground_reductions", [])
        used.extend(f for f in lib.used if f not in used)
        return f"{target} == ({result})"

    def library(self):
        if self.red is None:
            self.red = load_reduction(*self.context, self.layout)
        return self.red

    def lower(self, item, numbers, lists):
        self._bound = (
            numbers.keys()
            | lists.keys()
            | {d["symbol"] for d in item.get("exists", ())}
        )
        if "&(" in item["text"]:
            checked_layout(self.layout, self.context[-1])
        text = _fields(item["text"], self.layout)
        text = lower_pure(text, numbers, lists, *self.context)
        if any(
            x in numbers for x in re.findall(r"\b(?:forall|exists) \((\w+) :", text)
        ):
            raise Unsupported("shadowed_quantifier")
        text = re.sub(
            r"\b[A-Za-z_]\w*\b",
            lambda m: f"({numbers[m[0]]})" if m[0] in numbers else m[0],
            text,
        )
        part = parse_branch(text)
        if "forall " in part.match["pure"]:
            guards = [g for prop in part.facts for g in _guards(prop)]
            text = (
                text[: part.match.start("pure")]
                + "; ".join(guards)
                + text[part.match.end("pure") :]
            )
            part = parse_branch(text)
        names = [name for _, name, _ in part.calls()]
        if not any(
            n not in ("store", "has_permission") and "." not in n for n in names
        ):
            return _shape_equalities(text, part, item, lists)
        red = self.library().branch(self.lengths)
        if "tespec_auto_local_" in text:
            raise Unsupported("generated_binder_collision")
        if red.list_notation:
            part = _reversals(part, lists)
        part, lists = _local_lists(red, item, part, lists)
        if red.list_notation:
            part = _reversals(part, lists)
        subst = {k: defs.native_list(v) for k, v in lists.items() if v is not None}
        expanded, _ = defs.expand_part(red, part.match, subst)
        record = self.context[-1]
        record["expanded"] = sorted(set(record.get("expanded", ())) | red.used)
        return expanded
