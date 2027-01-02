"""Small archive controls. Never launch Rocq or inspect an old execution directory."""

import csv
import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from tools.benchmark import event_evidence as audit


class EventArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Earlier evidence supplies real C units and entry values. It does
        # not claim that the old execution emitted first-event receipts.
        cls.series = "links"
        panel = audit.ROOT / "benchmark/comparison" / cls.series
        evidence = audit.ROOT / "paper/evidence"

        def load(tag):
            return audit.read(evidence / f"{cls.series}-{tag}.json")

        records = load("realized")["records"]
        entries = load("access-entries")["receipts"]
        diagnostics = load("denials")
        cls.group = next(r["batch"] for r in entries.values() if len(r["batch"]) > 1)
        cls.overflow = next(
            key
            for key, rec in records.items()
            if len(rec["receipt"]["entry"].get("bindings", {}))
            > len(json.loads(rec["capture"])["args"])
        )
        keys = [*cls.group, cls.overflow]
        cls.records = {k: records[k] for k in keys}
        cls.parents = {k: entries[k] for k in cls.group}
        cls.diag = dict(
            diagnostics, receipts={k: diagnostics["receipts"][k] for k in keys}
        )
        with (panel / "legacy.csv").open() as stream:
            cls.rows = [
                r
                for r in csv.DictReader(stream)
                if "entry_" + r["qcp_input_id"] in keys
            ]
        cls.abi = {
            "schema": "sac-target-layout/v1",
            "architecture_bits": 32,
            "pointer_size": 4,
            "byte_order": "big",
            "memory_rules": "naive_C_Rules",
            "aggregates": [],
            "aliases": [],
        }

    def setUp(self):
        # Avoid the full driver catalog here. Only the two tasks under
        # test contribute to the simulated pair inventory.
        drivers = {k: "main-" + k for k in self.records}
        patches = [
            patch("subprocess.Popen", side_effect=AssertionError("external call")),
            patch.object(audit.check_prefix, "driver_texts", return_value=drivers),
            patch.object(
                audit,
                "prerequisites",
                side_effect=lambda *a, **kw: (
                    self.rows,
                    self.diag,
                    self.records,
                    self.parents,
                    {},
                ),
            ),
        ]
        for mock in patches:
            mock.start()
            self.addCleanup(mock.stop)
        digest = audit._digest(self.abi)
        plan = {
            "layouts": {digest: self.abi},
            "batches": [
                {"inputs": group, "layout_sha256": digest}
                for group in [self.group, [self.overflow]]
            ],
            "records": {
                k: {
                    "arms": {
                        arm: {"batch": int(k == self.overflow)} for arm in audit.ARMS
                    }
                }
                for k in self.records
            },
        }
        samples = audit.samples_from(
            self.rows,
            self.diag["receipts"],
            self.records,
            self.parents,
            None,
            saved=plan,
        )
        panel = audit.ROOT / "benchmark/comparison" / self.series
        evidence = audit.ROOT / "paper/evidence"
        hashes = {
            "panel": audit.sha(panel / "legacy.csv"),
            "access": audit.sha(panel / "access.json"),
            "safety": audit.sha(evidence / f"{self.series}-safety.json"),
        }
        self.archive = audit.publication(
            self.series, self.rows, self.diag["binary_sha256"], hashes, samples, None
        )

    def recheck(self, archive, **kw):
        with patch.object(audit, "read", return_value=archive):
            return audit.audit(self.series, **kw)

    def test_round_trip_rebuilds_both_parents(self):
        recovered = self.recheck(json.loads(json.dumps(self.archive)))
        self.assertEqual(recovered["summary"]["arm_receipts"], 2 * len(self.records))
        self.assertEqual(recovered["summary"]["paired"], {"CRASH": len(self.rows)})
        for key, row in recovered["records"].items():
            prerequisite = self.parents.get(key, self.records[key]["receipt"])
            for arm in audit.ARMS:
                self.assertEqual(
                    row["arms"][arm]["parent_sha256"], audit._digest(prerequisite)
                )
            self.assertEqual(row["prefix_safety"]["status"], "REFUTED")
        self.assertEqual(recovered["summary"]["batches"], 2)

    def test_independent_receipts_and_summaries(self):
        key = self.group[0]
        for path, value in [
            (("summary", "inputs"), 0),
            (("records", key, "source_sha256"), "changed"),
            (("records", key, "main_sha256"), "changed"),
            (("records", key, "prefix_safety", "operation", "kind"), "other"),
            (("records", key, "arms", "inline", "position"), False),
            (("records", key, "arms", "modular", "parent_sha256"), "changed"),
            (("records", key, "arms", "inline", "receipt_sha256"), "changed"),
            (("records", key, "arms", "modular", "batch"), -1),
            (("batches", 0, "program_sha256"), "changed"),
            (("batches", 0, "assumptions"), ["extra"]),
            (("layouts", audit._digest(self.abi), "pointer_size"), 8),
        ]:
            candidate = deepcopy(self.archive)
            obj = candidate
            for component in path[:-1]:
                obj = obj[component]
            obj[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.recheck(candidate)

    def test_partition_order_and_coverage(self):
        i = self.archive["records"][self.group[0]]["arms"]["inline"]["batch"]
        changes = [self.group[::-1], self.group[1:], self.group * 2, [self.overflow]]
        for change in changes:
            altered = deepcopy(self.archive)
            altered["batches"][i]["inputs"] = change
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.recheck(altered)

    def test_missing_arm_or_wrong_prerequisite(self):
        altered = deepcopy(self.archive)
        del altered["records"][self.group[0]]["arms"]["modular"]
        with self.assertRaises(ValueError):
            self.recheck(altered)
        with (
            patch.dict(self.parents, {self.overflow: {}}),
            self.assertRaises(ValueError),
        ):
            self.recheck(self.archive)
        diag = self.diag["receipts"][self.overflow]
        with patch.dict(diag, source_sha256="0" * 64), self.assertRaises(ValueError):
            self.recheck(self.archive)

    def test_runtime_uses_reconstructed_terms_and_deduplicates(self):
        runtime = audit.bundled_qcip_root()

        def verify(group, deadline):
            _, item = group[0]
            self.assertTrue(
                all(
                    case["vc"] == {"qcip_root": str(runtime.resolve())}
                    and case["target_layout"] == self.abi
                    for case, _ in group
                )
            )
            text = audit.event.program([it for _, it in group])
            self.assertIn("must_stop", text)
            return {
                "compiler_sha256": item["compiler_sha256"],
                "prelude_sha256": item["prelude_sha256"],
                "program_sha256": audit.safety.digest(text),
                "goal_sha256": audit.safety.digest(audit.safety.HEADER),
                "assumptions": [],
            }

        with patch.object(audit.event, "verify", side_effect=verify) as prover:
            self.recheck(self.archive, runtime=runtime)
            self.assertEqual(prover.call_count, 2)
        with (
            patch.object(audit.event, "verify", return_value={}),
            self.assertRaises(ValueError),
        ):
            self.recheck(self.archive, runtime=runtime)


if __name__ == "__main__":
    unittest.main()
