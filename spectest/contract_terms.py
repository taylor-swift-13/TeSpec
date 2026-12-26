"""Adapters from typed QCP contract diagnostics to Auto's finite terms."""

import re

from . import auto_definitions as defs
from . import core, qcp_import
from .finite_qcp_terms import numeral
from .heap_encoding import Unsupported
from .predicate_imports import _provider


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
            f["offset"]
            for ag in layout["aggregates"]
            for f in ag["fields"]
            if f["name"] == m[2] and f["computational"]
        }
        if len(offsets) != 1:
            raise Unsupported("ambiguous_field:" + m[2])
        return f"({m[1]} + {offsets.pop()})"

    text = re.sub(r"&\((\w+)->(\w+)\)", offset, text)
    if "pointer_offset(" in text:
        text = qcp_import.normalize_pointer_offsets(text, layout["architecture_bits"])
    return text


def _definitions(modules, source, config, record):
    """Open only the requested dependencies, without running library scripts."""
    definitions = {}
    exports = {}
    for module in modules:
        try:
            provider = _provider(module, source, config)
        except core.JobError as e:
            raise Unsupported("ambiguous_dependency:" + module) from e
        if provider is None:
            raise Unsupported("missing_definition_module:" + module)
        name, path, _ = provider
        if not path or name in exports:
            raise Unsupported("unresolved_definition_module:" + module)
        dep = {"module": name, "sha256": core._sha256(path)}
        record.setdefault("definitions", {})[name] = dep["sha256"]
        raw = defs.frozen_bytes(path, dep["sha256"])
        parsed = defs.runtime_module(
            dep, raw, config.qcip_root, tuple(sorted(exports.items()))
        )
        if definitions.keys() & parsed.keys():
            raise Unsupported("ambiguous_definition_name")
        definitions.update(parsed)
        exports[name] = tuple(sorted(parsed))
    return definitions


class Terms:
    def __init__(self, layout, modules, source, config, record):
        self.layout = layout
        self.context = (modules, source, config, record)
        self.red = None

    def lower(self, item, numbers, lists):
        text = _fields(item["text"], self.layout)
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
            definitions = _definitions(*self.context)
            self.red = defs.Reduction(definitions, self.layout, set(definitions))
        if "tespec_auto_local_" in text:
            raise Unsupported("generated_binder_collision")
        subst = {k: defs.native_list(v) for k, v in lists.items() if v is not None}
        expanded, _ = defs.expand_part(self.red, part, subst)
        self.context[-1]["expanded"] = sorted(self.red.used)
        return expanded
