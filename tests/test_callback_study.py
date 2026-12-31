"""The callback replay uses only captured arguments and storage."""

import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.benchmark import callback_study as study
from tools.benchmark import main_study


class CallbackStudyTests(unittest.TestCase):
    def test_archive_matches_catalogue_and_retains_driver_body(self):
        catalogue = study.ROOT / "regression/qcp-401"
        with (catalogue / "cases.csv").open() as stream:
            cases = {int(r["id"]): r for r in csv.DictReader(stream)}
        files = study.read(catalogue / "manifest.json")["files"]
        archive = study.ARCHIVE
        for row in study.read(archive)["inputs"]:
            case = cases[row["id"]]
            self.assertEqual(row["source_sha256"], files[case["source"]])
            self.assertEqual(row["source"], case["source"])
            self.assertEqual(row["function"], case["function"])
            original = (archive.parent / row["archive"]).read_text().split("\n", 1)[1]
            pragma, _, body = study.adapt(archive.parent, row).split("\n", 2)
            self.assertEqual(
                pragma, f"#pragma tespec callback {row['parameter']} {row['symbol']}"
            )
            self.assertEqual(body, original.replace("TARGET(", case["function"] + "("))

    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.base = Path(root.name)
        self.index = self.base / "qcp.json"
        self.archive = self.base / "archive.json"
        self.binary = self.base / "executor"
        self.binary.write_bytes(b"mock")
        self.source = self.base / "example.c"
        self.source.write_text("void apply(void (*fn)(void)) { fn(); }")
        self.driver = self.base / "older.c"
        self.driver.write_text(
            "#include <assert.h>\nstatic void work(void) {}\n"
            "int main(void) { TARGET(work); assert(1); }\n"
        )
        record = {
            "id": 37,
            "function": "apply",
            "source_sha256": study.sha(self.source),
        }
        spec = dict(
            record,
            archive=self.driver.name,
            archive_sha256=study.sha(self.driver),
            source=self.source.name,
            parameter="fn",
            symbol="work",
        )
        study.save(self.archive, {"commit": "a" * 40, "inputs": [spec]})
        sidecar = self.base / "job.json"
        study.save(
            sidecar,
            {
                "function": "apply",
                "source": str(self.source),
                "qcp": {
                    "include_dirs": [],
                    "loop_unroll_limit": 3,
                    "call_depth_limit": 2,
                    "timeout_seconds": 5,
                },
                "binds": [
                    {
                        "id": "local",
                        "args": {"fn": 98},
                        "values": {"x": 7},
                        "types": {"K": "Z"},
                        "memory": [{"address": 100}],
                    }
                ],
            },
        )
        item = dict(
            record,
            refused="callback symbol absent",
            job=str(sidecar),
            source=str(self.source),
            job_sha256=study.sha(sidecar),
        )
        study.save(self.index, [item])

    def replay(self):
        return study.run(
            self.base / "out", self.index, self.binary, self.base, self.archive
        )

    def test_invalid_archive_or_capture_cannot_trigger_numeric_fallback(self):
        with patch.object(main_study, "execute") as execute:
            with (
                patch.object(
                    main_study, "capture", side_effect=ValueError("failed capture")
                ),
                self.assertRaisesRegex(ValueError, "failed capture"),
            ):
                self.replay()
            self.driver.write_text("int main(void) { return 1; }")
            with self.assertRaisesRegex(ValueError, "older.c"):
                study.adapt(self.base, study.read(self.archive)["inputs"][0])
            execute.assert_not_called()

    def test_only_the_c_entry_reaches_the_pair_and_missing_arms_stay_visible(self):
        observed = {"args": {"fn": 3}, "memory": []}

        def mock_job(job, folder):
            self.assertEqual(study.read(job)["binds"], [dict(id="local", **observed)])
            provenance = {
                "binary_sha256": study.sha(self.binary),
                "source_sha256": study.sha(self.source),
                "job_sha256": study.sha(job),
            }
            case = {
                "id": "local",
                "arguments": observed["args"],
                "status": "UNKNOWN",
                "reason": "missing_contract",
            }
            study.save(
                folder / "branch.json",
                {
                    "provenance": provenance,
                    "results": [
                        dict(
                            case,
                            precondition_result="UNKNOWN",
                            residual_vcs=["entry"],
                            vc_results=[],
                        )
                    ],
                },
            )
            branch = {
                "report": str(folder / "branch.json"),
                "vc_policy": {"execution_strategy": "inline"},
            }
            paired = dict(
                case,
                inline=case,
                modular={"status": "NOT_RUN", "reason": "no_entry"},
                same_entry=None,
                instance={},
            )
            report = {
                "branches": {"inline": branch},
                "provenance": provenance,
                "results": [paired],
            }
            study.save(folder / "report.json", report)
            return report

        with (
            patch.object(main_study, "capture", return_value=observed),
            patch.object(main_study, "run_job", mock_job),
        ):
            (row,) = self.replay()["inputs"]
        self.assertEqual(row["args"], observed["args"])
        self.assertEqual(row["inline"]["original_vcs"], 0)
        self.assertEqual(row["inline"]["residual_vcs"], ["entry"])
        self.assertEqual(row["modular"]["status"], "NOT_RUN")
        self.assertNotIn("original_vcs", row["modular"])
        self.assertFalse(Path(row["main"]).is_absolute())
