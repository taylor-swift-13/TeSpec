"""Independently recheck every native CN completion with a QCP safety fault.

Run the same uninstrumented harness through Clang's static analyzer and UBSan.
The evidence is conditional on disagreement, never a replacement verdict.
"""

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import fulminate_replay as cn
from tools.qcp_regression import sha

FIELDS = (
    "group",
    "pair_id",
    "case_id",
    "origin",
    "same_code",
    "qcp_input_id",
    "latest_inline_reason",
    "latest_modular_reason",
)
DETAIL = (
    "harness_sha256",
    "clang_sha256",
    "warnings",
    "notes",
    "ubsan_exit",
    "runtime_errors",
)


def selected(row):
    return row["cn"] == "PASS" and row["latest_paired"] == "CRASH"


def diagnostics(stderr, level):
    return " | ".join(
        line
        for line in stderr.splitlines()
        if re.match(r"^case\.c:\d+:\d+: " + re.escape(level) + ": ", line)
    )


def recheck(folder, original, tools, source):
    raw = source.read_bytes()
    key = hashlib.sha256(raw).hexdigest()
    if key != original["harness_sha256"]:
        raise ValueError("changed CN harness")
    folder.mkdir(parents=True)
    (folder / "case.c").write_bytes(raw)

    def run(name, cmd):
        report = subprocess.run(
            cmd, check=False, cwd=folder, capture_output=True, text=True, timeout=20
        )
        (folder / (name + ".stderr")).write_text(report.stderr)
        (folder / (name + ".stdout")).write_text(report.stdout)
        if name != "run" and report.returncode:
            raise ValueError(f"{name} failed in {folder}")
        return report

    flags = [
        tools["clang"],
        "-std=c11",
        "-O0",
        "-fno-builtin",
        *["-I" + str(ROOT / d) for d in original["include_dirs"]],
    ]
    analysis = run(
        "analyze",
        [
            *flags,
            "--analyze",
            "-Xanalyzer",
            "-analyzer-output=text",
            "case.c",
            "-o",
            "/dev/null",
        ],
    )
    run(
        "compile",
        [
            *flags,
            "-fsanitize=undefined",
            "-fno-sanitize-recover=undefined",
            "case.c",
            "-o",
            "checked",
        ],
    )
    runtime = run("run", ["./checked"])
    return {
        "harness_sha256": key,
        "clang_sha256": tools["clang_sha256"],
        "warnings": diagnostics(analysis.stderr, "warning"),
        "notes": diagnostics(analysis.stderr, "note"),
        "ubsan_exit": runtime.returncode,
        "runtime_errors": diagnostics(runtime.stderr, "runtime error"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path, help="Fulminate original replay directory")
    parser.add_argument("tables", type=Path, help="directory containing legacy.csv")
    parser.add_argument("work", type=Path, help="fresh output for compiler logs")
    args = parser.parse_args()
    tools = json.loads((args.native / "toolchain.json").read_text())
    if sha(Path(tools["clang"])) != tools["clang_sha256"]:
        raise ValueError("different Clang binary")
    with (args.tables / "legacy.csv").open(newline="") as f:
        paired = list(csv.DictReader(f))
    records = []
    seen = {}
    for row, original in zip(paired, cn.audit(args.native), strict=True):
        if any(row[k] != original[k] for k in ("pair_id", "case_id", "body_sha256")):
            raise ValueError("mismatched replay")
        if not selected(row):
            continue
        if original["status"] != "PASS":
            raise ValueError("unexpected native verdict")
        key = (original["harness_sha256"], tuple(original["include_dirs"]))
        if key not in seen:
            source = args.native / f"{original['index']:04d}" / "case.c"
            seen[key] = recheck(
                args.work / f"{len(seen):04d}-{key[0]}", original, tools, source
            )
        records.append({**{k: row[k] for k in FIELDS}, **seen[key]})
    with (args.tables / "safety.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS + DETAIL, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    print(len(records), "rows", len(seen), "distinct harnesses")


if __name__ == "__main__":
    main()
