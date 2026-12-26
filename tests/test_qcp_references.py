"""Fixed inputs exercise the original QCP target in both execution modes."""

import csv
import hashlib
import json
import unittest
from collections import Counter

from spectest import core
from spectest.concrete_memory import Memory
from tools import qcp_regression as suite


class ActiveSuiteTests(unittest.TestCase):
    def test_every_active_target_has_exactly_one_fixed_qcp_bind(self):
        _, rows, refs = suite.active_suite()
        _, frozen = suite.load_suite()
        self.assertEqual(len(rows), 398)
        self.assertEqual({r["id"] for r in frozen} - refs.keys(), {"359", "360", "361"})
        for row in rows:
            with self.subTest(key=row["id"]):
                ref = refs[row["id"]]
                job = {"spec": row["spec"] or None, "qcp": {}}
                suite.fixed_job(job, ref)
                (case,) = core._job_bind_cases(job)
                self.assertEqual(case.spec, row["spec"] or None)
                self.assertNotIn('"symbolic"', json.dumps(ref["bind"]))
                if case.memory is not None:
                    self.assertEqual(
                        Memory.from_binding(32, case.memory).snapshot(),
                        sorted(case.memory, key=lambda x: x["address"]),
                    )

    def test_no_other_test_driver_or_spec_override(self):
        for ref in [
            {"c": "check.c"},
            {"bind": {"id": "reference", "spec": "other"}},
            {"bind": {"id": "reference"}, "source": "other.c"},
        ]:
            with self.assertRaises(ValueError):
                suite.fixed_job({"qcp": {}}, ref)

    def test_outcomes_hashes_and_paired_entries(self):
        _, targets, refs = suite.active_suite()
        folder = suite.ACTIVE
        summary = json.loads((folder / "results.json").read_bytes())
        for key, path in [
            ("results_sha256", folder / "results.csv"),
            ("references_sha256", folder / "references.json"),
            ("manifest_sha256", suite.SUITE / "manifest.json"),
        ]:
            self.assertEqual(summary[key], suite.sha(path))
        with (folder / "results.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        for row, target in zip(rows, targets, strict=True):
            for key in ("id", "source", "function", "spec"):
                self.assertEqual(row[key], target[key])
            raw = json.dumps(refs[row["id"]], sort_keys=True, separators=(",", ":"))
            self.assertEqual(
                row["input_sha256"], hashlib.sha256(raw.encode()).hexdigest()
            )
            self.assertEqual(row["inline_entry_sha256"], row["modular_entry_sha256"])
            self.assertEqual(
                row["entry"], "same" if row["inline_entry_sha256"] else "neither"
            )
            self.assertEqual(
                len(row["inline_trace_sha256"]), 64 * int(row["inline_complete"])
            )
            for mode in ("inline", "modular"):
                self.assertIn(row[mode], ("PASS", "FAIL", "UNKNOWN"))
                if not row[mode + "_entry_sha256"]:
                    self.assertEqual(row[mode], "UNKNOWN")
                if not int(row[mode + "_retry"]):
                    self.assertEqual(row[mode], row[mode + "_primary"])
            if row["inline"] in ("PASS", "FAIL"):
                self.assertEqual(row["inline_complete"], "1")
        self.assertEqual(Counter(r["entry"] for r in rows), summary["entry"])
        added = [r for r in rows if r["previous_fixed_inline"] == ""]
        self.assertEqual(len(added), 33)
        for mode in ("inline", "modular"):
            for phase, key in (
                ("previous", "previous_" + mode),
                ("primary", mode + "_primary"),
                ("final", mode),
            ):
                self.assertEqual(Counter(r[key] for r in rows), summary[mode][phase])
            self.assertEqual(Counter(r[mode] for r in added), summary[mode]["new_33"])
            self.assertEqual(
                sum(bool(r[mode + "_entry_sha256"]) for r in rows),
                summary[mode]["entries"],
            )
            records = [
                {
                    "id": int(r["id"]),
                    "status": r[mode],
                    "entry_sha256": r[mode + "_entry_sha256"],
                    "trace_sha256": r["inline_trace_sha256"],
                }
                for r in rows
            ]
            self.assertEqual(suite.differences(records, mode), [])
            records[0]["entry_sha256"] = "changed"
            self.assertEqual(suite.differences(records, mode), [records[0]["id"]])
        self.assertEqual(
            summary["inline"]["complete"], sum(int(r["inline_complete"]) for r in rows)
        )

    def test_previous_residuals_and_all_new_refutations(self):
        meta = json.loads((suite.ACTIVE / "results.json").read_bytes())
        with (suite.ACTIVE / "results.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        cohort = [
            r for r in rows
            if r["previous_inline"] == "PASS"
            and r["previous_modular"] == "UNKNOWN"
            and r["previous_modular_reason"] == "residual_vc_requires_proof"
        ]
        self.assertEqual(len(cohort), 28)
        data = meta["comparison"]["previous_residual_vcs"]
        self.assertEqual(data["count"], len(cohort))
        self.assertEqual(data["outcomes"], Counter(r["modular"] for r in cohort))
        for key, field in (("open", "modular_open_vcs"), ("previous_open", "previous_modular_open_vcs")):
            total = sum(
                int(part.split("=")[1]) for r in cohort for part in r[field].split()
            )
            self.assertEqual(data[key], total)
        for status, ids in data["ids"].items():
            self.assertEqual(ids, [int(r["id"]) for r in cohort if r["modular"] == status])
        negatives = meta["comparison"]["modular_new_refutations"]
        self.assertEqual(set(negatives), {
            row["id"] for row in rows
            if row["previous_modular"] != "FAIL" and row["modular"] == "FAIL"
        })
        models = meta["comparison"]["modular_replayed_models"]
        self.assertTrue(models)
        self.assertLessEqual(set(models), {r["id"] for r in rows if r["modular"] == "FAIL"})
        for proof in (models | negatives).values():
            self.assertEqual(len(proof["original_goal_sha256"]), 64)
            self.assertTrue(proof["roots"])
            model = proof["counterexample"]
            self.assertTrue(model["bindings"])
            if proof["certificate"] == "KERNEL_CHECKED":
                self.assertEqual(len(proof["proof_program_sha256"]), 64)
                continue
            self.assertEqual(proof["certificate"], "NOT_CHECKED")
            self.assertEqual(model["goal_sha256"], proof["original_goal_sha256"])
            self.assertEqual(model["solver_result"], "sat")
            self.assertEqual(model["concrete_replay_result"], "sat")
            self.assertEqual(len(model["heaps"]), model["all_original_disjuncts"])
            self.assertTrue(model["heaps"])
            for field in ("smt2_sha256", "replay_smt2_sha256"):
                self.assertRegex(model[field], r"^[0-9a-f]{64}$")

    def test_fragment_does_not_change_the_full_denominator(self):
        meta = json.loads((suite.ACTIVE / "results.json").read_bytes())
        with (suite.ACTIVE / "results.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        for prefix, label in (("previous_", "previous"), ("", "final")):
            count = sum(
                all(row[prefix + mode + "_fragment"] == "finite_linear"
                    for mode in ("inline", "modular"))
                for row in rows
            )
            self.assertEqual(meta["comparison"]["core_both"][label], count)
        for mode in ("inline", "modular"):
            profile = meta[mode]["fragment"]
            labels = Counter(r[mode + "_fragment"] for r in rows)
            self.assertEqual(sum(labels.values()), 398)
            self.assertEqual(profile["admission"], labels)
            included = [r for r in rows if r[mode + "_fragment"] == "finite_linear"]
            self.assertEqual(Counter(r[mode] for r in included), profile["outcomes"])
            self.assertNotIn("UNKNOWN", profile["outcomes"])
            for r in included:
                if int(r[mode + "_replay_unknown"]):
                    self.assertIn(r[mode + "_support"], {"RESOURCE_LIMIT", "INCOMPLETE"})
            original = {r["id"] for r in rows if r["previous_" + mode + "_fragment"] == "finite_linear"}
            current = {r["id"] for r in included}
            self.assertEqual(profile["previous"], len(original))
            self.assertEqual(profile["gained"], len(current - original))
            self.assertEqual(profile["lost"], len(original - current))
            for outcome in ("sat", "unknown"):
                self.assertEqual(
                    sum(int(r[mode + "_replay_" + outcome]) for r in rows),
                    profile["replay"].get(outcome, 0),
                )
            for prefix in ("", "previous_"):
                seconds = sum(float(r[prefix + mode + "_auto_seconds"]) for r in rows)
                self.assertAlmostEqual(meta[mode]["timing"][prefix + "auto_seconds"], seconds, places=2)
            self.assertGreater(len(included), 0)
            self.assertEqual(
                sum(profile["replay"].values()),
                sum(int(r[mode + "_replayed_vcs"]) for r in included),
            )
            for row in rows:
                self.assertEqual(
                    int(row[mode + "_replayed_vcs"]) > 0,
                    row[mode + "_fragment"] == "finite_linear",
                )

    def test_formal_support_includes_all_native_spatial_obligations(self):
        summary = json.loads((suite.ACTIVE / "results.json").read_bytes())
        with (suite.ACTIVE / "results.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        for mode in ("inline", "modular"):
            section = summary[mode]["support"]
            original = [r for r in rows if r["previous_" + mode + "_fragment"] == "unmapped_interface"]
            cohort = section["previous_unmapped"]
            self.assertEqual(cohort["count"], len(original))
            self.assertEqual(cohort["mapped"], len(original))
            self.assertEqual(cohort["support"], Counter(r[mode + "_support"] for r in original))
            self.assertEqual(section["final"], Counter(r[mode + "_support"] for r in rows))
            self.assertEqual(section["reasons"], Counter(r[mode + "_support_reason"] for r in rows))
            self.assertEqual(set(section["spatial_evidence"]), {
                r["id"] for r in rows if int(r[mode + "_spatial_roots"])
            })
            for name in ("spatial_roots", "spatial_wrappers", "spatial_queries", "path_queries"):
                self.assertEqual(section[name], sum(int(r[mode + "_" + name]) for r in rows))
            for row in rows:
                status = row[mode + "_support"]
                self.assertIn(status, {"SUPPORTED", "UNSUPPORTED", "INCOMPLETE", "RESOURCE_LIMIT"})
                self.assertTrue(row[mode + "_support_reason"])
                self.assertTrue(row[mode + "_support_stage"])
                if status == "SUPPORTED":
                    self.assertEqual(row[mode + "_fragment"], "finite_linear")
                    self.assertEqual(row[mode + "_replay_unknown"], "0")
                self.assertEqual(int(row[mode + "_replayed_vcs"]),
                                 int(row[mode + "_spatial_queries"]) + int(row[mode + "_path_queries"]))
                if row in original:
                    record = section["spatial_evidence"][row["id"]]
                    self.assertTrue(record["spatial"])
                    self.assertEqual(len(record["results"]), int(row[mode + "_spatial_queries"]))
                    self.assertEqual(len({s["root"] for s in record["spatial"]}),
                                     int(row[mode + "_spatial_roots"]))
                    for item in record["spatial"]:
                        if "pure" in item:
                            self.assertEqual(item["pure"], item["root"] + "_pure")
                            self.assertEqual(item["target"], item["root"] + "_aux")
                            self.assertGreaterEqual(item["pure_vc"], 0)
                        else:
                            self.assertEqual(item["target"], item["root"])

    def test_modular_gap_and_evidence_follow_the_same_rows(self):
        folder = suite.ACTIVE
        stats = json.loads((folder / "results.json").read_bytes())["comparison"]
        with (folder / "results.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        focus = [
            r for r in rows
            if r["previous_inline"] == "PASS" and r["previous_modular"] == "UNKNOWN"
        ]
        gap = stats["modular_gap"]
        self.assertEqual(len(focus), 57)
        self.assertEqual(gap["previous"], len(focus))
        self.assertEqual(gap["outcomes"], Counter(r["modular"] for r in focus))
        self.assertEqual(
            gap["now"],
            sum(r["inline"] == "PASS" and r["modular"] == "UNKNOWN" for r in rows),
        )
        self.assertEqual(
            gap["resolved"], [int(r["id"]) for r in focus if r["modular"] == "PASS"]
        )
        transitions = gap["transitions_by_reason"]
        self.assertEqual(set(transitions), {r["previous_modular_reason"] for r in focus})
        for reason, counts in transitions.items():
            self.assertEqual(
                counts,
                Counter(
                    r["modular_reason"] if r["modular"] == "UNKNOWN" else r["modular"]
                    for r in focus if r["previous_modular_reason"] == reason
                ),
            )
        evidence = stats["modular_new_pass_evidence"]
        gained = {
            r["id"]: r for r in rows
            if r["previous_modular"] != "PASS" and r["modular"] == "PASS"
        }
        self.assertEqual(set(evidence), set(gained))
        for key, result in gained.items():
            self.assertEqual(result["modular_completed"], "1")
            self.assertEqual(result["modular_open_vcs"], "")
            item = evidence[key]
            self.assertEqual(len(item["original_goal_sha256"]), 64)
            self.assertEqual(item["native_vcs"], int(result["modular_vcs"]))
            roots = []
            for proof in item["checked"]:
                self.assertEqual(proof["certificate"], "KERNEL_CHECKED")
                self.assertEqual(len(proof["proof_program_sha256"]), 64)
                self.assertTrue(proof["roots"])
                for name in proof["roots"]:
                    self.assertTrue(name.startswith(result["function"] + "_"))
                    if proof["kind"] == "partial_solve":
                        self.assertTrue(name.endswith("_pure"))
                    roots.append(name)
            self.assertEqual(len(set(roots)), len(roots))
            self.assertEqual(len(roots), int(result["modular_checked_roots"]))
        def total(terms):
            return sum(int(term.rsplit("=", 1)[1]) for term in terms.split())

        for row in rows:
            self.assertEqual(total(row["modular_open_vcs"]), total(row["modular_open_diagnostics"]))

    def test_return_replay_keeps_the_input_and_distinguishes_proof_from_model(self):
        folder = suite.ACTIVE
        summary = json.loads((folder / "results.json").read_bytes())
        self.assertEqual(
            summary["references_sha256"], summary["previous"]["references_sha256"]
        )
        with (folder / "results.csv").open(newline="") as f:
            focus = {
                row["id"]: row
                for row in csv.DictReader(f)
                if row["inline_return_evidence"]
            }
        comparison = summary["comparison"]
        self.assertEqual(len(focus), 35)
        self.assertEqual(set(focus), set(comparison["return_evidence"]))
        for mode in ("inline", "modular"):
            self.assertEqual(
                Counter(r[mode] for r in focus.values()),
                summary[mode]["previous_open_returns"],
            )
        for key, row in focus.items():
            proof = comparison["return_evidence"][key]
            self.assertEqual(row["inline_complete"], "1")
            self.assertEqual(row["inline_postcondition"], row["inline"])
            self.assertEqual(
                row["inline_original_goal_sha256"], proof["original_goal_sha256"]
            )
            self.assertTrue(proof["roots"])
            if row["inline"] == "PASS":
                self.assertEqual(proof["certificate"], "KERNEL_CHECKED")
                self.assertEqual(len(proof["proof_program_sha256"]), 64)
                self.assertEqual(
                    row["inline_return_evidence"], "original_decide_kernel_checked"
                )
            else:
                self.assertEqual(row["inline"], "FAIL")
                self.assertEqual(proof["certificate"], "NOT_CHECKED")
                model = proof["counterexample"]
                self.assertEqual(model["goal_sha256"], proof["original_goal_sha256"])
                self.assertEqual(
                    model["observed_bytes"], max(a["pre_bytes"] for a in model["arms"])
                )
                for arm in model["arms"]:
                    self.assertEqual(len(arm["heap"]), arm["pre_bytes"])
                    self.assertNotIn(arm["pre_bytes"], arm["required_post_bytes"])

    def test_external_implementation_is_part_of_the_input_identity(self):
        result = {
            "precondition_result": "SAT",
            "instance": {"entry_branch": 1, "initial_memory": []},
        }
        other = dict(result, externals={"dependency": "return 17;"})
        for digest in (suite.entry_digest, suite.trace_digest):
            self.assertNotEqual(digest(result), digest(other))


class BindingTests(unittest.TestCase):
    def test_dependency_keeps_contract_and_cannot_overwrite_code(self):
        source = """int dep(int z) /*@ Require emp Ensure emp */;
        int target(int a) /*@ Require emp Ensure emp */ { return dep(a); }"""
        text = core._bind_externals(source, "target", {"dep": "return z;"})
        self.assertIn("/*@ Require emp Ensure emp */\n{\nreturn z;\n}", text)
        self.assertEqual(text.split("int target")[1], source.split("int target")[1])
        for key, body in [
            ("target", "return a;"),
            ("missing", "return x;"),
            ("dep", "} int f() {"),
            ("dep", "/*@ Require emp */"),
            ("dep", "#define A 0"),
        ]:
            with self.assertRaises(core.JobError):
                core._bind_externals(source, "target", {key: body})
        with self.assertRaises(core.JobError):
            core._bind_externals(text, "target", {"dep": "return z + 1;"})

    def test_compound_type_is_a_single_constructor_argument(self):
        source = """int keep(int n)
        /*@ With {A} (v : A) (k : list Z -> program unit A)
        Require emp Ensure emp */ { return n; }"""
        result = core.specialize_source(
            source, "keep", {}, type_bindings={"A": "list Z"}
        )
        self.assertIn("(v : list Z)", result)
        self.assertIn("program unit (list Z)", result)

    def test_call_types_only_rewrite_the_target_annotation_rhs(self):
        source = """
        int other() { return f() /*@ where {T = T} */; }
        int entry() { char *s = "/*@ where {T = T} */";
            return f() /*@ where {T = T} h = h */; }"""
        out = core._instantiate_call_types(source, "entry", {"T": "list Z"})
        self.assertEqual(out.count("{T = (list Z)}"), 1)
        self.assertEqual(out.count("{T = T}"), 2)
        self.assertIn("h = h", out)

    def test_typed_term_retains_require_and_rejects_commands(self):
        src = """int apply(int x)
        /*@ With (k : Z -> Z) Require k(x) == 9 && emp Ensure __return == k(x) && emp */
        {return x;}"""
        term = {"type": "Z -> Z", "rocq": "(fun n : Z => n)"}
        result, entry = core.specialize_entry_source(src, "apply", {"k": term})
        self.assertIn("Printing Coq Name", result)
        body = core._find_function_spec(result, "apply", entry).body
        self.assertIn("k(x) == 9 && emp", body)
        self.assertIn("__return == k(x) && emp", body)
        for bad in ("x. Admitted.", "ltac:(exact I)", "x */", "(x", "(* hidden *)"):
            with self.assertRaises(core.JobError):
                core.specialize_entry_source(src, "apply", {"k": dict(term, rocq=bad)})

    def test_global_lvalue_keeps_numeric_observation_pinned(self):
        cell = {"lvalue": "origin.x", "address": 128, "type": "int", "value": 3}
        plan = Memory.from_binding(32, [cell])
        self.assertEqual(plan.snapshot(), [cell])
        self.assertIn("&origin.x", plan.assertion())
        self.assertFalse(plan.matches([dict(cell, address=132)]))
        with self.assertRaises(core.JobError):
            Memory.from_binding(32, [dict(cell, lvalue="p->x")])
        with self.assertRaises(core.JobError):
            Memory.from_binding(32, [cell, dict(cell, address=132)])
