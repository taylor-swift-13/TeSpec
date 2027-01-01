"""Require an unconditional typed access corroborated by both reports."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import access_audit as audit


def sample(op="read", value=1):
    name = "buffer"
    source = "int inspect(int *buffer)\n/*@ Require emp Ensure emp */\n" + (
        "{ return *buffer; }" if op == "read" else "{ *buffer = 1; return 0; }"
    )
    entry = {
        "args": {name: 8192},
        "memory": [{"address": 8192, "type": "int", "value": value}],
    }
    unit, _ = audit.specialize_entry_source(
        source, "inspect", {}, argument_bindings=entry["args"]
    )
    access = audit.first_access(unit, "inspect")
    reason = f"missing_{op}_permission"
    case = {
        "id": "probe",
        "scope": "execution",
        "status": "CRASH",
        "returncode": 1,
        "precondition_result": "SAT",
        "executor_reported_status": "CRASH",
        "reason": reason,
        "executor_error": {
            "fault_code": reason,
            "line": access["line"],
            "column": access["column"],
        },
        "arguments": entry["args"],
        "architecture_bits": 32,
        "execution_completed": False,
        "instance": {
            "initial_memory": [],
            "final_memory": None,
            "entry_branch": 1,
            "return_count": 0,
            "predicate_unfolds": 0,
        },
        "memory_search": {
            "fixed": True,
            "memory_scope": "caller",
            "caller_frame": entry["memory"],
            "plan": {"cells": entry["memory"]},
        },
        "vc_results": [],
        "resource_transfers": [],
        "abstraction_events": [],
        "sampling_events": [],
    }
    return source, unit, access, entry, case


class FirstAccessTests(unittest.TestCase):
    def test_hybrid_keeps_the_postcondition_and_rejects_changed_code(self):
        original = sample()[0]
        parent = original.replace(
            "Require emp Ensure emp",
            "With v Require data_at(buffer,int,v) Ensure __return == v",
        )
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(audit, "ROOT", Path(tmp)),
        ):

            def save(name, text):
                path = Path(tmp) / name / "qcp" / "source.c"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
                meta = {
                    "id": name,
                    "baseline": "parent",
                    "implementation_id": "same",
                    "files": {
                        "qcp": {
                            "path": str(path.relative_to(tmp)),
                            "sha256": audit.sha(path),
                        }
                    },
                }
                (path.parents[1] / "manifest.json").write_text(json.dumps(meta))
                return path

            path = save("child", original)
            save("parent", parent)
            versions = audit.variants(path, "inspect")
            self.assertEqual(versions["original"], original)
            self.assertEqual(versions["parent"], parent)
            self.assertEqual(
                versions["parent_require"], parent.replace("__return == v", "emp")
            )
            save("parent", parent.replace("return *buffer", "return 42"))
            with self.assertRaisesRegex(ValueError, "changed implementation"):
                audit.variants(path, "inspect")

    def test_unconditional_first_action(self):
        for body in (
            "return *slot;",
            "int copy = *slot; return copy;",
            "*slot = 3; return 0;",
            "*slot = *slot + 1; return 0;",
        ):
            with self.subTest(body=body):
                text = "int f(unsigned int *slot) { " + body + " }"
                access = audit.first_access(text, "f")
                self.assertEqual(access["type"], "unsigned int")
                self.assertEqual(access["parameter"], "slot")
                self.assertEqual(access["column"], text.rindex("*"))
        for body in (
            "if (slot) return *slot;",
            "fetch(slot); return *slot;",
            "*slot = fetch();",
            "return slot[1];",
            "return *slot++;",
            "return 0; /* return *slot; */",
            "return sizeof *slot;",
            "*slot = *slot && 0;",
            "*slot = *slot + f(slot);",
            "*slot = *other + 1;",
        ):
            with self.subTest(body=body):
                self.assertIsNone(
                    audit.first_access("int f(int *slot) { " + body + " }", "f")
                )
        self.assertIsNone(
            audit.first_access("int f(int *p, int a[g()]) {return *p;}", "f")
        )
        for ty in ("volatile int *", "int *volatile "):
            self.assertIsNone(audit.first_access(f"int f({ty}p) {{return *p;}}", "f"))

    def test_denied_reads_need_the_exact_precondition_and_typed_entry(self):
        _, _, op, entry, case = sample(value=None)
        spec = "Require undef_data_at(buffer, int) Ensure emp"
        self.assertEqual(audit.read_obstruction(op, entry, spec), "unspecified")
        for other in (spec.replace("buffer", "x"), spec.replace("int", "short"),
                      spec.replace(" Ensure", " * rest Ensure"), "Require emp Ensure emp"):
            self.assertIsNone(audit.read_obstruction(op, entry, other))
        for cell in ({"value": 2}, {"address": 32}, {"type": "short"}):
            modified = dict(entry, memory=[dict(entry["memory"][0], **cell)])
            self.assertIsNone(audit.read_obstruction(op, modified, spec))
        null = {"args": {"buffer": 0}, "memory": []}
        self.assertEqual(audit.read_obstruction(op, null, "Require emp Ensure emp"), "absent")
        self.assertIsNone(audit.read_obstruction(op, null, spec))
        self.assertIsNone(audit.read_obstruction(dict(op, operation="write"), entry, spec))

        case["reason"] = case["executor_error"]["fault_code"] = "uninitialized_read"
        case["memory_search"].update(caller_frame=[], exact_memory_match=True)
        case["instance"]["initial_memory"] = [dict(entry["memory"][0], type="signed int")]
        self.assertTrue(audit.witness(op, entry, case, obstruction="unspecified"))
        case["instance"]["initial_memory"][0]["value"] = 1
        self.assertIsNone(audit.witness(op, entry, case, obstruction="unspecified"))

    def test_undefined_caller_storage_permits_only_a_write_probe(self):
        for op, value, accept in [
            ("write", None, True),
            ("read", None, False),
            ("read", 0, True),
        ]:
            _, _, access, entry, case = sample(op, value)
            self.assertEqual(bool(audit.witness(access, entry, case)), accept)
            self.assertEqual(case["status"], "CRASH")
        self.assertIsNone(audit.witness(dict(access, type="unsigned int"), entry, case))
        null = {"args": {"buffer": 0}, "memory": []}
        self.assertIsNone(
            audit.witness(access, null, dict(case, arguments=null["args"]))
        )

    def test_entry_identity_and_no_intervening_effect(self):
        _, _, access, entry, case = sample()
        for key, value in [
            ("arguments", {}),
            ("precondition_result", "UNKNOWN"),
            ("reason", "unresolved_read_permission"),
            ("resource_transfers", [1]),
            ("instance.initial_memory", entry["memory"]),
            ("instance.external_calls", [{}]),
            ("executor_error.line", 42),
            ("memory_search.caller_frame", []),
            ("memory_search.fixed", False),
        ]:
            wrong = deepcopy(case)
            item = wrong
            *path, field = key.split(".")
            for k in path:
                item = item[k]
            item[field] = value
            with self.subTest(key=key):
                self.assertIsNone(audit.witness(access, entry, wrong))
        case["memory_search"]["caller_frame"] = [dict(entry["memory"][0], value=77)]
        with self.assertRaisesRegex(ValueError, "different frame"):
            audit.witness(access, entry, case)

    def test_replay_checks_each_raw_arm_and_specialization(self):
        source, unit, _, entry, case = sample()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "job.json").write_text('{"qcp":{}}')
            original = root / "source.c"
            original.write_text(source)
            point = {"id": "probe", "source": str(original)}
            capture = root / "inputs/probe"
            capture.mkdir(parents=True)
            (capture / "entry.json").write_text(json.dumps(entry))
            report = {"function": "inspect", "branches": {}}
            for arm in audit.ARMS:
                folder = root / arm
                directory = folder / "native/artifacts/probe"
                directory.mkdir(parents=True)
                cfile, raw = directory / "input.c", directory / "executor.json"
                cfile.write_text(unit)
                row = dict(
                    case,
                    execution_strategy=arm,
                    generated_source=str(cfile),
                    generated_source_sha256=audit.sha(cfile),
                    stdout=str(raw),
                )
                native = dict(
                    row,
                    completed=False,
                    overall="CRASH",
                    schema="sac-spec-test/v1",
                    limit_reason=None,
                )
                payload = {
                    "spec_test": native,
                    "errormessage": case["executor_error"],
                    "functionName": "inspect",
                    "fileName": str(cfile),
                }
                raw.write_text(json.dumps(payload))
                path = folder / "report.json"
                path.write_text(
                    json.dumps(
                        {
                            "results": [row],
                            "function": "inspect",
                            "source": str(original),
                        }
                    )
                )
                report["branches"][arm] = {"report": str(path)}
            (root / "report.json").write_text(json.dumps(report))
            self.assertEqual(audit.certificate(root, point)["address"], 8192)
            payload["spec_test"]["instance"]["initial_memory"] = entry["memory"]
            raw.write_text(json.dumps(payload))
            with self.assertRaisesRegex(ValueError, "native fault"):
                audit.certificate(root, point)
            cfile.write_text(unit.replace("return *buffer", "return 4"))
            with self.assertRaisesRegex(ValueError, "specialized unit"):
                audit.certificate(root, point)
            original.write_text(
                source.replace("Require emp", "Require undef_data_at(buffer,int)")
            )
            self.assertIsNone(audit.certificate(root, point))
            original.write_text('#include "redirect.h"\n' + source)
            (root / "redirect.h").write_text("#define buffer redirect\n")
            self.assertIsNone(audit.certificate(root, point))


if __name__ == "__main__":
    unittest.main()
