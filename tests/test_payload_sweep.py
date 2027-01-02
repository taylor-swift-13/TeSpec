"""The payload control must preserve aliases, definedness and scalar arguments."""
import unittest

from tools.benchmark.payload_sweep import change


class PayloadSweep(unittest.TestCase):
    def setUp(self):
        self.entry = dict(args={"n": 12, "p": 12}, memory=[
            dict(address=12, type="int", value=-12),
            dict(address=16, type="void*", value=12),
            dict(address=20, type="int", value=None),
        ])
        self.driver = """int main(void) {
  row[0].k = -12;
  ptr = 12;
  TESPEC_CELL(12, row[0].k, 1, "int");
  TESPEC_CELL(16, ptr, 1, "void*");
  TESPEC_CELL(20, other, 0, "int");
  f(&row[0], 12);
  return 0;
}
"""

    def test_only_a_literal_in_a_registered_lvalue_changes(self):
        out, expected, count = change(self.driver, self.entry, "negate")
        self.assertEqual((out, count), (self.driver.replace("= -12", "= 12"), 1))
        self.assertEqual(expected["args"], self.entry["args"])
        self.assertEqual(expected["memory"][1:], self.entry["memory"][1:])
        self.assertEqual(expected["memory"][0]["value"], 12)
        self.assertEqual(self.entry["memory"][0]["value"], -12)

    def test_inconsistent_and_ambiguous_sources_are_rejected(self):
        for src in (
            self.driver.replace("= -12", "= -10"),
            self.driver.replace("= -12;", "= 3;\n  row[0].k = -12;"),
            self.driver.replace("= -12;", "= 1-13;"),
            self.driver.replace("20, other, 0", "12, other, 1"),
        ):
            with self.assertRaises(ValueError):
                change(src, self.entry, "translate")
