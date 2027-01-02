"""Portable deltas keep the original CN anchor and authenticate the prior run."""
import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import credit_study as credit, next_study as study, paired_repeat as pair
from tools.benchmark.effect_study import read, sha


def unchanged(prior):
    """Synthetic repeat of every prior observation, with a fresh timing record."""
    open_rows = [deepcopy(r) for r in prior["previous_open"] if r["result"] == "UNKNOWN"]
    for row in open_rows:
        row["before_local"] = row["after_local"]
    for row in prior["current_only"]:
        open_rows.append(dict(row, result="UNKNOWN", after_identity=row["before_identity"],
                              after_local=row["before_local"], certificate="NOT_CHECKED", proof_sha256=""))
    prior = {k: v for k, v in prior.items()
             if k not in ("first_layouts", "releases", "versions", "c_main_transition")}
    return dict(prior, schema=study.SCHEMA, baseline_sha256=sha(study.BASELINE),
                run=dict(prior["run"], manifest_sha256="d" * 64),
                changes=[], previous_open=open_rows, current_only=[])


def version_pair():
    checkpoint = read(study.SNAPSHOT)["releases"][1]
    modules = {"spectest/__init__.py": "1" * 64, "spectest/proof.py": "2" * 64}
    old = dict(checkpoint, build_sha256="3" * 64, controls_sha256="4" * 64, frontend_sha256=modules)
    del old["proposals_sha256"]
    updated = {**modules, "spectest/proof.py": "5" * 64, "spectest/search.py": "6" * 64}
    return [old, dict(old, binary_sha256="7" * 64, sac_revision="8" * 40, build_sha256="9" * 64,
                      frontend_sha256=updated)]


class ReleaseTests(unittest.TestCase):
    def test_frozen_binary_stamp_and_clean_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary, stamp = root / "executor", root / "executor.build.json"
            binary.write_bytes(b"native")
            build = {
                "schema": "tespec-executor-build/v1", "build_type": "Release", "sac_branch": "tespec",
                "sac_revision": "1" * 40, "smt_revision": "2" * 40, "binary_sha256": sha(binary),
                "source_dirty": False, "smt_source_dirty": False,
            }

            def freeze(**overrides):
                stamp.write_text(json.dumps(dict(build, **overrides)))
                (root / "frozen.sha256").write_text(
                    f"{sha(binary)}  {binary}\n{sha(stamp)}  {stamp}\n"
                    f"{'3' * 64}  spectest/__init__.py\n{'4' * 64}  tools/benchmark/main_study.py\n")

            freeze()
            record = study.release(root / "final")
            self.assertNotIn(str(root), json.dumps(record))
            self.assertEqual(record["build_sha256"], sha(stamp))
            with self.assertRaisesRegex(ValueError, "changed continuation frontend"):
                study.release(root / "final", live=True)
            freeze(architecture_bits=64)
            self.assertNotEqual(record["controls_sha256"], study.release(root / "final")["controls_sha256"])
            freeze()
            for p in (binary, stamp):
                data = p.read_bytes()
                p.write_bytes(data + b" ")
                with self.assertRaisesRegex(ValueError, "executor build"):
                    study.release(root / "final")
                p.write_bytes(data)
            for change in ({"source_dirty": True}, {"smt_source_dirty": True}, {"build_type": "Debug"},
                           {"binary_sha256": "0" * 64}, {"sac_branch": "other"}):
                freeze(**change)
                with self.assertRaisesRegex(ValueError, "executor build"):
                    study.release(root / "final")

    def test_only_executor_and_frontend_content_or_additions_may_vary(self):
        old, new = version_pair()
        binaries = study.check_versions([old, new], {})
        self.assertEqual(binaries, (old["binary_sha256"], new["binary_sha256"]))
        self.assertEqual(study.check_versions([new, new], {"versions": [old, new]}), (binaries[1],) * 2)
        for change in ({"sac_revision": old["sac_revision"]}, {"build_sha256": old["build_sha256"]},
                       {"smt_revision": "f" * 40}, {"controls_sha256": "a" * 64},
                       {"frontend_sha256": {"spectest/__init__.py": "1" * 64}},
                       {"frontend_sha256": {**new["frontend_sha256"], "spectest/../tool.py": "1" * 64}}):
            with self.assertRaises(ValueError):
                study.check_versions([old, dict(new, **change)], {})
        with self.assertRaisesRegex(ValueError, "checkpoint release"):
            study.check_versions([dict(old, sac_revision="f" * 40), new], {})
        with self.assertRaisesRegex(ValueError, "previous release"):
            study.check_versions([old, new], {"versions": [old, new]})


