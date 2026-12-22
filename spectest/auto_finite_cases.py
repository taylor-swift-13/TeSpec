"""Exhaustive, SMT-checked finite integer cuts for automatic spatial queries."""
from copy import deepcopy
import re
import time

import z3

from . import qcp_import as qcp
from .heap_encoding import Expressions, Unsupported, boolean


def _symbol(name):
    # Coq identifiers may contain apostrophes. Never replace an identifier's prefix.
    return re.compile(r"(?<![A-Za-z0-9_'])" + re.escape(name) + r"(?![A-Za-z0-9_'])")


def prove_finite_cases(record, solve, timeout_ms, *, excluded=(), max_cases=64):
    """Prove every feasible integer cut; successful samples never prove a parent.

    The pure antecedent overapproximates the full spatial antecedent. UNSAT after
    excluding all enumerated values proves coverage, even if some cuts have no
    realizable heap. Binders, local environment entries, and imported constants
    are ineligible. A negative child result is never lifted to the parent.
    """
    started = time.monotonic()
    deadline = started + timeout_ms / 1000
    try:
        vc = record["vc"]
        pre = qcp.assertion_parts(vc["path"])
        post = qcp.assertion_parts(vc["goal"])
        if len(pre) != 1:
            return None
        bound = {n for part in pre + post for n in qcp.existential_names(part)}
        expr = Expressions()
        constraints = []
        for term in qcp.split_top(pre[0]["pure"], ";"):
            term = {"prop_false": "False", "prop_true": "True"}.get(term, term)
            try:
                facts = qcp.pure_terms(term, {})
                constraints.extend(boolean(expr.parse(p)) for p in facts)
            except Unsupported:
                # Coverage uses a weaker antecedent. Each branch below
                # must still prove the entire original substituted formula.
                continue
        uses = " ".join(p["spatial"] + " " + p["pure"] for p in pre + post)
        if re.search(r"\b(?:forall|exists|EX)\b", " ".join(p["pure"] for p in pre + post)):
            return None
        # A Temp key names a C slot, not an occurrence of the quantified
        # integer. Protect the slot's value and leave the entire LOCAL intact.
        protected = []
        for part in pre + post:
            qcp.local_bindings(part)
            for item in qcp.split_top(part["local"], ";"):
                protected.append(item.split(None, 2)[2])
        protected = " ".join(protected)
        quoted = re.findall(r'"[^"]*"', vc["path"] + vc["goal"])
        candidates = [name for name, var in expr.variables.items()
                      if name not in bound and name not in excluded and z3.is_int(var)
                      and _symbol(name).search(uses)
                      and not re.search(r"\b" + re.escape(name) + r"\s*[({.]", uses)
                      and not _symbol(name).search(protected)
                      and not any(_symbol(name).search(s) for s in quoted)]
        # Resolve subscripts before unrelated bounded scalars. Every level
        # shares the parent's deadline and records its own coverage query.
        indices = re.findall(r'(?:\[|\bZnth(?:\{[^}]+\})?\()\s*([A-Za-z_]\w*)', uses)
        candidates.sort(key=lambda name: -indices.count(name))
        for name in candidates:
            def left():
                return max(0, int((deadline - time.monotonic()) * 1000))
            values = []
            solver = z3.Solver()
            solver.add(*constraints)
            result = None
            for _ in range(max_cases + 1):
                if left() < 1:
                    return None
                solver.set(timeout=left())
                result = solver.check()
                if result != z3.sat:
                    break
                value = solver.model().eval(expr.variables[name], model_completion=True)
                if not z3.is_int_value(value):
                    break
                values.append(value.as_long())
                if len(values) > max_cases:
                    break
                solver.add(expr.variables[name] != value)
            if result != z3.unsat or not values or len(values) > max_cases:
                continue
            coverage = solver.to_smt2()
            branches = []
            pattern = _symbol(name)
            for value in sorted(values):
                if left() < 1:
                    return None
                child = deepcopy(record)
                for side, parts in (("path", pre), ("goal", post)):
                    text = vc[side]
                    for part in reversed(parts):
                        for field in ("spatial", "pure"):
                            start, end = part.span(field)
                            replacement = pattern.sub("(" + str(value) + ")", part[field])
                            text = text[:start] + replacement + text[end:]
                    child["vc"][side] = text
                decision = solve(child, left())
                branches.append({"value": value, "status": decision["status"],
                                 "reason": decision.get("reason"),
                                 "smt2": decision.get("smt2")})
                if "finite_partition" in decision:
                    branches[-1]["finite_partition"] = decision["finite_partition"]
                if decision["status"] != "VALID":
                    break
            if len(branches) == len(values) and all(b["status"] == "VALID" for b in branches):
                return {"status": "VALID", "reason": "exhaustive_bounded_integer_cases",
                        "certificate": "NOT_CHECKED", "supported": True,
                        "finite_partition": {"variable": name, "values": sorted(values),
                                             "coverage_result": "unsat", "coverage_smt2": coverage,
                                             "branches": branches},
                        "wall_seconds": time.monotonic() - started}
    except (Unsupported, ValueError, KeyError, TypeError, z3.Z3Exception):
        return None
    return None
