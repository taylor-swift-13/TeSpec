"""Independent obligations for symbolic domains, slots and physical witnesses."""

import unittest
from types import SimpleNamespace

import z3

from spectest.contract_ground import Var
from spectest.contract_interval import Syntax, _arrays, _inputs, _ranges, _slot
from spectest.contract_interval_slice import select
from spectest.contract_interval_values import Domain, extremum
from spectest.heap_encoding import Unsupported


def conjunction(*xs):
    a, *rest = xs
    return ("/\\", a, conjunction(*rest)) if rest else a


def span(x, lo, hi):
    return conjunction(("<=", lo, x), ("<", x, hi))


def lookup(seq, i):
    return ("Znth", i, seq, 0)


def peak(seq, lo, hi):
    k = Var("position")
    return ("max_value_of_subset", k, span(k, lo, hi), lookup(seq, k))


class Intervals(unittest.TestCase):
    def setUp(self):
        n, w = z3.Ints("n w")
        self.n, self.w = n, w
        self.s = z3.Solver()
        self.s.add(n >= 0, w >= 1)
        self.ctx = SimpleNamespace(
            lengths={"src": n, "dst": n, "tab": w * n},
            bounds={"src": (z3.IntVal(-2), z3.IntVal(7))},
            inputs={"src"},
            outputs={},
            ret="r",
            env={"n": n, "w": w},
            layout=(-128, 127),
            prove=lambda *goals: self.s.check(z3.Not(z3.And(*goals))) == z3.unsat,
            pre=SimpleNamespace(facts=[]),
            ast=lambda x: x,
        )
        self.d = Domain(self.ctx)

    def test_extremum_requires_attainment_and_capacity(self):
        result = ("=", peak("src", 0, "n"), "r")
        with self.assertRaises(Unsupported):
            _arrays(self.ctx, [result])
        self.s.add(self.n >= 1)
        self.assertEqual(
            _arrays(self.ctx, [result])["return"]["domain"], "range_projection"
        )
        self.ctx.layout = (-128, 6)
        with self.assertRaises(Unsupported):
            _arrays(self.ctx, [result])
        with self.assertRaises(Unsupported):
            extremum(self.d, peak("src", 0, ("+", "n", 1)))

    def test_all_indices_needed_for_read_bound(self):
        i = Var("at")

        def restrict(hi):
            return ("forall", (i,), ("->", span(i, 0, hi), ("<=", lookup("src", i), 2)))

        _ranges(self.ctx, self.d, [restrict(("-", "n", 1))])
        self.assertEqual(self.ctx.bounds["src"][1].as_long(), 7)
        _ranges(self.ctx, self.d, [restrict("n")])
        self.assertEqual(self.ctx.bounds["src"][1].as_long(), 2)

    def test_mixed_radix_is_not_an_unchecked_offset(self):
        i, j = Var("i"), Var("j")
        x, y = z3.Ints("x y")
        d = self.d.bind({i: x, j: y}).assume(0 <= x, x < self.n, 0 <= y, y < self.w)
        slot = ("+", ("*", i, "w"), j)
        self.assertEqual(_slot(d, (i, j), slot, self.n * self.w), 2)
        with self.assertRaises(Unsupported):
            _slot(d, (i, j), slot, self.n * self.w - 1)
        with self.assertRaises(Unsupported):
            _slot(d, (i, j), ("+", ("*", i, ("-", "w", 1)), j), self.n * self.w)
        with self.assertRaises(Unsupported):
            _slot(d, (i,), 0, self.n)

    def test_decoder_needs_full_singleton_coverage(self):
        i, j = Var("i"), Var("j")
        self.ctx.bounds["tab"] = self.ctx.bounds.pop("src")

        def laws(width):
            return [
                ("=", ("Zlength", "src"), "n"),
                (
                    "forall",
                    (i, j),
                    (
                        "->",
                        conjunction(span(i, 0, "n"), span(j, 0, "w")),
                        (
                            "=",
                            peak("src", i, ("+", i, width)),
                            lookup("tab", ("+", ("*", i, "w"), j)),
                        ),
                    ),
                ),
            ]

        with self.assertRaises(Unsupported):
            _inputs(self.ctx, self.d, laws(2))
        answer = _inputs(self.ctx, self.d, laws(("Z.pow", 3, j)))
        self.assertEqual(answer["src"]["source"], "tab")

    def test_distinctness_and_a_witness_are_separate(self):
        x, j = Var("word"), Var("j")

        def result(no_duplicates, extra):
            valid = conjunction(no_duplicates, ("Forall", j, span(j, 0, "n"), x), extra)
            return ("=", ("max_value_of_subset", x, valid, ("Zlength", x)), "r")

        self.s.add(self.n <= 127)
        good = result(("NoDup", x), ("<=", 0, ("Zlength", x)))
        self.assertTrue(_arrays(self.ctx, [good]))
        with self.assertRaises(Unsupported):
            _arrays(self.ctx, [result(("<=", 0, "n"), ("<=", 0, ("Zlength", x)))])
        with self.assertRaises(Unsupported):
            _arrays(self.ctx, [good, ("<=", 1, "r")])
        self.s.add(self.n > 0)
        self.assertTrue(_arrays(self.ctx, [good, ("<=", 1, "r")]))

    def test_slice_weight_must_fit_scalar(self):
        a, b = Var("lo"), Var("hi")
        g = conjunction(("<=", 0, a), ("<", a, b), ("<=", b, "n"))
        term = ("sum", ("sublist", a, b, "src"))
        result = ("=", ("max_value_of_subset", (a, b), g, term), "r")
        self.s.add(self.n >= 1)
        with self.assertRaises(Unsupported):
            _arrays(self.ctx, [result])
        self.s.add(self.n <= 18)
        self.assertTrue(_arrays(self.ctx, [result]))

    def test_column_inactive_on_empty_domain_and_conflicts_rejected(self):
        i = Var("j")
        self.ctx.ret = None
        self.ctx.outputs = {"dst": SimpleNamespace(bounds=(-2, 7))}

        def law(index):
            return (
                "forall",
                (i,),
                (
                    "->",
                    span(i, 0, "n"),
                    ("=", peak("src", 0, ("+", i, 1)), lookup("dst", index)),
                ),
            )

        self.assertTrue(_arrays(self.ctx, [law(i)]))
        for goals in ([law(0)], [law(i), law(i)], [law(("+", i, 1))]):
            with self.assertRaises(Unsupported):
                _arrays(self.ctx, goals)

    def test_symbolic_slot_intersection_checks_the_last_index(self):
        self.ctx.ret = None
        self.ctx.outputs = {"dst": SimpleNamespace(bounds=(-2, 7))}
        i = Var("j")
        target = lookup("dst", i)

        def obligation(stop, capacity):
            return (
                "forall",
                (i,),
                (
                    "->",
                    span(i, 0, stop),
                    conjunction(
                        (">", target, ("-", i, 1)),
                        ("<=", 0, target),
                        (">", capacity, target),
                    ),
                ),
            )

        with self.assertRaises(Unsupported):
            _arrays(self.ctx, [obligation("n", "n")])
        self.s.add(self.n <= 8)
        proof = _arrays(self.ctx, [obligation("n", "n")])
        self.assertEqual(proof["columns"]["dst"]["domain"], "interval_intersection")
        with self.assertRaises(Unsupported):
            _arrays(self.ctx, [obligation("n", ("-", "n", 1))])
        self.s.add(self.n == 0)
        self.assertTrue(_arrays(self.ctx, [obligation("n", -100)]))

    def test_projection_keeps_lexical_binders(self):
        g = Syntax.__new__(Syntax)
        import itertools

        g.count = itertools.count()
        g.budget = 200
        test = "(fun p : Z * Z => let '(a, b) := p in 0 <= a /\\ a < b /\\ b <= top)"
        score = "(fun q : Z * Z => let '(u, v) := q in sum (sublist u v data))"
        env = {"top": "n", "data": "src", "value": "r"}
        code = f"max_value_of_subset Z.le {test} {score} value"
        parse = lambda s: g._parse(s, env, {"MaxMinLib.MaxMin", "AUXLib.ListLib"})
        self.s.add(self.n == 2)
        self.assertTrue(_arrays(self.ctx, [parse(code)]))
        with self.assertRaises(Unsupported):
            parse(code.replace("(u, v)", "(u, u)"))

    def test_maximizing_slice_must_dominate_same_domain(self):
        ctx = self.ctx
        self.s.add(self.n >= 1, self.n <= 100)
        ctx.out, ctx.src, ctx.storage, ctx.prefix, ctx.size = (
            "dst",
            None,
            (-8, 8),
            (("+", "r", 1), 0),
            self.n + 1,
        )
        i, x, w = Var("base"), Var("other"), Var("width")

        def guard(a, b):
            return conjunction(("<=", 0, a), ("<=", 0, b), ("<=", ("+", a, b), "n"))

        def goal(predicate):
            return [
                ("=", "r", ("Zlength", "dst")),
                (
                    "exists",
                    (i,),
                    conjunction(
                        ("=", "dst", ("sublist", i, ("+", i, "r"), "src")),
                        guard(i, "r"),
                        ("forall", (x, w), ("->", predicate, ("<=", w, "r"))),
                    ),
                ),
            ]

        self.assertTrue(select(ctx, goal(guard(x, w))))
        with self.assertRaises(Unsupported):
            select(ctx, goal(guard(x, 1)))
        ctx.size = self.n
        with self.assertRaises(Unsupported):
            select(ctx, goal(guard(x, w)))
