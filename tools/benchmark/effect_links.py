"""Identify link failures whose missing C symbols have a recorded QCP effect."""

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.effects_comparison import check, read, sha, unique
from tools.benchmark.formaleval_runtime import ARMS


def undefined(text):
    """Parse missing C symbols only, excluding the references in the linker trace."""
    result = set()
    if "Undefined symbols for architecture" in text:
        result.update(
            re.findall(r'^\s*"_([a-zA-Z_]\w*)", referenced from:', text, re.MULTILINE)
        )
    result.update(re.findall(r"undefined reference to [`']([a-zA-Z_]\w*)'", text))
    return result


def evidence(study, cn, comparison):
    with comparison.open() as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        if row["diagnostic"] != "link_failed":
            continue
        key = row["task"], row["id"]
        parent = cn / ARMS[row["diagnostic_variant"]] / key[0] / key[1] / "original"
        receipt = read(parent / "report.json")
        step = receipt["stages"][-1]
        log = parent / "link.log"
        check(
            step["stage"] == "link"
            and step["log"] == log.name
            and step["log_sha256"] == sha(log)
            and step["returncode"] != 0,
            key,
        )
        missing = undefined(log.read_text())
        work = study / "fe" / key[0]
        point = unique(read(work / "drivers.json")["inputs"], lambda p: p["id"])[key[1]]
        check(
            point["main_sha256"] == row["main_sha256"]
            and point["entry_sha256"] == row["entry_sha256"],
            key,
        )
        report = read(work / "report.json")
        cases = read(Path(report["branches"]["inline"]["report"]))["results"]
        case = unique(cases, lambda c: c["id"])[key[1]]
        inst = case.get("instance", {})
        check(
            case["status"] == row["latest_inline"]
            and bool(inst.get("complete")) == (row["latest_complete"] == "True"),
            key,
        )
        models = {e["function"] for e in inst.get("external_calls", [])}
        yield {
            **{
                k: row[k]
                for k in (
                    "task",
                    "id",
                    "same_code",
                    "cn",
                    "diagnostic_variant",
                    "latest_inline",
                    "latest_modular",
                    "latest_paired",
                    "latest_complete",
                )
            },
            "log_sha256": step["log_sha256"],
            "unresolved_symbols": " ".join(sorted(missing)),
            "external_calls": " ".join(sorted(models)),
            "intersection": " ".join(sorted(missing & models)),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("cn", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    rows = list(evidence(args.study, args.cn, args.folder / "formaleval.csv"))
    check(rows, "expected diagnosed link failures")
    with (args.folder / "links.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for label, subset in (
        ("diagnostic", rows),
        ("native", [x for x in rows if x["cn"] == "link_failed"]),
    ):
        same = [r for r in subset if r["same_code"] == "True"]
        matched = [r for r in same if r["intersection"]]
        print(
            label,
            len(subset),
            len(same),
            len(matched),
            Counter((r["latest_complete"], r["latest_paired"]) for r in matched),
        )


if __name__ == "__main__":
    main()
