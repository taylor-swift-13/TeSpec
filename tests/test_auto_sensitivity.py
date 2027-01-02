"""An interpretation pair is a diagnosis, even if its second member has a real heap."""

import os
import subprocess
import time
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from spectest import auto_sensitivity as pairs
from spectest.auto_abstract_context import _signatures
from spectest.heap_encoding import Unsupported
from tests import test_auto_abstract_context as fixtures


SIG = _signatures("/*@ Extern (measure : Z -> Z) (check : Z -> Z) */")
FIRST = "forall (u: Z) (P: (u = 8)), TT && emp |-- “ ((measure (u)) = 0) ” && emp"
SECOND = """forall (n: Z) (G: (n = (measure (1)))) (H: (n <> 0)),
  ((( &( "local_one" ) )) # Int |-> n)
  ** ((( &( "local_two" ) )) # Int |-> (n + 2))
|-- “ (n < 0) ”"""


class InterpretationPairs(unittest.TestCase):
    def test_joint_model_and_independent_coordinates(self):
        both = {"first": FIRST, "second": FIRST.replace("measure", "check")}
        base, samples = pairs.propose(both, SIG, 1000)
        self.assertEqual(base, {"measure": 0, "check": 0})
        for name, symbol in zip(both, SIG):
            self.assertEqual(list(samples[name]["change"]), [symbol])
            self.assertNotEqual(samples[name]["change"][symbol], base[symbol])

    def test_disjoint_positive_models_cannot_be_pooled(self):
        with self.assertRaises(Unsupported):
            pairs.propose({"first": FIRST, "second": FIRST.replace("= 0", "= 9")}, SIG, 1000)

    def test_every_disjunct_must_fail(self):
        complement = FIRST.replace("= 0", "<> 0")
        with self.assertRaises(Unsupported):
            pairs.propose({"p": rf"({FIRST}) \/ ({complement})"}, SIG, 1000)
        with self.assertRaises(Unsupported):
            pairs.propose({"p": FIRST}, {"measure": "Z -> Prop"}, 1000)

    def context(self, first, second):
        base = fixtures.AbstractContextTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        raw = fixtures._GOAL.decode()
        a, b = fixtures._NAMES
        raw = (raw[:raw.index("Definition ")] +
               f"Definition {a} :=\n{first}.\n\nDefinition {b} :=\n{second}.\n\n" +
               raw[raw.index("Module Type"):])
        c = base.context(raw.encode())
        c.update(status="UNKNOWN", target_layout={}, reason="residual_vc_requires_proof",
                 vc_results=[{"status": "UNKNOWN", "proof_roots": [r]} for r in (a,b)],
                 auto_route={"original_goal_sha256": c["vc"]["immutable_sha256"]["goal"],
                             "proof_root_vc_indices": {"proof_of_" + a: 0, "proof_of_" + b: 1}})
        return c

    def test_stale_and_reordered_evidence_discarded(self):
        c = self.context(FIRST, SECOND)
        original = deepcopy(c)
        for mutation in ("status", "roots", "source"):
            test = deepcopy(c)
            test["interpretation_evidence"] = {"stale": True}
            if mutation == "status":
                test["status"] = "PASS"
            elif mutation == "roots":
                test["vc_results"].reverse()
            else:
                Path(test["generated_source"]).write_text("/*@ Extern (measure : Z -> bool) */")
            with patch.object(pairs, "propose", side_effect=AssertionError):
                pairs.audit({"results": [test]}, time.monotonic() + 10)
            self.assertNotIn("interpretation_evidence", test)
        self.assertEqual(c, original)

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires QCP and Rocq")
    def test_universal_layout_and_no_verdict_credit(self):
        c = self.context(FIRST, rf"({SECOND}) \/ ({SECOND})")
        original = deepcopy(c)
        pairs.audit({"results": [c]}, time.monotonic() + 20)
        ev = c.pop("interpretation_evidence")
        self.assertEqual(c, original)
        self.assertEqual(ev["constant_results"], {"measure": 0})
        self.assertEqual(ev["disjoint_stack_words"], {"local_one": 4, "local_two": 8})
        self.assertEqual(ev["proof"]["assumptions"], [pairs.safety.PARAMETER])
        self.assertEqual(set(ev["alternatives"]), set(fixtures._NAMES))

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires QCP and Rocq")
    def test_aliased_split_cannot_forge_a_countermodel(self):
        c = self.context(FIRST, SECOND.replace("local_two", "local_one"))
        with self.assertRaises(subprocess.CalledProcessError):
            pairs.diagnose(c, time.monotonic() + 15)

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires QCP and Rocq")
    def test_pure_exists_and_two_distinct_branches(self):
        existential = FIRST.replace("“", "EX (z: Z), “ (z = 0) ” && “")
        c = self.context(FIRST, rf"({FIRST}) \/ ({existential})")
        ev = pairs.diagnose(c, time.monotonic() + 15)
        self.assertEqual(ev["proof"]["assumptions"], [])
        self.assertEqual(ev["disjoint_stack_words"], {})
        self.assertEqual(len(ev["alternatives"][fixtures._NAMES[1]]["instances"]), 2)
