"""Exhaustive, SMT-checked finite integer cuts for automatic spatial queries."""
from copy import deepcopy
import re
import time

import z3

from tools.finite_spatial_smt import qcp_import as qcp
from tools.finite_spatial_smt.finite_spatial_smt import Expressions, Unsupported, boolean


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
            constraints.extend(boolean(expr.parse(p)) for p in qcp.pure_terms(term, {}))
        spatial = " ".join(p["spatial"] for p in pre + post)
        protected = " ".join(p["ex"] + p["local"] for p in pre + post)
        quoted = re.findall(r'"[^"]*"', vc["path"] + vc["goal"])
        candidates = [name for name, var in expr.variables.items()
                      if name not in bound and name not in excluded and z3.is_int(var)
                      and _symbol(name).search(spatial)
                      and not _symbol(name).search(protected)
                      and not any(_symbol(name).search(s) for s in quoted)]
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
                for side in ("path", "goal"):
                    child["vc"][side] = pattern.sub("(" + str(value) + ")", vc[side])
                decision = solve(child, left())
                branches.append({"value": value, "status": decision["status"],
                                 "reason": decision.get("reason"),
                                 "smt2": decision.get("smt2")})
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
