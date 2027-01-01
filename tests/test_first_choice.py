"""A restricted diagnostic cannot silently keep another proof strategy."""
import unittest
from tools.benchmark.first_choice import first_only


class FirstChoiceTests(unittest.TestCase):
    def test_outer_choice_is_unambiguous(self):
        body = "(forall (x: Z), TT && emp |-- “ (x = x) ” && emp)"
        script = first_only("fallback", ["r"], None, body=body)
        self.assertIn("timeout 1 (exact ", script)
        self.assertNotIn("fallback", script)

    def test_heap_choice_keeps_only_the_first_tuple(self):
        step = "solve [timeout 1 (left; exists 0; unshelve (local_check m mem))]"
        self.assertEqual(first_only("first [" + step + " | other]", ["r"], None),
                         "first [" + step + "]")

    def test_unrecognized_clause_is_not_evidence(self):
        for script in ["other", "first [solve [timeout 1 (auto)] | other]",
                       "first [solve [timeout 1 (exact x)] | nested] | other"]:
            with self.subTest(script=script), self.assertRaises(ValueError):
                first_only(script, ["r"], None)
