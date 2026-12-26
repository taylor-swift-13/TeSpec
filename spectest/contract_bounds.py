"""Two-sided refinement of existential declaration tests.

A slice fixes only values needed by a finite reduction.  It remains a
symbolic relation on *all* other variables. A failed translation contributes
no witnesses and leaves its entire guard in the upper approximation.
"""

import re
from dataclasses import dataclass, field

import z3

from . import qcp_import as qcp
from .finite_qcp_terms import NeedsInteger
from .heap_encoding import Expressions, Unsupported, boolean


class NeedsLength(Unsupported):
    """A local, existential sequence needs a constructor depth."""

    def __init__(self, key, maximum=None):
        self.maximum = maximum
        self.key = key
        super().__init__("unbounded_local_shape:" + str(key))


def scalar_guard(item, shared):
    """Necessary facts only. Never conjoin facts from different DNF arms."""
    try:
        (part,) = qcp.assertion_parts(item["text"])
        free = shared - set(qcp.existential_names(part))
        facts = qcp.split_top(part["pure"], ";")
    except (Unsupported, ValueError):
        return z3.BoolVal(True)
    terms = []
    for fact in facts:
        # Terms involving a function, list, local, division or binder are
        # left to exact reduction. Only mathematical integer comparisons
        # and arithmetic in the native diagnostic grammar are projected.
        if not re.fullmatch(r"[a-zA-Z_0-9 +*()!<>=\-\s]+", fact):
            continue
        if set(re.findall(r"[a-zA-Z_]\w*", fact)) - free:
            continue
        try:
            expr = Expressions()
            term = boolean(expr.parse(fact))
            if expr.variables.keys() <= free:
                terms.append(term)
        except Unsupported:
            continue
    return z3.And(terms)


@dataclass
class Slice:
    numbers: dict
    lists: dict
    lengths: dict = field(default_factory=dict)


@dataclass
class Bounds:
    """One end of the relation. Only a closed remainder permits exclusion."""

    budget: int
    attempts: int = 0
    cuts: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    reasons: list = field(default_factory=list)

    def omit(self, guard, reason):
        self.gaps.append(guard)
        if str(reason) not in self.reasons:
            self.reasons.append(str(reason))

    def remainder(self):
        return z3.Or(self.gaps)

    def describe(self):
        return {
            "attempts": self.attempts,
            "cuts": self.cuts,
            "unresolved": self.reasons,
        }

    def expand(self, compile_one, item, shared, context, guard, *, allow_lists):
        """Yield supported slices, recording every omitted region.

        A demand can also arise in an exit. The caller conjoins every
        specialization with its binding equalities *before* self-composition.
        """
        work = [(context, guard)]
        while work:
            current, region = work.pop()
            if self.attempts >= 64:
                self.omit(region, "refinement_budget")
                continue
            self.attempts += 1
            try:
                branch = compile_one(current)
            except NeedsLength as exc:
                if exc.key in current.lengths:
                    self.omit(region, exc)
                    continue
                complete = exc.maximum is not None and exc.maximum <= 3
                if not complete:
                    self.omit(region, exc)
                sizes = list(range(exc.maximum + 1 if complete else 4))
                self.cuts.append(
                    {
                        "local_sequence": exc.key,
                        "lengths": sizes,
                        "exhaustive": complete,
                    }
                )
                for n in reversed(sizes):
                    child = Slice(
                        current.numbers, current.lists, current.lengths | {exc.key: n}
                    )
                    work.append((child, region))
            except NeedsInteger as exc:
                names = sorted((shared & exc.names) - current.numbers.keys())
                if not names:
                    self.omit(region, exc)
                    continue
                children, rest = self._partition(region, names)
                self.cuts.append(
                    {"integers": names, "values": [d for d, _ in children]}
                )
                self.omit(rest, exc)
                for assignments, restriction in reversed(children):
                    work.append(
                        (
                            Slice(
                                current.numbers | assignments,
                                current.lists,
                                current.lengths,
                            ),
                            restriction,
                        )
                    )
            except Unsupported as exc:
                self.omit(region, exc)
                # The prefix of the natural numbers is a lower bound, never
                # the semantics of list. Elements remain fresh shared symbols.
                if allow_lists:
                    name = next(
                        (
                            n
                            for n, xs in current.lists.items()
                            if xs is None
                            and re.search(r"\b" + re.escape(n) + r"\b", item["text"])
                        ),
                        None,
                    )
                    if name is not None:
                        self.cuts.append(
                            {"shared_sequence": name, "lengths": [0, 1, 2, 3]}
                        )
                        for n in reversed(range(4)):
                            xs = [f"qcp_free_list_{name}_{i}" for i in range(n)]
                            work.append(
                                (
                                    Slice(
                                        current.numbers,
                                        current.lists | {name: xs},
                                        current.lengths,
                                    ),
                                    region,
                                )
                            )
            else:
                if branch is not None:
                    yield current, branch

    def _partition(self, guard, names):
        """Project a scalar guard onto the demanded tuple, not the entire model."""
        terms = [z3.Int("var::" + name) for name in names]
        solver = z3.Solver()
        solver.set(timeout=min(self.budget, 50))
        solver.add(guard)
        children = []
        for _ in range(4):
            # Prefer small constructors without changing the residual domain.
            preferred = z3.And([z3.And(0 <= x, x <= 3) for x in terms])
            if solver.check(preferred) != z3.sat and solver.check() != z3.sat:
                break
            model = solver.model()
            values = [model.eval(t, model_completion=True).as_long() for t in terms]
            choice = z3.And([t == v for t, v in zip(terms, values, strict=True)])
            children.append(
                (dict(zip(names, values, strict=True)), z3.And(guard, choice))
            )
            solver.add(z3.Not(choice))
        # Keep the residual as a formula. Even a solver timeout at enumeration
        # cannot cause an uncovered model to disappear.
        return children, z3.And(list(solver.assertions()))
