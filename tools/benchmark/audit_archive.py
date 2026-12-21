#!/usr/bin/env python3
"""Audit frozen legacy evidence in an isolated copy of its original layout."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def archive_issues(root):
    """Report incomplete historical references without accepting changed bytes."""
    results = root / "benchmark/results"
    moves = json.loads((results / "relocation-map.json").read_bytes())["files"]
    evidence = json.loads((results / "evidence.json").read_bytes())
    groups = json.loads((root / "benchmark/programs/index.json").read_bytes())["groups"]

    def matches(name, digest):
        path = (root / name).resolve()
        return (
            path.is_relative_to(root.resolve())
            and path.is_file()
            and hashlib.sha256(path.read_bytes()).hexdigest() == digest
        )

    return {
        "groups_absent_from_legacy_registry": sorted(
            {g["program_group"] for g in groups}
            - {f["family"] for f in evidence["families"]}
        ),
        "missing_destination": [r["old"] for r in moves if not r.get("new")],
        "changed_or_missing_relocations": [
            r["new"]
            for r in moves
            if r.get("new")
            and not matches(r["new"], r["sha256"])
        ],
        "changed_or_missing_evidence": [
            r["path"]
            for r in evidence["artifacts"]
            if not matches(r["path"], r["sha256"])
        ],
    }


def check_archive():
    issues = archive_issues(ROOT)
    if any(issues.values()):
        print(json.dumps(issues, indent=2), file=sys.stderr)
        sys.exit(
            "Historical archive is incomplete. For the active CN–QCP plans run python3 tools/benchmark/catalog.py."
        )


def main():
    check_archive()
    tracked = (
        subprocess.check_output(
            [
                "git",
                "-C",
                str(ROOT),
                "ls-files",
                "-z",
                "arxiv/benchmark-support/selection",
                "arxiv/fulminate-cn",
                "benchmark/results/historical/selection",
            ],
        )
        .decode()
        .split("\0")
    )
    reverse = {
        r["new"]: r["old"]
        for r in json.loads(
            (ROOT / "benchmark/results/relocation-map.json").read_text()
        )["files"]
    }
    with tempfile.TemporaryDirectory(prefix="tespec-archive-audit-") as workspace:
        view = Path(workspace)
        for path in filter(None, tracked):
            actual_path = path
            path = reverse.get(path, path)
            if path.startswith("arxiv/fulminate-cn/"):
                old = (
                    "benchmark/selection/sources/fulminate-cn/"
                    + path[len("arxiv/fulminate-cn/") :]
                )
            else:
                old = (
                    "benchmark/selection/"
                    + path[len("arxiv/benchmark-support/selection/") :]
                )
            target = view / old
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / actual_path, target)
        base = view / "benchmark/selection/paired-mutations"
        for script in [
            "grouping/validate.py",
            "grouping/validate-reuse.py",
            "validate.py",
        ]:
            subprocess.run([sys.executable, str(base / script)], check=True, cwd=view)
    print(
        "PASS: archived validators ran in an isolated original-layout copy; no archive or benchmark records rewritten."
    )


if __name__ == "__main__":
    main()
