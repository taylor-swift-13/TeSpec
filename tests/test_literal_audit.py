"""The literal diagnostic stays separate from the published Auto verdicts."""

import tempfile
import unittest
from pathlib import Path

from tools.benchmark import literal_audit as audit


def raw(body):
    return (
        "Definition other := (GlobalStrings Elsewhere).\n"
        f"Definition entry := {body}.\n"
        "Module Type VC_Correct. Axiom proof_of_entry : entry. End VC_Correct."
    ).encode()


class LiteralAuditTests(unittest.TestCase):
    def test_original_definition_selects_map_independently_of_its_name(self):
        vc = raw("exists x : Z, ~ ((P x ** (GlobalStrings Addresses)) |-- F)")
        self.assertEqual(audit.literal_parameter(vc, "entry"), "Addresses")
        with self.assertRaisesRegex(ValueError, "interface"):
            audit.literal_parameter(vc, "other")

    def test_unrelated_text_does_not_select_a_goal(self):
        vc = raw('F "(GlobalStrings LM)" (* (GlobalStrings LM) *)')
        self.assertIsNone(audit.literal_parameter(vc, "entry"))

    def test_local_map_is_not_an_imported_parameter(self):
        vc = raw("exists (LM : string -> Z), (GlobalStrings LM)")
        with self.assertRaisesRegex(ValueError, "locally bound"):
            audit.literal_parameter(vc, "entry")

    def test_incompatible_changed_and_ambiguous_imports_are_rejected(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "Map.v"
            dep = {"module": "Map", "staged": str(path)}
            vc = {
                "coq_dependencies": [dep],
                "runtime_dependencies": [
                    {"module": audit.SL, "compiled_sha256": "f" * 64}
                ],
            }
            path.write_text("Parameter LM : string -> Z.")
            dep["sha256"] = audit.sha(path)
            self.assertEqual(audit.imports(vc, "LM"), "Map.LM")
            path.write_text("Parameter LM : Z -> Z.")
            with self.assertRaisesRegex(ValueError, "digest"):
                audit.imports(vc, "LM")
            dep["sha256"] = audit.sha(path)
            with self.assertRaisesRegex(ValueError, "unresolved"):
                audit.imports(vc, "LM")
            path.write_text("Parameter LM : string -> addr.")
            dep["sha256"] = audit.sha(path)
            vc["coq_dependencies"].append(dict(dep, module="Another"))
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                audit.imports(vc, "LM")

    def test_dependency_report_rejects_extra_or_shadowed_axioms(self):
        names = {
            k.rsplit(".", 1)[1]: v
            for k, v in audit.ASSUMPTION_IDENTITIES.items()
            if k.startswith("CNotation.sizeof_")
        }
        names.update({k: audit.RULES + k for k in audit.RESOURCE})
        names["LM"] = "Map.LM"
        log = "TESPEC_DECIDE_ASSUMPTIONS\n"
        for i in (0, 1):
            log += f"TESPEC_DECIDE_ROOT {i}\nAxioms:\n"
            log += "".join(f"{k} : type\n" for k in names if i or k != "LM")
        log += "".join(f"TESPEC_LOCATE {k}\nConstant {v}\n" for k, v in names.items())
        self.assertEqual(audit.dependencies(log, "Map.LM"), sorted(names.values()))
        for altered in (
            log.replace("Axioms:\n", "Axioms:\nExtra : False\n", 1),
            log.replace("Constant Map.LM", "Constant Other.LM"),
            log.replace("GlobalStrings_split : type\n", ""),
        ):
            with self.assertRaises(ValueError):
                audit.dependencies(altered, "Map.LM")

    def test_archived_results_match_the_original_require_and_extra_axiom(self):
        report = audit.read(audit.LEDGER.with_name("literal-audit.json"))
        ledger = audit.read(audit.LEDGER)
        binary = ledger["binary_sha256"]
        self.assertEqual(audit.verify(report, ledger, binary), len(report["inputs"]))
        hit = report["inputs"][0]
        rows = audit.unique(ledger["inputs"], lambda r: (r["task"], r["input"]))
        entry = rows[hit["task"], hit["input"]]
        for key in ("decision", "root", "binding_sha256", "context_sha256", "goal_sha256"):
            original = entry[key]
            entry[key] = "changed"
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "changed diagnostic"):
                audit.verify(report, ledger, binary)
            entry[key] = original
