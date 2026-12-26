"""Adapters from typed QCP contract diagnostics to Auto's finite terms."""

import re

from . import auto_definitions as defs
from . import qcp_import
from .contract_library import checked_layout, load_reduction
from .contract_pure import lower_pure
from .finite_qcp_terms import normalize_builtin_type_arguments, numeral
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
    if "rev{Z}" not in part[0]:
        return part

    def reverse(match):
        values = lists.get(match[1])
        return match[0] if values is None else defs.native_list(values[::-1])

    text = re.sub(r"(?<![\w.])rev\{Z\}\(\s*(\w+)\s*\)", reverse, part[0])
    (result,) = qcp_import.assertion_parts(text)
    return result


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
    names = qcp_import.existential_names(part)
    defs.require(
        pending <= set(names) and not pending.intersection(lists),
        "shadowed_list_binder",
    )
    finite = {k: v for k, v in lists.items() if v is not None}
    equations = []
    for fact in qcp_import.split_top(part["pure"], ";"):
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
    text = header + part[0][part.end("ex") :]
    (result,) = qcp_import.assertion_parts(text)
    return result, finite


class Terms:
    def __init__(self, layout, modules, source, config, record):
        self.layout = layout
        self.context = (modules, source, config, record)
        self.red = None
        self.lengths = {}

    def lower(self, item, numbers, lists):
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
        (part,) = qcp_import.assertion_parts(text)
        if "forall " in part["pure"]:
            guards = [
                g
                for prop in qcp_import.split_top(part["pure"], ";")
                for g in _guards(prop)
            ]
            text = (
                text[: part.start("pure")]
                + "; ".join(guards)
                + text[part.end("pure") :]
            )
            (part,) = qcp_import.assertion_parts(text)
        names = [
            qcp_import.call(t)[0] for t in qcp_import.split_top(part["spatial"], ";")
        ]
        if not any(
            n not in ("store", "has_permission") and "." not in n for n in names
        ):
            return text
        if self.red is None:
            self.red = load_reduction(*self.context, self.layout)
        red = self.red.branch(self.lengths)
        if "tespec_auto_local_" in text:
            raise Unsupported("generated_binder_collision")
        if red.list_notation:
            part = _reversals(part, lists)
        part, lists = _local_lists(red, item, part, lists)
        if red.list_notation:
            part = _reversals(part, lists)
        subst = {k: defs.native_list(v) for k, v in lists.items() if v is not None}
        expanded, _ = defs.expand_part(red, part, subst)
        record = self.context[-1]
        record["expanded"] = sorted(set(record.get("expanded", ())) | red.used)
        return expanded
