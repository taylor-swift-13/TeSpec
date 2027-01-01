"""Projection selection and accounting without a raw archive or a Rocq process."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import folding_replay as replay


class FoldingReplayTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.output = self.folder / "evidence.json"
        bodies = dict(a="x |-> i |-- IntArray.seg x", b="x |-> i |-- emp",
                      c="y |-> j |-- IntArray.full y", d="True")
        raw = ("".join(f"Definition {n} := {b}.\n" for n, b in bodies.items())
               + "Module Type VC_Correct.\n"
               + "".join(f"Axiom proof_of_{n} : {n}.\n" for n in bodies)
               + "End VC_Correct.\n").encode()
        goal = self.folder / "goal.v"
        goal.write_bytes(raw)
        self.groups, batches, jobs = {}, [], []
        for suite, arm in (("fe", "inline"), ("qcp", "modular")):
            key = (suite, "task", "input", arm)
            rows = [dict(index=i // 2, name=n) for i, n in enumerate(bodies)]
            counts = dict(roots=4, comparable=3, fewer_cells=3, more_arrays=2, both=2)
            self.groups[key] = dict(key=list(key), counts=counts, roots=rows, goal_sha256=replay.sha(goal))
            path = self.folder / (arm + ".json")
            vc = dict(files={"goal": str(goal)}, manifest=str(path))
            path.write_text(json.dumps(vc))
            case = dict(vc=vc, arm=arm)
            for _ in range(2):  # Two submission batches share one original module per arm.
                batches.append(dict(key=list(key)))
                jobs.append((case, []))
        self.header = dict(inventory_sha256="a" * 64)
        ref = patch.object(replay, "reference", return_value=({}, self.header, self.groups))
        remote = patch.object(replay.word_replay, "select", return_value=(
            dict(inventory=self.header["inventory_sha256"], groups=batches), jobs))
        for stub in (ref, remote):
            stub.start()
            self.addCleanup(stub.stop)

    def compile(self, case, raw, names):
        self.assertEqual(names, ["a", "c"])
        script, _ = replay.program(names, {})
        return [dict(status=s, goal_sha256=replay.sha256(raw).hexdigest(), compiler_sha256="1" * 64,
                     program_sha256=replay.sha256(script.encode()).hexdigest(), assumptions=["Library.axiom"],
                     **({"reason": "search_open"} if s == "OPEN" else {}))
                for s in ("CHECKED", "OPEN")]

    def cli(self, *args):
        with patch("sys.argv", ["folding", str(self.output), *args]), redirect_stdout(io.StringIO()):
            replay.main()

    def test_select_all_arms_once_and_exact_positive_roots(self):
        plan, work = replay.select(self.folder)
        self.assertEqual(len(work), 2)
        replay.audit_plan(plan)
        for group in plan["groups"]:
            self.assertEqual(group["roots"], [dict(index=0, name="a"), dict(index=1, name="c")])
        bad = deepcopy(plan)
        bad["groups"].pop()
        with self.assertRaisesRegex(ValueError, "selected arms"):
            replay.audit_plan(bad)
        bad = deepcopy(plan)
        bad["groups"][0]["roots"][1]["index"] = 0
        with self.assertRaisesRegex(ValueError, "duplicate root"):
            replay.audit_plan(bad)

    def test_original_records_and_entire_census_are_bound(self):
        arm = next(iter(self.groups.values()))
        arm["counts"]["both"] = 0
        with self.assertRaisesRegex(ValueError, "shape census"):
            replay.select(self.folder)
        (self.folder / "goal.v").write_text("Changed.")
        with self.assertRaisesRegex(ValueError, "original module"):
            replay.select(self.folder)
        self.header["inventory_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "submitted queries"):
            replay.select(self.folder)

    def test_resume_only_complete_arms_and_never_lift_a_projection(self):
        source = ("--source", str(self.folder))
        plan, work = replay.select(self.folder)
        with patch.object(replay, "prove_group", side_effect=[self.compile(*work[0]), RuntimeError()]):
            with self.assertRaises(RuntimeError):
                self.cli("--run", *source)
        self.assertFalse(self.output.exists())
        with patch.object(replay, "prove_group", side_effect=self.compile) as compiler:
            with self.assertRaisesRegex(ValueError, "stale checkpoint"):
                replay.run(self.output, dict(plan, changed=True), work, resume=True)
            self.cli("--run", "--resume", *source)
            self.cli("--verify", *source)
            self.cli("--audit")
            compiler.assert_called_once_with(*work[1])
        data = replay.read(self.output)
        self.assertEqual(data["summary"]["projections"], {"CHECKED": 2, "OPEN": 2})
        self.assertEqual(data["summary"]["completed_arms"], 2)
        self.assertNotIn("paired", data["summary"])
        self.assertNotIn(str(self.folder), self.output.read_text())
        data["reports"][0][0]["answer"]["status"] = "OPEN"
        with self.assertRaises(ValueError):
            replay.summary(data)

    def test_mixed_or_nonportable_receipts(self):
        plan, work = replay.select(self.folder)
        with patch.object(replay, "prove_group") as compiler, self.assertRaisesRegex(ValueError, "different arm"):
            replay.run(self.output, plan, work[::-1])
        compiler.assert_not_called()
        for update in (dict(status="PASS"), dict(program_sha256="2" * 64), dict(compiler_sha256="3" * 64),
                       dict(goal_sha256="4" * 64), dict(reason="/tmp/path"), dict(paired="PASS")):
            answers = self.compile(*work[0])
            answers[1].update(update)
            with self.subTest(update=update), patch.object(replay, "prove_group", return_value=answers):
                with self.assertRaises(ValueError):
                    replay.run(self.output, plan, work)
            self.assertFalse(self.output.exists())

    def test_batch_checks_projected_types_and_audits_each_proof_separately(self):
        from spectest import auto_decide as ad

        _, work = replay.select(self.folder)
        case, raw, names = work[0]
        case["vc"]["immutable_sha256"] = dict(goal=replay.sha256(raw).hexdigest())

        def compile_projection(vc, guard, source, script, deadline, *, compiler_evidence):
            self.assertEqual(raw, source)
            for i, name in enumerate(names):
                self.assertIn(f"eval unfold {name} in {name} in project_root p", script)
                self.assertIn(f"let t := type of checked_{i} in tryif constr_eq t projected_{i}", script)
                self.assertNotIn(f"tryif constr_eq t {name} ", script)
            compiler_evidence["sha256"] = "c" * 64
            return ("TESPEC_BATCH 0 CHECKED\nTESPEC_BATCH 1 CHECKED\nTESPEC_DECIDE_ASSUMPTIONS\n"
                    "TESPEC_DECIDE_ROOT 0\nClosed under the global context\n"
                    "TESPEC_DECIDE_ROOT 1\nAxioms:\nunsafe : False\n"
                    + "".join(f"TESPEC_LOCATE {n}\nConstant {ad._ASSUMPTIONS[n]}\n"
                              for n in sorted(ad._ASSUMPTIONS)))

        with patch("spectest.auto_original_arm._compile_original", side_effect=compile_projection) as compiler:
            answers = replay.prove_group(case, raw, names)
            compiler.assert_called_once()
        self.assertEqual([r["status"] for r in answers], ["CHECKED", "OPEN"])
        self.assertEqual(answers[1]["reason"], "outside_policy")


class PublishedInventoryTests(unittest.TestCase):
    def test_prior_census_contains_both_suites_and_arms(self):
        _, header, groups = replay.reference()
        self.assertEqual(header["roots"], sum(len(g["roots"]) for g in groups.values()))
        self.assertEqual(header["proof_only"], len({k[:3] for k in groups}))
        targets = [k for k, g in groups.items() if g["counts"]["both"]]
        self.assertEqual({k[0] for k in targets}, {"fe", "qcp"})
        self.assertEqual({k[3] for k in targets}, {"inline", "modular"})
