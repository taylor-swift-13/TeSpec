"""Instantiate independently supplied input families at arithmetic frontiers.

Only the search order depends on the tested precondition. Neither admissibility
nor the expected result is inferred from an assertion of the declaration.
"""

import re

import z3

from .errors import JobError


def _targets(contract, limits):
    literals = {0}
    for branch in contract["require"]:
        literals.update(
            int(n) for n in re.findall(r"(?<![\w.])\d{1,39}(?![\w.])", branch["text"])
        )
    lo, hi = limits
    return sorted(
        {
            x + d
            for k in literals
            for x in (k, -k)
            for d in (-1, 0, 1)
            if lo <= x + d <= hi
        }
    )


def frontier(family, contract):
    """Shortest feasible uniform length then lexicographically maximal data.

    The score is affine in scalars and the sums of equally sized vectors.
    Each target is a search hint, never a claim about other inputs.
    """
    dimension = family["length"]
    first, last = dimension["range"]
    cap = family.get("limit", 32)
    if not 0 <= first <= last or not 0 <= cap <= 128:
        raise JobError("invalid frontier length range or limit")
    pending = set(_targets(contract, family["score"]["range"]))
    score = family["score"]
    for n in range(first, min(last, cap) + 1):
        if not pending:
            break
        args = {**family["args"], dimension["name"]: n}
        optimizer = z3.Optimize()
        optimizer.set(timeout=3000)
        form = z3.IntVal(score.get("constant", 0))
        for name, weight in score.get("args", {}).items():
            form += weight * args[name]
        columns = {}
        for name, vector in family["vectors"].items():
            low, high = vector["range"]
            xs = [z3.FreshInt("cell") for _ in range(n)]
            for x in xs:
                optimizer.add(low <= x, x <= high)
                optimizer.maximize(x)
            columns[name] = xs
        for name, weight in score.get("sums", {}).items():
            form += weight * sum(columns[name])
        for value in sorted(pending):
            optimizer.push()
            optimizer.add(form == value)
            result = optimizer.check()
            if result == z3.unknown:
                raise JobError("frontier synthesis inconclusive")
            if result == z3.sat:
                model = optimizer.model()
                values = {
                    k: [model.eval(x).as_long() for x in xs]
                    for k, xs in columns.items()
                }
                bind = {"args": args, "values": values}
                if family.get("snapshot"):
                    bind["memory"] = [
                        {"type": "int", "address": args[v["base"]] + 4 * j, "value": x}
                        for name, v in family["vectors"].items()
                        for j, x in enumerate(values[name])
                    ]
                example = {"bind": bind}
                if "predicate" in family:
                    example["predicate"] = family["predicate"].replace(
                        "$score", str(value)
                    )
                pending.remove(value)
                yield example
            optimizer.pop()


def generate(spec, contract):
    examples = list(spec.get("examples", []))
    if "frontier" in spec:
        examples.extend(frontier(spec["frontier"], contract))
    if not examples:
        raise JobError("empty observation family")
    for i, example in enumerate(examples):
        context = {"when": example["when"]} if "when" in example else {}
        goals = {"entry": True}
        if "predicate" in example:
            goals.update(all=example["predicate"], some=example["predicate"])
        for kind, value in goals.items():
            yield {
                **example["bind"],
                "id": f"{spec['id']}_{i}_{kind}",
                "law": {**context, kind: value},
            }
