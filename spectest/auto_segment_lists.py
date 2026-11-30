"""Auto-only, definition-bound finite list shapes for builtin array segments."""
from copy import deepcopy
import hashlib
from pathlib import Path
import re

from .auto_definitions import definitions_for, frozen_bytes
from tools.finite_spatial_smt import qcp_import as qcp
from tools.finite_spatial_smt.finite_spatial_smt import Unsupported
from tools.finite_spatial_smt.finite_qcp_terms import normalize_builtin_type_arguments

_RUNTIME = {"ArrayLib.v": "61ea8eae89d837d37c249abe59d313354369a7579f57b71ab9e56b0459273480", "ArrayLibCore.v": "d1c3f069fd9c3602ce52178014b929b5706d890835ba6573a3510ccccaa67535"}
_ID = r"[A-Za-z_]\w*"


def _tail(text):
    text = normalize_builtin_type_arguments(text.strip())
    count = 0
    while not re.fullmatch(_ID, text):
        try:
            name, args = qcp.call(text)
        except Unsupported:
            return None
        if name != "cons" or len(args) != 3 or args[0] != "Z_1":
            return None
        count += 1
        if count > 128:
            return None
        text = args[2].strip()
    if text in {"nil", "Z_1", "True", "False", "emp"}:
        return None
    return text, count


def materialize_segment_lists(record, case, *, excluded=()):
    """Use necessary exact list lengths, never sample values or update states.

    Source free lists of a known finite length are represented bijectively by
    fresh free elements. Bound lists keep their binder and receive the length
    fact already implied by the builtin predicate. The ordinary importer then
    materializes those existential elements in their original scope.
    """
    try:
        vc = record["vc"]
        pre = qcp.assertion_parts(vc["path"])
        post = qcp.assertion_parts(vc["goal"])
        text = vc["path"] + "\n" + vc["goal"]
        if "qcp_auto_segment_" in text:
            return record, []
        source_bound = {n for part in pre for n in qcp.existential_names(part)}
        for part in post:
            for name in source_bound - set(qcp.existential_names(part)):
                if re.search(r"\b" + re.escape(name) + r"\b", part[0]):
                    return record, []
        shapes = []
        by_part = {}
        free = {}
        for side, parts in (("path", pre), ("goal", post)):
            for index, part in enumerate(parts):
                bound = set(qcp.existential_names(part))
                for atom in qcp.split_top(part["spatial"], ";"):
                    head, args = qcp.call(atom)
                    module, dot, method = head.partition(".")
                    if not dot or module not in qcp.ARRAYS:
                        continue
                    try:
                        if method == "seg" and len(args) == 4:
                            length = qcp.concrete(args[2]) - qcp.concrete(args[1])
                            value = args[3]
                        elif method == "full" and len(args) == 3:
                            length = qcp.concrete(args[1])
                            value = args[2]
                        else:
                            continue
                    except Unsupported as error:
                        # A symbolic range elsewhere must not discard a known
                        # source shape. Leave that atom for bounded case analysis.
                        if str(error) in {"nonconcrete_array_length", "nonconcrete_finite_bound"}:
                            continue
                        raise
                    tail = _tail(value)
                    if tail is None:
                        continue
                    name, prefix = tail
                    # Direct full-list shapes are already handled exactly by
                    # the existing importer; this path fills segment/tail gaps.
                    if method == "full" and prefix == 0:
                        continue
                    n = length - prefix
                    if not 0 <= n <= 128:
                        return record, []
                    if any(re.search(r"\b" + re.escape(name) + r"\b", p["local"])
                           for p in pre + post):
                        return record, []
                    shape = {"side": side, "alternative": index, "predicate": head,
                             "list": name, "length": n, "constructor_prefix": prefix,
                             "bound": name in bound,
                             "rule": "builtin-array exact Zlength"}
                    shapes.append(shape)
                    by_part.setdefault((side, index), []).append(shape)
                    if side == "path" and name not in bound:
                        if len(pre) != 1 or (name in free and free[name] != n):
                            return record, []
                        free[name] = n
        if not shapes:
            return record, []
        definitions, _, _ = definitions_for(case)
        if set(free) & (set(excluded) | set(definitions)):
            return record, []
        library = Path(case["vc"]["qcip_root"]) / "SeparationLogic/SeparationLogic"
        for filename, digest in _RUNTIME.items():
            frozen_bytes(library / filename, digest)
        replacements = {}
        for index, (name, n) in enumerate(sorted(free.items())):
            value = "nil{Z_1}"
            for i in reversed(range(n)):
                value = f"cons{{Z_1}}(qcp_auto_segment_{index}_{i}, {value})"
            replacements[name] = value
        copied = deepcopy(record)
        for side, parts in (("path", pre), ("goal", post)):
            rewritten = []
            for index, part in enumerate(parts):
                bound = set(qcp.existential_names(part))
                pure = part["pure"].strip()
                facts = [f"Zlength{{Z_1}}({s['list']}) == {s['length']}"
                         for s in by_part.get((side, index), []) if s["bound"]]
                pure = "; ".join(([pure] if pure else []) + facts)
                body = f"PROP[{pure}]\nLOCAL[{part['local']}]\nSEP[{part['spatial']}]\n"
                for name, value in replacements.items():
                    if name not in bound:
                        body = re.sub(r"(?<![A-Za-z0-9_'])" + re.escape(name) + r"(?![A-Za-z0-9_'])",
                                      "(" + value + ")", body)
                rewritten.append(part["ex"] + body)
            copied["vc"][side] = "".join(rewritten)
        return copied, shapes
    except (Unsupported, KeyError, TypeError, ValueError, OSError):
        return record, []
