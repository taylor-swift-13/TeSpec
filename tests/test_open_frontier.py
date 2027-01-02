"""The frontier follows the selected pair and counts submitted queries separately."""
import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.benchmark import open_frontier as frontier


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return frontier.sha(path)


class OpenFrontier(unittest.TestCase):
    def test_profile_counts_calls_once_and_keeps_interacting_obstacles(self):
        row = dict(suite="s", task="t", input="x", joint_complete="1")
        for arm in frontier.pair.ARMS:
            row.update({arm: "UNKNOWN", **{arm + "_" + k: "" for k in frontier.DETAIL}})
            row.update({arm + "_pending_vcs": "3", arm + "_queries": "1", arm + "_reason": "proof"})
        other = dict(row, input="y", modular="PASS")
        both, = frontier.profile([row, other])
        self.assertEqual((both["calls"], both["single_open_arm"]), (2, 1))
        self.assertEqual((both["submitted"], both["not_submitted"]), (3, 6))
        at_entry, = frontier.profile([dict(row, inline_outside="X")])
        self.assertEqual(at_entry["observed"], ["assumptions_outside_policy", "proof"])
        for bad in ([row, row], [dict(row, modular_queries=8)], [dict(other, inline="PASS")]):
            with self.assertRaises(ValueError):
                frontier.profile(bad)

    def test_parent_unknown_and_nested_context(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "query.json"
            ctx = dict(signatures={"opaque": "Z -> Z"})
            proof = dict(reason="batch_open_root", slack_attempt={"abstract_context": ctx})
            vc = dict(status="UNKNOWN", kind="return", proof_roots=["a", "b"])
            receipt = dict(vc_index=1, reason="unconfirmed", status="INVALID", certificate="NOT_CHECKED")
            sha = save(path, dict(receipt, input=frontier.pre.path_record({}, vc),
                                  original_decision={"proof": proof}))
            receipt.update(sha256=sha, artifact=str(path))
            case = dict(status="UNKNOWN", target_layout={}, auto_route={"results": [receipt]},
                        vc={"files": {"goal": str(path)}}, vc_results=[
                            dict(status="UNKNOWN", proof_roots=[]),
                            dict(vc, original_status="UNKNOWN", auto_decision=receipt),
                            dict(status="UNKNOWN", proof_roots=["c"]),
                            dict(status="VALID", proof_roots=["d"])])
            with patch.object(frontier, "prepare", return_value=(None, ctx)):
                d = frontier.pending(case, {}, {}, ())
            self.assertEqual((d["pending_vcs"], d["pending_roots"], d["queries"], d["query_roots"]),
                             (3, 3, 1, 2))
            self.assertEqual(json.loads(d["signatures"]), ctx["signatures"])
            self.assertEqual(json.loads(d["vc_attempts"]),
                             {"1": dict(query="unconfirmed", proof="batch_open_root")})
            self.assertEqual(json.loads(d["vc_roots"]), {"0": [], "1": ["a", "b"], "2": ["c"]})
            with patch.object(frontier, "prepare", return_value=(None, {})), self.assertRaises(ValueError):
                frontier.pending(case, {}, {}, ())
            path.write_text("{}")
            with self.assertRaisesRegex(ValueError, "decision artifact"):
                frontier.pending(case, {}, {}, ())

    def test_policy_and_conditional_evidence_are_distinct(self):
        from tests.test_resource_law_study import sample

        subject = sample()["records"][0]
        attempt = subject["attempt"].copy()
        law = attempt.pop("resource_law")
        case = {"entry_match": {"attempts": [attempt]}}
        with patch.object(frontier.pre, "origin", return_value=subject["target"]), \
                patch.object(frontier.laws, "subject", return_value=(subject, None)):
            plain = frontier.pending(case, {}, {}, ())
            self.assertEqual((plain["outside"], plain["resource_law"]), ("Pool", ""))
            attempt["resource_law"] = law
            d = frontier.pending(case, {}, {}, ())
            self.assertEqual(json.loads(d["resource_law"])["conclusion"], "incompatible_under_imported_law")
            self.assertEqual(d["outside"], "Pool")
            law["audit_sha256"] = "changed"
            with self.assertRaises(ValueError):
                frontier.pending(case, {}, {}, ())

    def test_callback_retry_and_companion_arm(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "final"
            group = "qcp/job"
            base, retry = root / "callbacks" / group, root / "retries" / group / "retry-1"
            save(source / "manifest.json", [dict(task=group, inputs=[{"id": "a"}], fallback={})])
            save(source / "run.json", dict(binary_sha256="exe"))
            main = base / "inputs/a/main.c"
            entry = dict(args={}, memory=[])
            job = dict(source=str(main), binds=[dict(entry, id="a")])
            saved = save(main, {})
            row = dict(suite="qcp", task="job", input="a", driver="callback_main", selected="True",
                       source_sha256=saved, main_sha256=saved, entry_sha256=save(main.with_name("entry.json"), entry),
                       first_paired="UNKNOWN", joint_paired="UNKNOWN", joint_reason="modular_open",
                       joint_complete="0", joint_inline="PASS", joint_inline_reason="ok",
                       joint_modular="UNKNOWN", joint_modular_reason="open")
            panel = root / "panel.csv"
            with panel.open("w") as f:
                w = csv.DictWriter(f, row)
                w.writeheader()
                w.writerow(row)
            for folder in (base, retry):
                prov = dict(binary_sha256="exe", job_sha256=save(folder / "job.json", job))
                call = dict(id="a", status="UNKNOWN", reason="modular_open", same_entry=True, replay="CAPTURE")
                branches = {}
                for arm in frontier.pair.ARMS:
                    status = row["joint_" + arm] if folder == retry else "UNKNOWN"
                    case = dict(id="a", status=status, execution_strategy=arm, reason=row["joint_" + arm + "_reason"])
                    call[arm] = dict(case, auto_status=status)
                    path = folder / arm / "report.json"
                    save(path, dict(results=[case], provenance=prov, job=str(folder / "job.json")))
                    branches[arm] = {"report": str(path), "itp": {}}
                save(folder / "report.json", dict(results=[call], provenance=prov, branches=branches))
            got, = frontier.extract(source, panel)
            self.assertEqual((got["inline"], got["modular_reason"]), ("PASS", "open"))
            self.assertNotIn(str(root), json.dumps(got))
            branch = retry / "inline/report.json"
            old = frontier.read(branch)
            save(branch, dict(old, results=[dict(old["results"][0], execution_strategy="modular")]))
            with self.assertRaisesRegex(ValueError, "arm provenance"):
                frontier.extract(source, panel)
            save(branch, old)
            save(main.with_name("entry.json"), {})
            with self.assertRaisesRegex(ValueError, "different C invocation"):
                frontier.extract(source, panel)