class NextStudyTests(unittest.TestCase):
    def test_missing_candidate_layout_needs_an_independent_parser_receipt(self):
        from spectest import core

        with tempfile.TemporaryDirectory() as tmp, patch.object(study.subprocess, "run") as run:
            root = Path(tmp).resolve()
            work = root / "suite/task"
            arm = work / "inline"
            arm.mkdir(parents=True)
            src, binary = root / "test.c", root / "executor"
            src.write_text("void f(void) /*@ With g Require emp Ensure emp */ {}")
            binary.write_bytes(b"test executable")
            bind = {"id": "call", "memory": [], "args": {}}
            paired = {"source": str(src), "function": "f", "binds": [bind],
                      "qcp": {"binary": str(binary), "qcip_root": str(root), "execution": "both"}}
            (work / "job.json").write_text(json.dumps(paired))
            job = dict(paired, qcp=dict(paired["qcp"], execution="inline", assertion_vc=False,
                                        call_vc=True, invariant_vc=True))
            path = arm / "job.json"
            path.write_text(json.dumps(job))
            meta = core._report_provenance(src, path, binary, root, core.source_with_local_includes(src))
            branch = {"results": [{"id": "call", "status": "UNKNOWN", "reason": "no_concrete_candidate"}],
                      "layout": {"status": "not_required"}, "provenance": meta}
            (arm / "report.json").write_text(json.dumps(branch))
            refs = {"inline": {"report": str(arm / "report.json")}}
            (work / "report.json").write_text(json.dumps({"branches": refs}))
            row = {"suite": "suite", "task": "task", "input": "call", "entry": "C",
                   "function": "f", "spec": None, "bind_sha256": study.digest(bind),
                   "source_sha256": sha(src), "runtime_sha256": meta["runtime_source_sha256"],
                   "inline_layout_sha256": "", "modular_layout_sha256": "",
                   "repeat": {"inline": "UNKNOWN", "inline_reason": "no_concrete_candidate"}}
            fixed = {"binary_sha256": sha(binary)}
            panel = {"inputs": [row], "fixed": fixed}
            layout = {"schema": "sac-target-layout/v1", "architecture_bits": 32}
            target = study.digest(layout)
            key = pair.key(row)
            left = (fixed, {}, {key: (dict(row), row["repeat"])}, {})
            right = (fixed, {}, {key: (dict(row, inline_layout_sha256=target), {})},
                     {(key, "inline"): (target, "bound")})
            run.return_value.stdout = json.dumps(dict(study.PREFLIGHT, target_layout=layout))
            receipts = study.witnessed_layouts(panel, deepcopy(left), right, previous=root)
            self.assertIn("--spec-test-preflight", run.call_args.args[0])
            self.assertNotIn("before_target_layout_sha256", receipts[0])
            self.assertEqual(study.extend_layouts(panel, receipts)["inputs"][0]["inline_layout_sha256"], target)
            self.assertEqual(row["inline_layout_sha256"], "")
            altered = deepcopy(receipts)
            del altered[0]["before_preflight"]
            altered[0]["before_target_layout_sha256"] = target
            with self.assertRaisesRegex(ValueError, "missing prior preflight"):
                study.extend_layouts(panel, altered)
            for change in ({"execution": "RUN"}, {"target_layout": {"architecture_bits": 64}},
                           {"provenance": dict(meta, binary_sha256="0" * 64)}):
                altered = deepcopy(receipts)
                altered[0]["before_preflight"].update(change)
                with self.assertRaises(ValueError):
                    study.extend_layouts(panel, altered)
            old = deepcopy(left)
            old[3][key, "inline"] = ("0" * 64, "not_required")
            with self.assertRaisesRegex(ValueError, "unconfirmed first layout"):
                study.witnessed_layouts(panel, old, right, previous=root)
            run.assert_called_once()
            layout["other_abi"] = True
            run.return_value.stdout = json.dumps(dict(study.PREFLIGHT, target_layout=layout))
            with self.assertRaisesRegex(ValueError, "changed preflight layout"):
                study.witnessed_layouts(panel, left, right, previous=root)
            src.write_text("changed source")
            with self.assertRaisesRegex(ValueError, "changed layout inputs"):
                study.witnessed_layouts(panel, left, right, previous=root)
            job["qcp"]["architecture_bits"] = 64
            path.write_text(json.dumps(job))
            with self.assertRaisesRegex(ValueError, "changed branch job"):
                study.witnessed_layouts(panel, left, right, previous=root)

    def test_first_replay_layout_requires_both_original_native_vcs(self):
        digest = "8" * 64
        r = dict(suite="set", task="task", input="call", inline_layout_sha256="",
                 modular_layout_sha256="", repeat=dict(inline="PASS", modular="UNKNOWN"))
        panel = dict(inputs=[r])
        key, arm = pair.key(r), "modular"
        prior = (None, None, {key: (dict(r), r["repeat"])}, {(key, arm): (digest, "not_required")})
        current = (None, None, {key: (dict(r, modular_layout_sha256=digest), {})},
                   {(key, arm): (digest, "bound")})
        records = study.witnessed_layouts(panel, deepcopy(prior), current)
        result = study.extend_layouts(panel, records)
        self.assertEqual(result["inputs"][0]["modular_layout_sha256"], digest)
        self.assertEqual(r["modular_layout_sha256"], "")
        for pos in (0, 1):
            for bad in (None, ("7" * 64, "bound"), (digest, "missing")):
                args = deepcopy((prior, current))
                args[pos][3][key, arm] = bad
                with self.assertRaisesRegex(ValueError, "unconfirmed first layout"):
                    study.witnessed_layouts(panel, *args)
        for invalid in ([*records, *records], [dict(records[0], arm="inline")],
                        [dict(records[0], after_target_layout_sha256="9" * 64)]):
            with self.assertRaisesRegex(ValueError, "changed layout"):
                study.extend_layouts(panel, invalid)

    @classmethod
    def setUpClass(cls):
        cls.panel, cls.prior, cls.older = study.published()
        cls.current = unchanged(cls.prior)

    def test_previous_table_unchanged_and_cn_join_anchored(self):
        ref = read(credit.REFERENCE)
        self.assertEqual(credit.summarize(self.prior), self.prior["summary"])
        self.assertEqual([r["primary"] for r in self.panel["inputs"]],
                         [r["primary"] for r in ref["inputs"]])
        result = study.summarize(self.current)
        old = self.prior["summary"]["versus_previous"]
        for group in ("all", "external", "fe", "qcp"):
            compare = result["versus_previous"][group]
            self.assertEqual(compare["primary"], old[group]["repeat"])
            self.assertEqual(compare["repeat"], compare["primary"])
        self.assertEqual(result["matching_c"]["repeat"], self.prior["summary"]["matching_c"]["repeat"])
        self.assertEqual(result["current_submission"], self.prior["summary"]["current_submission"])

    def test_frozen_previous_abi_binary_and_verdict(self):
        first = self.panel["inputs"][0]
        ref = dict(self.panel, inputs=[first])
        row = dict(first, primary=first["repeat"])
        now = dict(ref, primary=ref["repeat"], inputs=[row])
        self.assertEqual(credit.changed_observations(ref, now, "repeat"), [])
        for k in ("inline_layout_sha256", "entry_sha256", "main_sha256", "source_sha256", "primary"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                credit.changed_observations(ref, dict(now, inputs=[dict(row, **{k: "changed"})]), "repeat")
        with self.assertRaises(ValueError):
            credit.changed_observations(ref, dict(now, fixed=dict(ref["fixed"], binary_sha256="x")), "repeat")

    def test_updated_executor_baseline_and_original_cn_anchor(self):
        from tools.benchmark import continuation_study

        key = sha(study.SNAPSHOT)
        panel, prior, _ = study.published(key)
        data = dict(unchanged(prior), baseline_sha256=key)
        data["summary"] = study.summarize(data)
        self.assertEqual(data["summary"]["versus_previous"]["all"]["primary"],
                         prior["summary"]["versus_previous"]["all"]["repeat"])
        with patch.object(continuation_study, "read", return_value=data):
            resumed = continuation_study.baseline(Path("repeat.json"))
        self.assertEqual(resumed["fixed"], panel["fixed"])
        self.assertEqual(resumed["inputs"], panel["inputs"])
        self.assertNotEqual(resumed["fixed"]["binary_sha256"], self.panel["fixed"]["binary_sha256"])
        for bad in (None, "0" * 64, sha(study.BASELINE)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                study.summarize(dict(data, baseline_sha256=bad))

    def test_reject_duplicate_extra_or_unmodified_observations(self):
        row = self.panel["inputs"][0]
        item = dict(zip(pair.panel.KEY, pair.key(row)), result=row["repeat"])
        for invalid in ([item], [item, item], [dict(item, input="absent")]):
            with self.assertRaises(ValueError):
                credit.apply_changes([row], invalid)

    def test_vc_predecessor_includes_reopened_obligations(self):
        data = deepcopy(self.current)
        study.check_inventory(self.prior, data)
        data["previous_open"].pop()
        with self.assertRaisesRegex(ValueError, "missing or extra"):
            study.check_inventory(self.prior, data)
        for k in ("before_identity", "roots", "kind", "original_goal_sha256", "before_local"):
            changed = deepcopy(self.current)
            changed["previous_open"][0][k] = "different"
            with self.subTest(k=k), self.assertRaisesRegex(ValueError, "different historical"):
                study.check_inventory(self.prior, changed)

    def test_changed_goal_in_both_directions_requires_reciprocal_identity(self):
        data = deepcopy(self.current)
        f = data["previous_open"][0]
        f.update(after_identity="f" * 64, result="CHANGED")
        back = dict(f, before_identity=f["after_identity"], after_identity=f["before_identity"])
        data["current_only"] = [back]
        study.check_inventory(self.prior, data)
        back["after_identity"] = "another"
        with self.assertRaisesRegex(ValueError, "reverse"):
            study.check_inventory(self.prior, data)

    def test_global_counts_cannot_hide_a_reassigned_query(self):
        data = deepcopy(self.current)
        pending = next(r for r in data["pending"] if r["queries"])
        count = sum(pending["queries"].values())
        pending["queries"] = {"foreign": count}
        with self.assertRaisesRegex(ValueError, "per-arm"):
            study.check_inventory(self.prior, data)

    def test_same_raw_directory_is_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(credit, "extract") as extract:
            with self.assertRaisesRegex(ValueError, "independent archives"):
                study.build(Path(folder), Path(folder))
            extract.assert_not_called()

    def test_reject_any_historical_archive_or_host_path(self):
        for h in (self.older, self.panel["primary"]["manifest_sha256"], self.panel["repeat"]["manifest_sha256"]):
            same = dict(self.current, run=dict(self.current["run"], manifest_sha256=h))
            with self.assertRaisesRegex(ValueError, "archive reused"):
                study.summarize(same)
        with self.assertRaisesRegex(ValueError, "nonportable"):
            study.summarize(dict(self.current, extra=str(Path.cwd())))

    def test_public_audit_and_raw_verify_recompute_the_same_table(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            report = Path(tmp) / "test.json"
            table = Path(tmp) / "test.csv"
            args = ["next_study", str(report), "--table", str(table)]
            paths = ["--previous", "before", "--current", "after"]
            data = deepcopy(self.current)
            with patch.object(study, "build", return_value=data), patch("sys.argv", args + paths):
                study.main()
            with patch.object(study, "build", return_value=data), patch("sys.argv", args + paths + ["--verify"]):
                study.main()
            with patch("sys.argv", args + ["--audit"]):
                study.main()
                with table.open(newline="") as f:
                    rows = list(csv.DictReader(f))
                self.assertEqual(len(rows), len(self.panel["inputs"]))
                self.assertTrue(all(r["previous"] == r["paired"] for r in rows))
                table.write_text("changed\n")
                with self.assertRaisesRegex(ValueError, "changed call table"):
                    study.main()


class FixedRepeatChainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parent = study.DELTAS[-1]
        cls.key = sha(cls.parent)
        cls.panel, cls.prior, cls.older = study.published(cls.key)
        old = cls.prior["versions"][1]
        cls.data = dict(unchanged(cls.prior), baseline_sha256=cls.key, versions=[old, deepcopy(old)])
        cls.data["summary"] = study.summarize(cls.data)

    def test_fixed_parent_preserves_cn_anchor_and_executor(self):
        from tools.benchmark import continuation_study

        self.assertEqual(self.prior, read(self.parent))
        self.assertEqual(self.older, read(study.DELTAS[-2])["run"]["manifest_sha256"])
        self.assertEqual(self.panel, continuation_study.baseline(self.parent))
        self.assertEqual(self.panel["fixed"]["binary_sha256"],
                         self.prior["versions"][1]["binary_sha256"])
        self.assertEqual([r["primary"] for r in self.panel["inputs"]],
                         [r["primary"] for r in read(credit.REFERENCE)["inputs"]])
        self.assertEqual(self.data["summary"]["matching_c"]["primary"],
                         self.prior["summary"]["matching_c"]["repeat"])
        with self.assertRaisesRegex(ValueError, "unknown published baseline"):
            study.published(sha(credit.EVIDENCE / f"{self.parent.stem}-resumed.json"))

    def test_audit_successor_and_its_own_continuation(self):
        from tools.benchmark import continuation_study

        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            first = Path(tmp) / "successor.json"
            table = Path(tmp) / "successor-c-main.csv"
            first.write_text(json.dumps(self.data))
            panel = continuation_study.baseline(first)
            self.assertEqual(panel["fixed"]["binary_sha256"], self.data["versions"][1]["binary_sha256"])
            self.assertEqual(panel["release"], self.data["versions"][1])
            with patch("sys.argv", ["next_study", str(first), "--audit", "--table", str(table)]):
                study.main()
            with table.open(newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r["previous"] for r in rows],
                             [r["repeat"]["paired"] for r in self.panel["inputs"]])
            resumed = Path(tmp) / "successor-resumed.json"
            after = Path(tmp) / "successor-resumed-c-main.csv"
            retry = read(credit.EVIDENCE / f"{self.parent.stem}-resumed.json")
            resumed.write_text(json.dumps(dict(retry, first_sha256=sha(first))))
            with patch("sys.argv", ["continuation_study", str(resumed), "--adaptive", "--first", str(first),
                                    "--audit", "--table", str(after)]):
                continuation_study.main()
            self.assertEqual(after.read_bytes(),
                             (credit.EVIDENCE / f"{self.parent.stem}-resumed-c-main.csv").read_bytes())

    def test_raw_reference_selected_by_manifest_and_proof_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = (Path(tmp) / p / "final" for p in ("before", "after"))
            for folder in (old, new):
                folder.mkdir(parents=True)
                (folder.parent / "callbacks").mkdir()
                (folder.parent / "final.log").touch()

            def fingerprint(path):
                return self.prior["run"]["manifest_sha256"] if path == old / "manifest.json" else sha(path)

            receipts = self.prior["accounts"], self.prior["reuse"]
            extracted = {pair.key(r): (r, r["repeat"]) for r in self.panel["inputs"]}
            with (
                patch.object(study, "sha", side_effect=fingerprint),
                patch.object(study, "release", side_effect=self.data["versions"] * 2),
                patch.object(credit, "extract", return_value=({}, {}, extracted, {})),
                patch.object(credit, "delta") as delta,
                patch.object(pair, "compare", return_value={"primary": self.prior["run"]}) as compare,
                patch.object(credit, "accounts", return_value=receipts) as ledger,
            ):
                study.build(old, new)
                left, right = [r["binary_sha256"] for r in self.data["versions"]]
                self.assertEqual(compare.call_args.kwargs["executor_pair"], (left, right))
                self.assertEqual(ledger.call_args.args[-1], left)
                self.assertEqual(delta.call_args.args[2]["fixed"]["binary_sha256"], right)
                self.assertEqual(delta.call_args.args[-1], self.parent)
                ledger.return_value = ({}, {})
                with self.assertRaisesRegex(ValueError, "previous proof receipts"):
                    study.build(old, new)

    def test_missing_or_altered_versions(self):
        data = deepcopy(self.data)
        data["versions"][1]["frontend_sha256"]["spectest/proof.py"] = "0" * 64
        self.assertNotEqual(study.summarize(data), data["summary"])
        del data["versions"]
        with self.assertRaisesRegex(ValueError, "release inventory"):
            study.summarize(data)

    def test_no_cyclic_or_skipped_parent_and_no_stale_vcs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "successor.json"
            with patch.object(study, "DELTAS", (*study.DELTAS, path)):
                path.write_text(json.dumps(self.data))
                panel, prior, older = study.published(sha(path))
                self.assertEqual(prior, self.data)
                self.assertEqual(older, self.prior["run"]["manifest_sha256"])
                self.assertEqual(panel["inputs"], self.panel["inputs"])
                path.write_text(json.dumps(dict(self.data, baseline_sha256=self.prior["baseline_sha256"])))
                with self.assertRaisesRegex(ValueError, "broken or cyclic"):
                    study.published(sha(path))
                damaged = deepcopy(self.data)
                damaged["previous_open"][0]["before_identity"] = "0" * 64
                path.write_text(json.dumps(damaged))
                with self.assertRaisesRegex(ValueError, "different historical"):
                    study.published(sha(path))
            # Traversing a repeated reference must stop even when no digest matches.
            with patch.object(study, "DELTAS", (*study.DELTAS, self.parent)):
                with self.assertRaisesRegex(ValueError, "broken or cyclic"):
                    study.published("0" * 64)

    def test_reject_precheckpoint_reuse_and_changed_comparison(self):
        ref = read(credit.REFERENCE)
        old = [ref[k] for k in pair.RUNS]
        old.extend(read(p)["run"] for p in (study.BASELINE, credit.EVIDENCE / "schemes.json",
                                             study.SNAPSHOT, *study.DELTAS))
        for run in old:
            with self.subTest(run=run["manifest_sha256"]), self.assertRaisesRegex(ValueError, "archive reused"):
                study.summarize(dict(self.data, run=run))
        with self.assertRaisesRegex(ValueError, "published baseline"):
            study.summarize(dict(self.data, comparison_sha256="0" * 64))
