"""A closed snapshot suggests a split whose complete spatial VC stays mandatory."""

import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest.auto_root_witnesses import root_bodies


BINARY = Path(
    os.getenv("TESPEC_TEST_EXECUTOR")
    or os.getenv("SAC_SYMEXEC")
    or Path(__file__).resolve().parents[1] / "bin/tespec-symexec"
).resolve()
CELLS = "4096:I32:7,4100:I32:8,8192:I32:21"
HEAP = "data_at(4096,int,7) * data_at(4100,int,8) * data_at(8192,int,21)"
# With order differs from the argument order of combine. Nothing declares
# that combine is injective or that segment owns the first two cells.
SOURCE = """/*@ Extern Coq (Key :: *) (Chain :: *) */
/*@ Extern Coq (key : Z -> Key) (endkey : Chain) (combine : Key -> Chain -> Chain)
    (opened : Key -> Prop) (segment : Z -> Key -> Chain -> Assertion) */
int inspect(int *p)
  /*@ With (rest:Chain) (k:Key)
      Require opened(k) && segment(p,k,rest)
      Ensure __return == 7 && data_at(p,int,7) * data_at(4100,int,8) */
{ return *p; }
int target(void)
  /*@ With (saved:Chain)
      Require saved == combine(key(9),endkey) && HEAP
      Ensure __return == 28 && HEAP */
{ return inspect((int*)4096) + *(int*)8192; }
""".replace("HEAP", HEAP)


