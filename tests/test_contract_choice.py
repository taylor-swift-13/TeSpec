"""Range and separation side conditions of joint witness synthesis."""

import unittest

from spectest.contract_choice import choices
from spectest.contract_terms import Terms
from spectest.finite_qcp_terms import prelude_terms
from tests.test_contract_synthesis import INT, arm


class JointWitnessTests(unittest.TestCase):
    def cover(self, pre, post):
        c = {
            "args": [
                {"symbol": x, "type": "Z", "layout": INT} for x in ("u", "v", "m", "n")
            ],
            "result": "out",
            "return_type": "int32",
            "return_binder": {"symbol": "out", "type": "Z"},
            "return_layout": INT,
            "type_parameters": [],
            "with": [],
            "require": [pre],
            "ensure": [post],
        }
        token = prelude_terms.set(True)
        try:
            return choices(c, Terms({"architecture_bits": 32}, [], None, None, {}))
        finally:
            prelude_terms.reset(token)

    def test_alpha_renamed_coefficients(self):
        pre = "INT_MIN < m; INT_MIN < n"
        stores = "has_permission(u, signed int); has_permission(v, signed int)"
        out = "out == Zgcd(m, n); ((m * z) + (n * w)) == Zgcd(m, n)"
        body = "store(v, w, signed int); store(u, z, signed int)"

        def pair(p=pre, q=out, storage=body):
            return self.cover(arm(p, stores), arm(q, storage, w="Z", z="Z"))

        self.assertEqual(len(pair()[0]["alternatives"]), 3)
        self.assertFalse(pair(p=""))
        self.assertFalse(pair(q=out + "; w == 0"))
        self.assertFalse(pair(q=out.replace("(n * w)", "(m * w)")))
        self.assertFalse(pair(storage=body.replace("store(v", "store(u")))

    def test_local_value_must_be_representable(self):
        post = arm("abstract(m, out)")
        self.assertTrue(self.cover(arm("abstract(m, k); 0 <= k; k <= 17", k="Z"), post))
        self.assertFalse(self.cover(arm("abstract(m, k); 0 <= k", k="Z"), post))
        self.assertFalse(
            self.cover(arm("abstract(n, k); 0 <= k; k <= 17", k="Z"), post)
        )
