"""A completed parse must not retain the default Z3 context through its visitor."""

import gc
import unittest
import weakref

from spectest.heap_encoding import Expressions, Unsupported


class SolverLifetime(unittest.TestCase):
    def test_no_cycle_even_on_rejection(self):
        def parse(source):
            env = Expressions()
            try:
                env.parse(source)
            except Unsupported:
                pass
            return weakref.ref(env), weakref.ref(env.variables["k"])

        active = gc.isenabled()
        gc.disable()
        try:
            for src in ("k + k * 2 < 9", "k + call()", "k // 0"):
                env, term = parse(src)
                self.assertIsNone(env())
                self.assertIsNone(term())
        finally:
            if active:
                gc.enable()