class SnapshotProposalTests(unittest.TestCase):
    def execute(
        self, source=SOURCE, *, mode="inline", cells=CELLS, emit=True, propose=True
    ):
        with TemporaryDirectory() as tmp:
            Path(tmp, "input.c").write_text(source)
            cmd = [
                str(BINARY), "--arch=32", "--input-file=input.c", "--full-auto",
                "--Json-output", "--no-strategy-gen", "--coq-output-dir", "vc",
                "--no-logic-path", "--disable-solver-info", "--no-exec-info",
                "--function", "target", "--concrete-bindings", "--execution-strategy",
                mode, "--call-vc", "--invariant-vc",
            ]
            if emit:
                cmd.append("--emit-residual-vc")
            if cells:
                cmd.extend(["--entry-cells", cells])
            if mode == "inline":
                cmd.append("--concrete-instance")
            else:
                cmd.extend(["--assertion-vc", "--concrete-entry"])
            reply = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=12)
            data = json.loads(reply.stdout)
            self.assertEqual(reply.returncode, 0, data.get("errormessage") or reply.stderr)
            case = data["spec_test"]
            self.assertEqual(case["precondition_result"], "SAT")
            self.assertTrue(case["completed"])
            self.assertEqual(case["overall"], "UNKNOWN")
            instance = case["instance"]
            if mode == "inline":
                self.assertEqual(instance["return_value"], "28" if cells else "7")
                self.assertCountEqual(instance["initial_memory"], instance["final_memory"])
            guards = [v for v in case["vc_results"] if v.get("binding_guard")]
            self.assertEqual(instance.get("binding_proposals", 0), len(guards))
            self.assertEqual(len(guards), int(propose), case.get("limit_reason"))
            if not propose:
                self.assertEqual(case["limit_reason"], "contract_binding_unknown")
                return
            (guard,) = guards
            self.assertEqual(guard["kind"], "partial_solve")
            self.assertEqual(guard["status"], "UNKNOWN")
            self.assertIsNone(case.get("limit_reason"))
            self.assertEqual(case["phases"]["postcondition"], "PASS")
            (root,) = guard["proof_roots"]
            raw = Path(tmp, "vc", "input_goal.v").read_bytes()
            return guard, root_bodies(raw, [root])[root]

    def test_complete_spatial_guard_for_each_type_directed_proposal(self):
        for mode in ("inline", "modular"):
            with self.subTest(mode=mode):
                guard, body = self.execute(mode=mode)
                self.assertIn("opened(key(9))", guard["goal"])
                self.assertIn("segment (4096, key(9), endkey)", guard["goal"])
                for cell in ("store(4096, 7,", "store(4100, 8,"):
                    self.assertIn(cell, guard["path"])
                    self.assertNotIn(cell, guard["goal"])
                for side in ("path", "goal"):
                    self.assertEqual(guard[side].count("store(8192, 21,"), 1)
                # Both the original and the frame-cancelled Rocq alternatives
                # must include the predicate, even when named as a pure VC.
                for arm in body.split(r"\/"):
                    pre, goal = " ".join(arm.split()).split("|--")
                    self.assertIn("(4096) # Int |-> 7", pre)
                    self.assertIn("(4100) # Int |-> 8", pre)
                    self.assertIn("(segment 4096 (key (9)) endkey ", goal)
                    self.assertIn("(opened (key (9)) ", goal)

    def test_rejected_guess_is_not_a_counterexample(self):
        guard, _ = self.execute(SOURCE.replace("opened(k)", "k != key(9)"))
        self.assertIn("key(9) != key(9)", guard["goal"])

    def test_whole_value_and_explicit_store_are_checked_together(self):
        source = (
            SOURCE.replace("Z -> Key -> Chain -> Assertion", "Z -> Chain -> Assertion")
            .replace("(k:Key)", "(n:Z)")
            .replace(
                "opened(k) && segment(p,k,rest)",
                "n < 40 && data_at(8192,int,n) * segment(p,rest)",
            )
            .replace("== 7 &&", "== 7 && data_at(8192,int,n) *")
        )
        guard, _ = self.execute(source)
        self.assertIn("21 < 40", guard["goal"])
        self.assertIn("segment (4096, combine(key(9), endkey))", guard["goal"])
        self.assertEqual(guard["goal"].count("store(8192, 21,"), 1)

    def test_snapshot_and_argument_types_must_be_unambiguous(self):
        duplicate = SOURCE.replace("(saved:Chain)", "(saved:Chain) (other:Chain)")
        ambiguous = (
            SOURCE.replace("Key -> Chain ->", "Key -> Key -> Chain ->")
            .replace("(k:Key)", "(k:Key) (k2:Key)")
            .replace("segment(p,k,rest)", "segment(p,k,k2,rest)")
            .replace("combine(key(9),endkey)", "combine(key(9),key(3),endkey)")
        )
        for reason, source in {
            "two snapshots": duplicate.replace("saved ==", "other == endkey && saved =="),
            "same argument types": ambiguous,
            "no arguments": SOURCE.replace("combine(key(9),endkey)", "endkey"),
        }.items():
            with self.subTest(reason=reason):
                self.execute(source, propose=False)

    def test_no_proposal_without_a_closed_spatial_guard(self):
        for reason, source in {
            "unbound existential": SOURCE.replace(
                "Require opened", "Require exists z, z <= 0 && opened"
            ),
            "pure-only input": SOURCE.replace("segment(p,k,rest)", "segment(p,key(2),rest)"),
            "absent interval": SOURCE.replace("segment(p,k,rest)", "segment(12288,k,rest)"),
        }.items():
            with self.subTest(reason=reason):
                self.execute(source, propose=False)
        self.execute(emit=False, propose=False)
        empty = SOURCE.replace(HEAP, "emp").replace("return *p;", "return 7;")
        empty = empty.replace(" + *(int*)8192", "").replace("== 28", "== 7")
        self.execute(empty, cells="", propose=False)

    def test_nested_open_address_cannot_use_outer_closed_snapshot(self):
        relay = """int relay(int *slot)
  /*@ With (local:Chain)
      Require local == combine(key(slot),endkey) && data_at(4096,int,7) * data_at(4100,int,8)
      Ensure __return == 7 && data_at(4096,int,7) * data_at(4100,int,8) */
{ return inspect((int*)4096); }
"""
        source = SOURCE.replace("int target", relay + "int target").replace(
            "{ return inspect((int*)4096) +", "{ int n = 3; return relay(&n) +"
        )
        self.execute(source, propose=False)
        guard, _ = self.execute(source.replace("relay(&n)", "relay((int*)4096)"))
        self.assertIn("segment (4096, key(4096), endkey)", guard["goal"])
