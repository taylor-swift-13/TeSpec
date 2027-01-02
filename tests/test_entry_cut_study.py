"""Offline checks for fixed-entry permission failures and their proof receipts."""

import json
import tempfile
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import entry_cut_study as study


def sample():
    entry = dict.fromkeys(study.CAPTURE, "a" * 64)
    entry["function"] = "client"
    items = [
        dict(kind="entailment", roots=["client_entail_wit_2"],
             method="kernel", program_sha256="b" * 64),
        dict(kind="return", roots=["client_return_wit_1"], method="native"),
        dict(kind="entailment", roots=["client_entail_wit_1"], method="open"),
    ]
    common = dict(entry, physical_sha256="c" * 64, physical_vcs=1, status="UNKNOWN",
                  interruption_sha256="d" * 64, entry_goal_sha256="e" * 64,
                  entry_proof_sha256="f" * 64, cut_sha256="0" * 64)
    accepted = dict(common, key=["fe", "sample", "a", "modular"], action="accepted",
                    goal_sha256="1" * 64, context_sha256="2" * 64, vcs=items,
                    inventory_sha256=study.digest(items))
    discarded = dict(common, key=["fe", "sample", "b", "modular"], action="discarded",
                     discarded_vcs=3)
    return dict(schema=study.SCHEMA, previous="3" * 64, current="4" * 64,
                binary_sha256="5" * 64, rows=[accepted, discarded]), entry


class EntryCutAudit(unittest.TestCase):
    def setUp(self):
        self.data, entry = sample()
        expected = {tuple(r["key"]): entry for r in self.data["rows"]}
        self.enterContext(patch.object(study, "baseline",
                                      return_value=(self.data["binary_sha256"], expected)))

    def test_a_proved_cut_does_not_decide_the_continuation(self):
        summary = study.summarize(self.data)
        self.assertEqual(summary["results"], dict(accepted=1, discarded=1, cut_kernel=1, UNKNOWN=2))
        self.assertEqual(summary["other_vcs"], dict(native=1, open=1))
        accepted = self.data["rows"][0]
        accepted["vcs"][-1]["method"] = "solver"
        accepted["inventory_sha256"] = study.digest(accepted["vcs"])
        accepted["status"] = "PASS"
        self.assertEqual(study.summarize(self.data)["results"]["PASS"], 1)

    def test_no_silent_exclusions_or_machine_paths(self):
        for change in (
            lambda d: d["rows"].pop(),
            lambda d: d["rows"].append(d["rows"][0]),
            lambda d: d["rows"][0].update(main_sha256="0" * 64),
            lambda d: d.update(current=d["previous"]),
            lambda d: d.update(log="/tmp/local.json"),
            lambda d: d["rows"][1].update(status="PASS"),
            lambda d: d["rows"][0].update(status="PASS"),
            lambda d: d["rows"][0]["vcs"].pop(),
        ):
            data = deepcopy(self.data)
            change(data)
            with self.subTest(change=change), self.assertRaises(ValueError):
                study.summarize(data)

    def test_root_ownership_is_checked_even_after_rehashing(self):
        for change in (
            lambda vcs: vcs[0].pop("program_sha256"),
            lambda vcs: vcs[0].update(roots=["other_entail_wit_1"]),
            lambda vcs: vcs[0].update(roots=vcs[-1]["roots"]),
            lambda vcs: vcs[0].update(kind="return"),
            lambda vcs: vcs[1].update(roots=[]),
        ):
            data = deepcopy(self.data)
            row = data["rows"][0]
            change(row["vcs"])
            row["inventory_sha256"] = study.digest(row["vcs"])
            with self.subTest(change=change), self.assertRaises(ValueError):
                study.summarize(data)

    def test_inventory_includes_new_cuts_and_discarded_trials(self):
        stop = dict(status="UNKNOWN", reason=study.BLOCK, execution_strategy="modular",
                    execution_completed=False, precondition_result="SAT",
                    instance={"entry_confirmed": True}, memory_search={"fixed": True})
        cases = [stop, dict(stop, memory_search={}), dict(stop, instance={}),
                 dict(entry_cut={}), dict(entry_match=dict(attempts=[{"cut_attempt": {}}]))]
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(study.paired_admissions, "audit", return_value={}),
            patch.object(study.vc, "cases", return_value=[(i, {}, c) for i, c in enumerate(cases)]),
        ):
            self.assertEqual(study.cohort(Path(folder))[1], {0, 3, 4})


class RawCutReceipts(unittest.TestCase):
    def test_only_staged_include_prefixes_can_move(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))

        def example(name, header="view.h", extra=""):
            directory = base / name
            file = directory / "input.c"
            directory.mkdir()
            tree = directory / "layout/frontend"
            file.write_text(f'#include "{tree}/{header}"\nint client(void) {{ return 1; }}\n' + extra)
            case = dict(generated_source=str(file), generated_source_sha256=study.sha(file),
                        command=[f"--input-file={file}", "--coq-output-dir", "vc", f"-I{tree}"])
            return study.staged({"job": str(directory / "arm/job.json")}, case,
                                {"original_source": str(file)})

        original = example("first")
        self.assertEqual(original, example("second"))
        self.assertNotEqual(original, example("other", "changed.h"))
        self.assertNotEqual(example("one", extra=f'char *s="{base}/one/layout/file";'),
                            example("two", extra=f'char *s="{base}/two/layout/file";'))

    def test_changed_program_is_rejected_even_with_a_fresh_artifact_digest(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        raw, manifest, artifact = [directory / k for k in ("stdout", "manifest", "decision")]
        root = "client_entail_wit_1"
        src = dict(kind="entailment", status="UNKNOWN", proof_roots=[root])
        raw.write_text(json.dumps(dict(spec_test=dict(vc_results=[src]))))
        manifest.write_text("{}")
        receipt = dict(vc_index=0, certificate="KERNEL_CHECKED", status="VALID", artifact=str(artifact))
        owners = {"proof_of_" + root: 0}
        route = dict(results=[receipt], parent_coverage=True, executor_sha256=study.sha(raw),
                     original_goal_sha256="f" * 64, proof_root_vc_indices=owners)
        dst = dict(src, status="VALID", auto_decision=receipt, original_status="UNKNOWN")
        case = dict(stdout=str(raw), vc_results=[dst], vc=dict(manifest=str(manifest)), auto_route=route)
        record = dict(receipt, input={"vc": src}, goal_sha256=route["original_goal_sha256"],
                      manifest_sha256=study.sha(manifest), proof_roots=[root], assumptions=[],
                      proof_program="program", proof_program_sha256=sha256(b"program").hexdigest())
        with (
            patch.object(study, "_decision_binding", return_value=({}, owners)),
            patch.object(study.vc, "context", return_value=("f" * 64, "a" * 64)),
        ):
            artifact.write_text(json.dumps(record))
            receipt["sha256"] = study.sha(artifact)
            self.assertEqual(study.decisions(case, {})["vcs"][0]["method"], "kernel")
            artifact.write_text(json.dumps(dict(record, proof_program="changed")))
            receipt["sha256"] = study.sha(artifact)
            with self.assertRaises(ValueError):
                study.decisions(case, {})
